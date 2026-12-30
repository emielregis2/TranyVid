"""Local-only queue service for the Chrome extension."""
import argparse
import hmac
import json
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from engine import valid_url, resolve
from supervisor import supervise
from transfer_policy import RetryableTransfer, retry_plan, MAX_ATTEMPTS
from urllib.parse import urlsplit
from quality import source_mp4
from workdirs import clear_job_workspace, reconcile_workdirs, checked_workdir, TERMINAL
from disk_space import SpaceGuard, DiskSpaceWait, DEFAULT_RESERVE_GIB, ANALYSIS_BUDGET

PORT = 18745
DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "TranyVid"
DATA.mkdir(parents=True, exist_ok=True)
TOKEN_FILE = DATA / "token.txt"
if not TOKEN_FILE.exists():
    try:
        with TOKEN_FILE.open("x", encoding="ascii") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
TOKEN = TOKEN_FILE.read_text(encoding="ascii").strip()
DB = DATA / "queue.sqlite3"
LOCK = threading.RLock()
POOL = ThreadPoolExecutor(max_workers=5)
ACTIVE = set()
ACTIVE_HOSTS = {}
SPACE = SpaceGuard()
PICKER_LOCK = threading.Lock()
PICKER_STATUS = {"state":"idle", "operation":"", "message":""}
INSPECT_SLOTS = threading.BoundedSemaphore(3)

@contextmanager
def engine_instance():
    """One scheduler for this database, regardless of launch mode."""
    with (DATA/"engine.lock").open("a+b") as lock:
        lock.seek(0,os.SEEK_END)
        if lock.tell()==0:lock.write(b"0");lock.flush()
        lock.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:raise RuntimeError("Silnik TranyVid już działa") from exc
        try:yield
        finally:
            lock.seek(0)
            if os.name=="nt":msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(lock.fileno(),fcntl.LOCK_UN)


