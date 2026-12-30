"""Supervise each downloader child. Timers use actual byte increases, not stdout chatter."""
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from transfer_policy import RetryableTransfer
from disk_space import DiskSpaceWait, UNKNOWN_BUDGET, CHECK_INTERVAL

PREFIX="TRANYVID_EVENT:"
STALL_SECONDS=90
ANALYSIS_SECONDS=180
FINALIZE_SECONDS=300
QUANTITY=r"[\d.,]+(?:[KMGT]i?B|B)?"
ARIA_RE=re.compile(r"\[#\w+\s+("+QUANTITY+r")/("+QUANTITY+r")(?:\((\d+(?:\.\d+)?)%\))?.*?\bDL:("+QUANTITY+r")",re.I)

def quantity(value):
    m=re.fullmatch(r"([\d.,]+)\s*([KMGT]i?B|B)?",str(value),re.I)
    if not m:return 0
    scale={"B":1,"KB":1000,"MB":1000**2,"GB":1000**3,"TB":1000**4,"KIB":1024,"MIB":1024**2,"GIB":1024**3,"TIB":1024**4}
    try:return int(float(m[1].replace(",","."))*scale.get((m[2] or "B").upper(),1))
    except ValueError:return 0

def aria_progress(line):
    m=ARIA_RE.search(line)
    if not m:return None
    downloaded,total=quantity(m[1]),quantity(m[2])
    percent=float(m[3]) if m[3] else (100*downloaded/total if total else 0)
    return downloaded,total,quantity(m[4]),min(99,percent)

def terminate_tree(proc):
    if proc.poll() is not None:return
    if os.name=="nt":
        # Only the dedicated child process and its descendants, never all downloaders.
        try:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except (OSError,subprocess.TimeoutExpired):pass
    else:
        try:os.killpg(proc.pid,signal.SIGTERM)
        except ProcessLookupError:pass
    try:proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name!="nt":
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        else:proc.kill()
        proc.wait(timeout=5)

def supervise(job,update,canceled,stall_seconds=STALL_SECONDS,analysis_seconds=ANALYSIS_SECONDS,command=None,selection=None,space_check=None,space_monitor=None):
    cmd=command or [sys.executable,"-u",str(Path(__file__).with_name("transfer_worker.py"))]
    kwargs={"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)} if os.name=="nt" else {"start_new_session":True}
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          text=True,encoding="utf-8",errors="replace",bufsize=1,**kwargs)
    lines=queue.Queue()
    def reader():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:lines.put(None)
    threading.Thread(target=reader,daemon=True).start()
    try:
        payload=dict(job,disk_guard=bool(space_check))
        proc.stdin.write(json.dumps(payload,ensure_ascii=True)+"\n")
        proc.stdin.flush()
        if not space_check:proc.stdin.close()
        last_space_check=0
        required=UNKNOWN_BUDGET
        stage="analiza";last_activity=time.monotonic();last_bytes=0;last_percent=0
        finished_stream=False;result=None;error=None;ended=False
        def byte_update(downloaded,total,speed,percent=None):
            nonlocal last_activity,last_bytes,last_percent,finished_stream
            downloaded=max(0,int(downloaded or 0));speed=max(0,int(speed or 0));total=max(0,int(total or 0))
            if finished_stream:
                last_bytes=0;last_percent=0;finished_stream=False
            if downloaded>last_bytes:
                last_activity=time.monotonic()
                last_bytes=downloaded
            current=min(99,max(0,round(float(percent if percent is not None else (100*downloaded/total if total else 0)),1)))
            if current>last_percent and not total:last_activity=time.monotonic()
            last_percent=max(last_percent,current)
            update("pobieranie",last_percent,f"{speed/1024**2:.1f} MB/s",downloaded,speed,last_activity)
        while not ended:
            if canceled():raise InterruptedError("Anulowano")
            try:line=lines.get(timeout=.35)
            except queue.Empty:line=""
            if line is None:ended=True
            elif line:
                if PREFIX in line:
                    try:
                        event=json.loads(line.split(PREFIX,1)[1])
                        kind=event.get("event")
                        if kind=="stage":
                            new=event["status"];percent=float(event.get("percent",0));detail=event.get("detail","")
                            if new!=stage:
                                stage=new;last_activity=time.monotonic()
                            if new=="pobieranie" and "Finalizacja transferu" in detail:
                                stage="finalizacja";last_activity=time.monotonic();finished_stream=True
                            if new=="pobieranie" and percent>last_percent:
                                last_percent=percent
                            update(new,percent,detail,None,None,last_activity)
                        elif kind=="bytes":
                            if stage!="pobieranie":stage="pobieranie";last_activity=time.monotonic()
                            byte_update(event["downloaded"],event["total"],event["speed"])
                        elif kind=="space_request":
                            if not space_check:raise RuntimeError("Niespodziewana prośba o rezerwę")
                            required=max(0,int(event["required"]))
                            space_check(required)
                            proc.stdin.write('{"ok":true}\n')
                            proc.stdin.flush()
                            last_activity=time.monotonic()
                        elif kind=="selection":
                            if selection:selection(event["height"],event["container"],event["available"])
                        elif kind=="result":result=event["path"]
                        elif kind=="error":error=event
                    except (ValueError,KeyError,TypeError):pass
                else:
                    parsed=aria_progress(line)
                    if parsed:
                        if stage!="pobieranie":stage="pobieranie";last_activity=time.monotonic()
                        byte_update(*parsed[:3],percent=parsed[3])
            if not ended and not result and not error:
                tick=time.monotonic()
                if space_monitor and tick-last_space_check>=CHECK_INTERVAL:
                    space_monitor()
                    last_space_check=tick
                elapsed=tick-last_activity
                if stage=="pobieranie" and elapsed>=stall_seconds:
                    raise RetryableTransfer(f"Brak przyrostu danych przez {int(stall_seconds)} s")
                if stage=="analiza" and elapsed>=analysis_seconds:
                    raise RetryableTransfer("Serwer nie zakończył analizy w wymaganym czasie")
                if stage=="finalizacja" and elapsed>=FINALIZE_SECONDS:
                    raise RetryableTransfer("Zablokowana finalizacja transferu")
        code=proc.wait(timeout=10)
        if result and code==0:return result
        if error and error.get("disk_full"):raise DiskSpaceWait(required,"Dysk zgłosił brak miejsca — oczekiwanie")
        if error and error.get("retryable"):raise RetryableTransfer(error.get("detail","Tymczasowy problem transferu"))
        if error:raise RuntimeError(error.get("detail","Błąd transferu"))
        raise RetryableTransfer("Proces pobierania zakończył się bez kompletnego wyniku")
    finally:
        if proc.poll() is None:terminate_tree(proc)
        if proc.stdin and not proc.stdin.closed:proc.stdin.close()
        if proc.stdout:proc.stdout.close()