class QueueHTTPServer(ThreadingHTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        if os.name=="nt" and hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


@contextmanager
def connect():
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()

def host_for(urls):
    # Prefer the source page over an explicitly direct CDN file URL.
    valid=[u for u in urls if valid_url(u)]
    ranked=sorted(valid,key=lambda u:bool(re.search(r"\.(?:mp4|ts|m3u8|mpd|webm|mov|mkv)(?:$|\?)",u,re.I)))
    if not ranked:return ""
    return (urlsplit(ranked[0]).hostname or "").lower().removeprefix("www.")

def create_jobs_table(db, name):
    if name not in ("jobs","jobs_v037"):
        raise ValueError("Invalid table name")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {name} (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, urls TEXT NOT NULL,
        folder TEXT NOT NULL, segments INTEGER NOT NULL,
        status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0,
        detail TEXT NOT NULL DEFAULT '', result TEXT, created REAL NOT NULL)""")

def init():
    with connect() as db:
        # Keep schema migration atomic, including the legacy table rebuild.
        db.execute("BEGIN IMMEDIATE")
        create_jobs_table(db,"jobs")
        db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        # Non-destructive SQLite migration; old completed jobs have no invented finish time.
        columns={r["name"] for r in db.execute("PRAGMA table_info(jobs)")}
        additions={"attempts":"INTEGER NOT NULL DEFAULT 0","effective_segments":"INTEGER",
                   "next_attempt":"REAL NOT NULL DEFAULT 0","started_at":"REAL",
                   "finished_at":"REAL","last_activity":"REAL","updated_at":"REAL",
                   "bytes_downloaded":"INTEGER NOT NULL DEFAULT 0","speed_bps":"INTEGER NOT NULL DEFAULT 0",
                   "host":"TEXT NOT NULL DEFAULT ''","selected_height":"INTEGER","selected_format":"TEXT",
                   "available_heights":"TEXT","verified_height":"INTEGER",
                   "counter_hidden":"INTEGER NOT NULL DEFAULT 0","disk_wait":"INTEGER NOT NULL DEFAULT 0",
                   "disk_required":"INTEGER NOT NULL DEFAULT 0"}
        for col,definition in additions.items():
            if col not in columns:db.execute(f"ALTER TABLE jobs ADD COLUMN {col} {definition}")
        # Earlier versions allowed only one record per URL set and folder, even after success.
        # Preserve every record and its ID, but allow a new explicit attempt after success.
        legacy=any(r["origin"]=="u" for r in db.execute("PRAGMA index_list(jobs)"))
        if legacy:
            fields=[r["name"] for r in db.execute("PRAGMA table_info(jobs)")]
            expected={"id","title","urls","folder","segments","status","progress","detail","result","created",*additions}
            if set(fields)!=expected:
                raise RuntimeError("Nieznany schemat kolejki; migracja przerwana")
            create_jobs_table(db,"jobs_v037")
            for col,definition in additions.items():
                db.execute(f"ALTER TABLE jobs_v037 ADD COLUMN {col} {definition}")
            cols=",".join('"'+col+'"' for col in fields)
            db.execute(f"INSERT INTO jobs_v037 ({cols}) SELECT {cols} FROM jobs")
            if db.execute("SELECT COUNT(*) FROM jobs_v037").fetchone()[0]!=db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]:
                raise RuntimeError("Niepełna migracja kolejki")
            db.execute("DROP TABLE jobs")
            db.execute("ALTER TABLE jobs_v037 RENAME TO jobs")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS jobs_open_key ON jobs(urls,folder) WHERE status!='gotowe'")
        db.execute("CREATE INDEX IF NOT EXISTS jobs_lookup_key ON jobs(urls,folder)")
        db.execute("""CREATE TABLE IF NOT EXISTS completion_batches(
            id TEXT PRIMARY KEY, created REAL NOT NULL, counts TEXT NOT NULL,
            job_ids TEXT NOT NULL, result TEXT, delivered INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS host_limits(
            host TEXT PRIMARY KEY,cooldown_until REAL NOT NULL,segment_limit INTEGER NOT NULL,
            successes INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL)""")
        db.execute("UPDATE jobs SET status='oczekuje', speed_bps=0, detail='Wznowienie po restarcie' WHERE status IN ('analiza','pobieranie','konwersja')")
        for row in db.execute("SELECT id,urls FROM jobs WHERE host=''").fetchall():
            db.execute("UPDATE jobs SET host=? WHERE id=?",(host_for(json.loads(row["urls"])),row["id"]))
        for k,v in {"folder":str(Path.home() / "Downloads"),"segments":8,"parallel":3,"recent":[],
                    "paused":False,"skipped_completed_count":0,"disk_reserve_gib":DEFAULT_RESERVE_GIB}.items():
            db.execute("INSERT OR IGNORE INTO settings VALUES (?,?)",(k,json.dumps(v)))
        # A previous operational pause used parallel=0. Preserve the paused state
        # while restoring a valid performance setting for the new controls.
        if json.loads(db.execute("SELECT value FROM settings WHERE key='parallel'").fetchone()[0])==0:
            db.execute("UPDATE settings SET value='3' WHERE key='parallel'")
            db.execute("UPDATE settings SET value='true' WHERE key='paused'")

def settings():
    with connect() as db:
        return {r["key"]:json.loads(r["value"]) for r in db.execute("SELECT * FROM settings")}

def normalize_folder(value):
    if not isinstance(value,str):
        raise ValueError("Podaj pełną ścieżkę do katalogu")
    raw=os.path.expandvars(value.strip()).strip('"')
    if not raw or raw.startswith("\\\\?\\") or raw.startswith("\\\\.\\"):
        raise ValueError("Niedozwolona ścieżka katalogu")
    path=Path(raw).expanduser()
    if not path.is_absolute():
        raise ValueError("Podaj pełną ścieżkę do katalogu")
    return os.path.normpath(str(path))

def same_folder(a,b):
    try:
        return os.path.normcase(normalize_folder(a))==os.path.normcase(normalize_folder(b))
    except (ValueError,OSError,RuntimeError):
        return False

def settings_view():
    with LOCK:
        data=settings()
        data["folder"]=normalize_folder(data["folder"])
        recent=[]
        for p in data["recent"]:
            try:
                normal=normalize_folder(p)
                if not any(same_folder(normal,q) for q in recent):
                    recent.append(normal)
            except (ValueError,OSError,RuntimeError):
                continue
        data["recent"]=recent
        data["picker"]=dict(PICKER_STATUS)
        data["disk"]=SPACE.view(data["folder"],data.get("disk_reserve_gib",DEFAULT_RESERVE_GIB))
        return data

def redirect_waiting(db, folder):
    """Retarget only pristine, never-started waiting jobs under the scheduler lock."""
    moved=protected=conflicts=0
    rows=db.execute("""SELECT id,folder,urls,status,attempts,started_at,bytes_downloaded
        FROM jobs WHERE status IN ('oczekuje','odroczono','analiza','pobieranie','konwersja')
        ORDER BY created,id""").fetchall()
    for row in rows:
        if same_folder(row["folder"],folder):continue
        jid=row["id"]
        if (row["status"]!="oczekuje" or jid in ACTIVE or row["attempts"]
                or row["started_at"] is not None or row["bytes_downloaded"]):
            protected+=1
            continue
        try:
            _,work=checked_workdir(row["folder"],jid)
            # Even an unexpected leftover workspace is safer to leave untouched.
            try:work.lstat()
            except FileNotFoundError:pass
            else:
                protected+=1
                continue
        except (OSError,ValueError,RuntimeError):
            protected+=1
            continue
        duplicates=db.execute("SELECT folder FROM jobs WHERE urls=? AND id!=? AND status!='gotowe'",
                              (row["urls"],jid)).fetchall()
        if any(same_folder(other["folder"],folder) for other in duplicates):
            # Preserve both existing tasks, rather than silently deleting a job
            # or invalidating the completion batch that refers to its ID.
            conflicts+=1
            continue
        db.execute("UPDATE jobs SET folder=?,updated_at=?,disk_wait=0,detail=CASE WHEN disk_wait=1 THEN 'Przekierowano' ELSE detail END WHERE id=?",(folder,time.time(),jid))
        moved+=1
    return {"folder":folder,"moved":moved,"protected":protected,"conflicts":conflicts,"at":time.time()}


def save_settings(payload):
    if not isinstance(payload,dict):
        raise ValueError("Nieprawidłowe ustawienia")
    # Read, validate, and commit inside the same lock. Only supplied fields may change.
    with LOCK:
        current=settings()
        updates={}
        folder_created=False
        if "folder" in payload:
            folder=normalize_folder(payload["folder"])
            folder_created=not Path(folder).exists()
            Path(folder).mkdir(parents=True,exist_ok=True)
            if not Path(folder).is_dir():
                raise ValueError("Wybrana ścieżka nie jest katalogiem")
            recent=[folder]
            for p in current["recent"]:
                try:
                    p=normalize_folder(p)
                    if not any(same_folder(p,q) for q in recent):
                        recent.append(p)
                except (ValueError,OSError,RuntimeError):
                    continue
            updates.update({"folder":folder,"recent":recent[:10]})
            if PICKER_STATUS["state"] in ("error","cancelled"):
                PICKER_STATUS.update(state="idle",message="")
        if "segments" in payload:
            segments=int(payload["segments"])
            if segments not in (1,4,8,16):
                raise ValueError("Nieprawidłowa liczba segmentów")
            updates["segments"]=segments
        if "parallel" in payload:
            parallel=int(payload["parallel"])
            if not 1<=parallel<=5:
                raise ValueError("Nieprawidłowa liczba transferów")
            updates["parallel"]=parallel
        if "disk_reserve_gib" in payload:
            reserve=payload["disk_reserve_gib"]
            if type(reserve) is not int or not 1<=reserve<=100:
                raise ValueError("Rezerwa dysku musi wynosić od 1 do 100 GiB")
            updates["disk_reserve_gib"]=reserve
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if "folder" in updates and not same_folder(current["folder"],updates["folder"]):
                updates["last_folder_change"]=redirect_waiting(db,updates["folder"])
            for k,v in updates.items():
                db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(k,json.dumps(v)))
        return dict(settings_view(),folder_created=folder_created)


def set_queue_paused(payload):
    if not isinstance(payload,dict) or set(payload)!={"paused"} or not isinstance(payload["paused"],bool):
        raise ValueError("Nieprawidłowe żądanie pauzy")
    with LOCK, connect() as db:
        db.execute("INSERT OR REPLACE INTO settings VALUES ('paused',?)",(json.dumps(payload["paused"]),))
    return queue_summary()

def list_jobs(include_completed=True):
    with connect() as db:
        return [dict(r) for r in db.execute("""SELECT id,title,folder,status,progress,detail,result,created,
          attempts,effective_segments,next_attempt,started_at,finished_at,last_activity,bytes_downloaded,speed_bps,
          selected_height,selected_format,available_heights,verified_height,disk_wait,disk_required
          FROM jobs WHERE (? OR status!='gotowe') ORDER BY CASE WHEN status IN ('analiza','pobieranie','konwersja') THEN 0
           WHEN status='oczekuje' THEN 1 WHEN status='odroczono' THEN 2 WHEN status='błąd' THEN 3 WHEN status='anulowano' THEN 4 ELSE 5 END,
           COALESCE(finished_at,created) DESC LIMIT 200""",(int(include_completed),))]

def batch_state(db,row):
    if row["result"]:
        return json.loads(row["result"])
    counts=json.loads(row["counts"])
    ids=json.loads(row["job_ids"])
    states={}
    if ids:
        placeholders=",".join("?" for _ in ids)
        states={r["id"]:r["status"] for r in db.execute(f"SELECT id,status FROM jobs WHERE id IN ({placeholders})",ids)}
    finished=sum(states.get(jid)=="gotowe" for jid in ids)
    unresolved=sum(states.get(jid) not in ("gotowe","błąd","anulowano",None) for jid in ids)
    issues=len(ids)-finished-unresolved+counts["skipped_failed"]+counts["skipped_invalid"]
    prior=counts["skipped_completed"]
    return {"id":row["id"],"selected":counts["selected"],"completed":prior+finished,
            "previously_completed":prior,"finished":finished,"pending":unresolved,
            "issues":issues,"done":unresolved==0}

def completion_events():
    # A completed batch becomes an immutable neutral event on first observation.
    with LOCK, connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for row in db.execute("SELECT * FROM completion_batches WHERE result IS NULL").fetchall():
            state=batch_state(db,row)
            if state["done"]:
                db.execute("UPDATE completion_batches SET result=? WHERE id=?",(json.dumps(state),row["id"]))
        return [json.loads(r["result"]) for r in db.execute("""SELECT result FROM completion_batches
            WHERE result IS NOT NULL AND delivered=0 ORDER BY created LIMIT 20""")]

def acknowledge_completion(event_id):
    if not isinstance(event_id,str) or not re.fullmatch(r"[a-f0-9]{32}",event_id):
        raise ValueError("Nieprawidłowy identyfikator powiadomienia")
    with LOCK, connect() as db:
        db.execute("UPDATE completion_batches SET delivered=1 WHERE id=? AND result IS NOT NULL",(event_id,))
    return {"ok":True}

def completed_file_present(result, folder):
    # Only a nonempty previously published MP4 still present in the chosen directory.
    if not isinstance(result,str) or not result:return False
    try:
        path=Path(result)
        if not path.is_absolute() or path.suffix.lower()!=".mp4":return False
        real=path.resolve(strict=True)
        return (same_folder(str(real.parent),str(Path(folder).resolve(strict=True)))
                and real.is_file() and real.stat().st_size>0)
    except (OSError,ValueError,RuntimeError):
        return False

def queue_summary():
    with connect() as db:
        db.execute("BEGIN")
        flags={r["key"]:json.loads(r["value"]) for r in db.execute(
            "SELECT key,value FROM settings WHERE key IN ('paused','skipped_completed_count')")}
        last=db.execute("SELECT value FROM settings WHERE key='last_enqueue'").fetchone()
        last_batch=json.loads(last[0]) if last else None
        if last_batch and last_batch.get("batch_id"):
            row=db.execute("SELECT * FROM completion_batches WHERE id=?",(last_batch["batch_id"],)).fetchone()
            if row:last_batch["completion"]=batch_state(db,row)
        rows={r["status"]:dict(r) for r in db.execute("""SELECT status,COUNT(*) n,
            MAX(finished_at) latest,SUM(finished_at IS NULL) unknown
            FROM jobs WHERE status!='gotowe' OR counter_hidden=0 GROUP BY status""")}
        counts={k:r["n"] for k,r in rows.items()}
        done=rows.get("gotowe",{})
        disk_blocked=db.execute("SELECT count(*) FROM jobs WHERE disk_wait=1 AND status IN ('oczekuje','odroczono')").fetchone()[0]
        return {"total":sum(counts.values()),"completed":counts.get("gotowe",0),
                "active":sum(counts.get(k,0) for k in ("analiza","pobieranie","konwersja")),
                "waiting":counts.get("oczekuje",0),"deferred":counts.get("odroczono",0),
                "errors":counts.get("błąd",0),"canceled":counts.get("anulowano",0),
                "last_completed":done.get("latest"),"unknown_completed":done.get("unknown",0),
                "counter_reset_supported":True,"redownload_supported":True,
                "pause_supported":True,"paused":bool(flags.get("paused",False)),
                "skipped_completed":int(flags.get("skipped_completed_count",0)),
                "disk_blocked":disk_blocked,"disk_guard_supported":True,
                "last_enqueue":last_batch}

def reset_queue_counter():
    # Keep successful rows (including deduplication keys) and files; only exclude
    # already committed successes from subsequent statistics.
    with LOCK, connect() as db:
        db.execute("UPDATE jobs SET counter_hidden=1 WHERE status='gotowe' AND counter_hidden=0")
        db.execute("DELETE FROM settings WHERE key='last_enqueue'")
        db.execute("INSERT OR REPLACE INTO settings VALUES ('skipped_completed_count','0')")
    return queue_summary()

def enqueue(items, expected_folder=None, redownload=False):
    if not isinstance(items,list) or not 1 <= len(items) <= 50:
        raise ValueError("Wybierz od 1 do 50 filmów")
    if not isinstance(redownload,bool):
        raise ValueError("Nieprawidłowa opcja ponownego pobrania")
    batch={"selected":len(items),"added":0,"redownloaded":0,"skipped_completed":0,
           "skipped_queued":0,"skipped_failed":0,"skipped_invalid":0,"restored":0}
    tracked=[]
    with LOCK, connect() as db:
        cfg=settings()
        folder=normalize_folder(cfg["folder"])
        if expected_folder is not None and not same_folder(folder,expected_folder):
            raise ValueError("Aktywny katalog zmienił się. Sprawdź aktualną ścieżkę i ponów zlecenie.")
        if PICKER_STATUS["state"]=="open":
            raise ValueError("Zakończ wybór katalogu przed dodaniem filmów.")
        Path(folder).mkdir(parents=True,exist_ok=True)
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get("urls"),list):
                batch["skipped_invalid"]+=1
                continue
            urls=list(dict.fromkeys(u for u in item["urls"][:12] if isinstance(u,str) and len(u)<8192 and valid_url(u)))
            if not urls:
                batch["skipped_invalid"]+=1
                continue
            # The same URL set and destination must not have concurrent unfinished attempts.
            urls=sorted(urls)
            key=json.dumps(urls)
            history=db.execute("""SELECT id,status,result FROM jobs WHERE urls=? AND folder=?
                ORDER BY CASE WHEN status='gotowe' THEN 1 ELSE 0 END,COALESCE(finished_at,created) DESC""",(key,folder)).fetchall()
            existing=history[0] if history else None
            status=existing["status"] if existing else None
            if status and status!="gotowe":
                reason="skipped_failed" if status in ("błąd","anulowano") else "skipped_queued"
                batch[reason]+=1
                if reason=="skipped_queued":tracked.append(existing["id"])
                continue
            if status=="gotowe" and not redownload:
                if any(completed_file_present(row["result"],folder) for row in history):
                    batch["skipped_completed"]+=1
                    continue
                batch["restored"]+=1
            title=str(item.get("title",""))[:300]
            jid=uuid.uuid4().hex
            db.execute("""INSERT INTO jobs(id,title,urls,folder,segments,status,created,host)
                VALUES (?,?,?,?,?,'oczekuje',?,?)""",
                (jid,title,key,folder,cfg["segments"],time.time(),host_for(urls)))
            tracked.append(jid)
            batch["added"]+=1
            if status=="gotowe":batch["redownloaded"]+=1
        batch.update(skipped=len(items)-batch["added"],at=time.time(),batch_id=uuid.uuid4().hex)
        db.execute("INSERT INTO completion_batches(id,created,counts,job_ids) VALUES (?,?,?,?)",
                   (batch["batch_id"],batch["at"],json.dumps(batch),json.dumps(tracked)))
        db.execute("INSERT OR REPLACE INTO settings VALUES ('last_enqueue',?)",(json.dumps(batch),))
        skipped=int(cfg.get("skipped_completed_count",0))+batch["skipped_completed"]
        db.execute("INSERT OR REPLACE INTO settings VALUES ('skipped_completed_count',?)",(json.dumps(skipped),))
    return dict(batch,folder=folder)

def job_status(jid):
    with connect() as db:
        row = db.execute("SELECT status FROM jobs WHERE id=?",(jid,)).fetchone()
        return row[0] if row else "anulowano"

def defer_job(job,detail):
    jid=job["id"]
    now=time.time()
    plan=retry_plan(int(job.get("attempts") or 1),int(job.get("effective_segments") or job["segments"]))
    with LOCK, connect() as db:
        row=db.execute("SELECT status FROM jobs WHERE id=?",(jid,)).fetchone()
        if not row or row[0]=="anulowano":return
        if plan is None:
            db.execute("UPDATE jobs SET status='błąd',detail=?,finished_at=?,speed_bps=0,next_attempt=0,updated_at=? WHERE id=?",
                ("Wyczerpano próby: "+detail[:200],now,now,jid))
            return
        delay,cooldown,reduced=plan
        host=job.get("host") or host_for(json.loads(job["urls"]) if isinstance(job["urls"],str) else job["urls"])
        db.execute("""INSERT INTO host_limits(host,cooldown_until,segment_limit,successes,updated)
                  VALUES(?,?,?,0,?) ON CONFLICT(host) DO UPDATE SET
                  cooldown_until=MAX(host_limits.cooldown_until,excluded.cooldown_until),
                  segment_limit=MIN(host_limits.segment_limit,excluded.segment_limit),successes=0,updated=excluded.updated""",
                  (host,now+cooldown,reduced,now))
        db.execute("""UPDATE jobs SET status='odroczono',detail=?,next_attempt=?,effective_segments=?,
                    speed_bps=0,updated_at=?,finished_at=NULL WHERE id=?""",
                    (f"{detail[:130]}; ponowienie {int(job.get('attempts') or 1)+1}/{MAX_ATTEMPTS}, {reduced} seg.",now+delay,reduced,now,jid))

def defer_disk(job,exc):
    """Space wait is not a failed transfer and never uses retry/host budgets."""
    jid=job["id"];now=time.time()
    with LOCK, connect() as db:
        row=db.execute("SELECT status,bytes_downloaded FROM jobs WHERE id=?",(jid,)).fetchone()
        if not row or row["status"] in TERMINAL:return
        pristine=not job.get("started_at") and not row["bytes_downloaded"]
        if pristine:
            try:
                _,work=checked_workdir(job["folder"],jid)
                if work.exists():pristine=False
            except (OSError,ValueError,RuntimeError):pristine=False
        status="oczekuje" if pristine else "odroczono"
        db.execute("""UPDATE jobs SET status=?,detail=?,disk_wait=1,disk_required=?,
             attempts=MAX(0,attempts-1),speed_bps=0,next_attempt=?,updated_at=?,
             started_at=CASE WHEN ? THEN NULL ELSE started_at END,finished_at=NULL
             WHERE id=?""",(status,str(exc)[:240],max(1,int(exc.required)),now+15,now,int(pristine),jid))


def execute(job):
    jid=job["id"];last_write=0
    def update(status,percent,detail,downloaded=None,speed=None,activity=None):
        nonlocal last_write
        now=time.monotonic()
        if status=="pobieranie" and percent not in (0,99) and now-last_write<0.7:return
        last_write=now
        epoch=time.time();activity_epoch=epoch if activity is None else epoch-max(0,now-activity)
        with connect() as db:
            db.execute("""UPDATE jobs SET status=?,progress=?,detail=?,updated_at=?,last_activity=?,
              bytes_downloaded=COALESCE(?,bytes_downloaded),speed_bps=COALESCE(?,speed_bps)
              WHERE id=? AND status!='anulowano'""",
              (status,percent,detail[:300],epoch,activity_epoch,downloaded,0 if status!="pobieranie" else speed,jid))
    def selection(height,container,available):
        with connect() as db:
            db.execute("UPDATE jobs SET selected_height=?,selected_format=?,available_heights=? WHERE id=? AND status!='anulowano'",
                       (int(height),str(container)[:60],json.dumps(available),jid))
    try:
        job["urls"]=json.loads(job["urls"]) if isinstance(job["urls"],str) else job["urls"]
        job["segments"]=int(job.get("effective_segments") or job["segments"])
        reserve=lambda:settings().get("disk_reserve_gib",DEFAULT_RESERVE_GIB)
        result=supervise(job,update,lambda:job_status(jid)=="anulowano",selection=selection,
                         space_check=lambda required:SPACE.reserve(jid,job["folder"],required,reserve(),fresh=True),
                         space_monitor=lambda:SPACE.monitor(jid,job["folder"],reserve()))
        now=time.time()
        with LOCK,connect() as db:
            cur=db.execute("""UPDATE jobs SET status='gotowe',progress=100,detail='Zweryfikowany MP4',
                  result=?,finished_at=?,updated_at=?,speed_bps=0,next_attempt=0,verified_height=selected_height,counter_hidden=0 WHERE id=? AND status!='anulowano'""",
                  (result,now,now,jid))
            if cur.rowcount and job.get("host"):
                db.execute("UPDATE host_limits SET successes=successes+1,updated=? WHERE host=?",(now,job["host"]))
                db.execute("DELETE FROM host_limits WHERE host=? AND successes>=3",(job["host"],))
    except DiskSpaceWait as exc:
        defer_disk(job,exc)
    except RetryableTransfer as exc:
        defer_job(job,re.sub(r"https?://\S+","[URL]",str(exc).splitlines()[0]))
    except InterruptedError:
        with connect() as db:
            now=time.time()
            db.execute("UPDATE jobs SET status='anulowano',detail='Anulowano; pliki robocze zostaną wyczyszczone',finished_at=COALESCE(finished_at,?),updated_at=?,speed_bps=0 WHERE id=?",(now,now,jid))
    except Exception as exc:
        detail=str(exc).splitlines()[0][:240] if isinstance(exc,(ValueError,RuntimeError,FileExistsError)) else type(exc).__name__
        detail=re.sub(r"https?://\S+","[URL]",detail)
        with connect() as db:
            now=time.time()
            db.execute("UPDATE jobs SET status='błąd',detail=?,finished_at=?,updated_at=?,speed_bps=0 WHERE id=? AND status!='anulowano'",(detail,now,now,jid))
    finally:
        try:
            if job_status(jid) in TERMINAL:clear_job_workspace(job["folder"],jid)
        finally:
            with LOCK:
                SPACE.release(jid)
                ACTIVE.discard(jid);ACTIVE_HOSTS.pop(jid,None)

def claim_jobs(now=None):
    if now is None:now=time.time()
    claimed=[]
    with LOCK,connect() as db:
        cfg=settings()
        if cfg.get("paused",False):return claimed
        free=max(0,cfg["parallel"]-len(ACTIVE))
        if not free:return claimed
        # Limits recover after three successes or thirty minutes without a new restriction.
        db.execute("DELETE FROM host_limits WHERE updated<?",(now-1800,))
        limits={r["host"]:dict(r) for r in db.execute("SELECT * FROM host_limits")}
        active_counts={}
        for host in ACTIVE_HOSTS.values():active_counts[host]=active_counts.get(host,0)+1
        rows=db.execute("""SELECT * FROM jobs WHERE status='oczekuje' OR (status='odroczono' AND next_attempt<=?)
                         ORDER BY CASE WHEN status='oczekuje' THEN 0 ELSE 1 END,created""",(now,)).fetchall()
        for row in rows:
            if len(claimed)>=free:break
            job=dict(row);jid=job["id"];host=job.get("host") or host_for(json.loads(job["urls"]))
            if jid in ACTIVE:continue
            rule=limits.get(host)
            if rule and (rule["cooldown_until"]>now or active_counts.get(host,0)>=1):continue
            required=int(job.get("disk_required") or ANALYSIS_BUDGET)
            if job.get("disk_wait") and job.get("next_attempt",0)>now:continue
            try:
                SPACE.reserve(jid,job["folder"],required,cfg.get("disk_reserve_gib",DEFAULT_RESERVE_GIB))
            except DiskSpaceWait as exc:
                if not job.get("disk_wait") or job.get("detail")!=str(exc):
                    db.execute("UPDATE jobs SET disk_wait=1,disk_required=?,detail=?,speed_bps=0 WHERE id=?",
                               (exc.required,str(exc),jid))
                continue
            seg=int(job.get("effective_segments") or job["segments"])
            if rule:seg=min(seg,rule["segment_limit"])
            attempts=int(job.get("attempts") or 0)+1
            db.execute("""UPDATE jobs SET status='analiza',attempts=?,effective_segments=?,started_at=?,
                          updated_at=?,last_activity=?,speed_bps=0,next_attempt=0,host=?,disk_wait=0 WHERE id=?""",
                         (attempts,seg,now,now,now,host,jid))
            job.update(attempts=attempts,effective_segments=seg,host=host)
            ACTIVE.add(jid);ACTIVE_HOSTS[jid]=host
            active_counts[host]=active_counts.get(host,0)+1
            claimed.append(job)
        db.commit()
    return claimed

def maintain_workspaces():
    # Keep claims/restarts synchronized with scratch deletion.
    with LOCK,connect() as db:
        by_folder={}
        for r in db.execute("SELECT id,folder,status FROM jobs"):
            by_folder.setdefault(r["folder"],{})[r["id"]]=r["status"]
        cfg=settings()
        for folder in [cfg["folder"],*cfg.get("recent",[])]:
            by_folder.setdefault(folder,{})
        for folder,statuses in by_folder.items():
            reconcile_workdirs(folder,statuses,ACTIVE)

def scheduler():
    last_cleanup=0
    while True:
        try:
            now=time.monotonic()
            if now-last_cleanup>=20:
                last_cleanup=now
                maintain_workspaces()
            for job in claim_jobs():POOL.submit(execute,job)
        except Exception:
            pass
        time.sleep(0.6)

def change_job(jid, action):
    now=time.time()
    with LOCK,connect() as db:
        if action=="cancel":
            db.execute("""UPDATE jobs SET status='anulowano',detail='Anulowano; katalog roboczy zostanie wyczyszczony',
                finished_at=?,updated_at=?,speed_bps=0,next_attempt=0 WHERE id=? AND status NOT IN ('gotowe','błąd','anulowano')""",(now,now,jid))
        elif action in ("retry","restart","forget"):
            if jid in ACTIVE:raise ValueError("Poczekaj na zatrzymanie aktywnego transferu")
            row=db.execute("SELECT id,folder,status FROM jobs WHERE id=?",(jid,)).fetchone()
            allowed=("błąd","anulowano") if action=="forget" else ("błąd","anulowano","odroczono")
            if not row or row["status"] not in allowed:
                raise ValueError("Operacja nie jest dostępna dla tego zadania")
            # Only the validated managed per-job temporary folder, never any published video.
            clear_job_workspace(row["folder"],jid,strict=True)
            if action=="forget":
                db.execute("DELETE FROM jobs WHERE id=?",(jid,))
                return {"ok":True}
            db.execute("""UPDATE jobs SET status='oczekuje',progress=0,detail='Ponowienie od początku',attempts=0,
                 next_attempt=0,finished_at=NULL,started_at=NULL,last_activity=NULL,updated_at=?,speed_bps=0,
                 bytes_downloaded=0,effective_segments=segments,selected_height=NULL,selected_format=NULL,
                 available_heights=NULL,verified_height=NULL,disk_wait=0,disk_required=0
                 WHERE id=? AND status IN ('błąd','anulowano','odroczono')""",(now,jid))
        else:
            raise ValueError("Nieznana operacja")
    return {"ok":True}

def pick_folder():
    if not PICKER_LOCK.acquire(blocking=False):
        raise ValueError("Okno wyboru katalogu jest już otwarte")
    operation=uuid.uuid4().hex
    with LOCK:
        PICKER_STATUS.update(state="open",operation=operation,message="Wybierz katalog w oknie Windows.")
    def worker():
        state="cancelled"
        message="Nie zmieniono katalogu."
        try:
            path=subprocess.check_output(
                [sys.executable,str(Path(__file__).with_name("folder_picker.py")),settings_view()["folder"]],
                text=True,encoding="utf-8",stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=600)
            new=json.loads(path)
            if new:
                save_settings({"folder":new})
                state="saved"
                message="Katalog zapisany automatycznie."
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            state="error"
            message="Nie udało się zapisać katalogu: "+str(exc).splitlines()[0][:150]
        finally:
            with LOCK:
                PICKER_STATUS.update(state=state,operation=operation,message=message)
            PICKER_LOCK.release()
    threading.Thread(target=worker,daemon=True).start()
    return settings_view()

def inspect_items(payload):
    urls=payload.get("urls",[])
    if not isinstance(urls,list):
        raise ValueError("Nieprawidłowa lista URL")
    urls=[u for u in urls[:12] if isinstance(u,str) and len(u)<8192 and valid_url(u)]
    if not urls:
        raise ValueError("Brak prawidłowych adresów")
    with INSPECT_SLOTS:
        _,info,chosen=resolve(urls)
        v,_,_=chosen
        ext="MP4" if source_mp4(v) else str(v.get("ext","strumień")).upper()
        if str(v.get("protocol","")).startswith("m3u8"):
            ext="HLS → MP4"
        elif ext!="MP4":
            ext+=" → MP4"
        return {"height":int(v["height"]),"format":ext,"title":str(info.get("title",""))[:300]}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def origin_ok(self):
        origin=self.headers.get("Origin","")
        return not origin or bool(re.fullmatch(r"chrome-extension://[a-p]{32}",origin))
    def respond(self, status, data):
        body=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        origin=self.headers.get("Origin","")
        if origin and self.origin_ok():
            self.send_header("Access-Control-Allow-Origin",origin)
            self.send_header("Vary","Origin")
        self.end_headers()
        if self.command!="OPTIONS":
            self.wfile.write(body)
    def authorize(self):
        return self.headers.get("Host")==f"127.0.0.1:{PORT}" and self.origin_ok() and hmac.compare_digest(self.headers.get("X-TranyVid-Token",""),TOKEN)
    def do_OPTIONS(self):
        if not self.origin_ok() or not self.headers.get("Origin"):
            self.respond(403,{"error":"Niedozwolone źródło"})
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin",self.headers["Origin"])
        self.send_header("Access-Control-Allow-Methods","GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers","Content-Type, X-TranyVid-Token")
        self.send_header("Vary","Origin")
        self.end_headers()
    def do_GET(self):
        if not self.authorize():
            return self.respond(403,{"error":"Nieprawidłowy token lub źródło"})
        if self.path=="/settings":
            return self.respond(200,settings_view())
        if self.path=="/jobs":
            return self.respond(200,list_jobs(include_completed=False))
        if self.path=="/queue-summary":
            return self.respond(200,queue_summary())
        if self.path=="/completion-events":
            return self.respond(200,completion_events())
        self.respond(404,{"error":"Nieznany endpoint"})
    def do_POST(self):
        if not self.authorize():
            return self.respond(403,{"error":"Nieprawidłowy token lub źródło"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=512_000 or self.headers.get("Content-Type","").split(";")[0]!="application/json":
                raise ValueError("Nieprawidłowe żądanie")
            payload=json.loads(self.rfile.read(n))
            if self.path=="/settings":
                data=save_settings(payload)
            elif self.path=="/inspect":
                data=inspect_items(payload)
            elif self.path=="/pick-folder":
                data=pick_folder()
            elif self.path=="/enqueue":
                data=enqueue(payload.get("items"),payload.get("expected_folder"),payload.get("redownload",False))
            elif self.path=="/job":
                data=change_job(payload.get("id"),payload.get("action"))
            elif self.path=="/queue-pause":
                data=set_queue_paused(payload)
            elif self.path=="/ack-completion":
                data=acknowledge_completion(payload.get("id"))
            elif self.path=="/reset-counter":
                if not isinstance(payload,dict) or payload:
                    raise ValueError("Nieprawidłowe żądanie resetowania licznika")
                data=reset_queue_counter()
            else:
                return self.respond(404,{"error":"Nieznany endpoint"})
            self.respond(200,data)
        except (ValueError,TypeError,AttributeError,OSError,RetryableTransfer) as exc:
            self.respond(400,{"error":str(exc)[:240]})

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--token",action="store_true")
    args=parser.parse_args()
    if args.token:
        print(TOKEN)
    else:
        try:
            with engine_instance(), QueueHTTPServer(("127.0.0.1",PORT),Handler) as server:
                init()
                server.daemon_threads=True
                threading.Thread(target=scheduler,daemon=True).start()
                print(f"TranyVid: http://127.0.0.1:{PORT}",flush=True)
                print("Token połączenia: "+TOKEN,flush=True)
                try:server.serve_forever()
                except KeyboardInterrupt:pass
        except (RuntimeError,OSError) as exc:
            print("Nie uruchomiono silnika: "+str(exc),flush=True)
            sys.exit(1)
