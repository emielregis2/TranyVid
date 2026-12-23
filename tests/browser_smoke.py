"""Full extension-to-backend acceptance test, isolated Chromium profile and synthetic media."""
import functools
from contextlib import closing
import json
import os
import socket
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from engine import run,probe

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def media(path,width,height):
    run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"testsrc2=size={width}x{height}:rate=8",
         "-f","lavfi","-i","sine=frequency=440","-t","1.5","-c:v","libx264","-preset","ultrafast","-c:a","aac",str(path)])

def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="tranyvid-browser-") as temp:
        root=Path(temp)
        src=root/"sources";src.mkdir()
        media(src/"main360.mp4",640,360)
        media(src/"main720.mp4",1280,720)
        media(src/"related480.ts",854,480)
        media(src/"related240.mp4",320,240)
        run(["ffmpeg","-v","error","-y","-i",str(src/"main360.mp4"),"-frames:v","1",str(src/"cover.png")])
        (src/"index.html").write_text("""<!doctype html><meta charset="utf-8"><title>Neutral test: main video</title>
          <main><video poster="/cover.png" controls preload="none"><source src="/main360.mp4"><source src="/main720.mp4"></video>
          <h2>Related videos</h2><article class="video-card"><a href="/related480.ts" title="Related A"><img src="/missing-preview.png" data-src="/cover.png" alt="Related A">00:02 480p</a></article>
          <article class="video-card"><a href="/related240.mp4" title="Related B"><img src="/cover.png" alt="Related B">00:02 240p</a></article>
          <nav><a href="/documentation">Documentation</a></nav></main>""",encoding="utf-8")
        env=dict(os.environ);env["LOCALAPPDATA"]=str(root/"state")
        code=f"import sys; sys.path.insert(0,{str(ROOT/'backend')!r}); import server as app, background_launcher as launch; app.PORT={port}; launch.serve(app)"
        server=subprocess.Popen([sys.executable,"-u","-c",code],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            token_path=root/"state"/"TranyVid"/"token.txt"
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                if server.poll() is not None:raise RuntimeError("Backend zakończył pracę")
                if token_path.exists():
                    token=token_path.read_text(encoding="ascii").strip()
                    try:
                        req=urllib.request.Request(f"http://127.0.0.1:{port}/settings",headers={"X-TranyVid-Token":token})
                        with urllib.request.urlopen(req,timeout=1) as r:json.load(r)
                        break
                    except Exception:pass
                time.sleep(.2)
            else:raise RuntimeError("Backend nie odpowiada")
            with ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(src))) as fixture:
                threading.Thread(target=fixture.serve_forever,daemon=True).start()
                base=f"http://127.0.0.1:{fixture.server_port}"
                ext=str(root/"test-extension")
                shutil.copytree(ROOT/"chrome_extension",ext)
                for script in Path(ext).glob("*.js"):
                    script.write_text(script.read_text(encoding="utf-8").replace("127.0.0.1:18745",f"127.0.0.1:{port}"),encoding="utf-8")
                with sync_playwright() as pw:
                    context=pw.chromium.launch_persistent_context(str(root/"chromium-profile"),channel="chromium",headless=True,
                        args=[f"--disable-extensions-except={ext}",f"--load-extension={ext}"],viewport={"width":1100,"height":800})
                    try:
                        worker=context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker",timeout=20000)
                        extension_id=worker.url.split("/")[2]
                        source=context.pages[0] if context.pages else context.new_page()
                        source.goto(base+"/index.html")
                        tabs=worker.evaluate("async () => await chrome.tabs.query({})")
                        tid=next(t["id"] for t in tabs if t.get("url")==base+"/index.html")
                        panel=context.new_page()
                        errors=[]
                        panel.on("pageerror",lambda e:errors.append(str(e)))
                        panel.goto(f"chrome-extension://{extension_id}/popup.html?sourceTab={tid}")
                        expect(panel.locator(".video")).to_have_count(3,timeout=15000)
                        expect(panel.locator("#selectedCount")).to_have_text("3 / 3")
                        panel.locator("#token").fill(token)
                        panel.locator("#connect").click()
                        expect(panel.locator("#connection")).to_have_text("Połączony",timeout=15000)
                        print("PASS: Chrome MV3 load, loopback auth, main + two related detected",flush=True)
                        # Simulate the native-picker worker committing while this UI is open.
                        picked=root/"picked-externally"
                        req=urllib.request.Request(f"http://127.0.0.1:{port}/settings",
                            data=json.dumps({"folder":str(picked).replace("\\","/")}).encode(),
                            headers={"X-TranyVid-Token":token,"Content-Type":"application/json"})
                        with urllib.request.urlopen(req,timeout=5) as response: json.load(response)
                        expect(panel.locator("#folder")).to_have_value(str(picked),timeout=10000)
                        expect(panel.locator("#savedFolder")).to_contain_text(str(picked))
                        panel.locator("details summary").click()
                        panel.locator("#segments").select_option("4")
                        panel.locator("#saveSpeed").click()
                        expect(panel.locator("#message")).to_contain_text("Ustawienia wydajności zapisane")
                        expect(panel.locator("#folder")).to_have_value(str(picked))
                        panel.reload()
                        expect(panel.locator("#connection")).to_have_text("Połączony",timeout=15000)
                        expect(panel.locator("#folder")).to_have_value(str(picked))
                        expect(panel.locator(".video")).to_have_count(3,timeout=15000)
                        print("PASS: external folder sync, speed-only save, popup reload, stored token",flush=True)
                        expect(panel.locator("#showThumbnails")).to_be_checked()
                        expect(panel.locator(".thumbnail")).to_have_count(3)
                        panel.wait_for_function("() => Array.from(document.querySelectorAll('.thumbnail')).length === 3 && Array.from(document.querySelectorAll('.thumbnail')).every(i=>i.complete&&i.naturalWidth>0)",timeout=10000)
                        panel.locator("#showThumbnails").uncheck()
                        expect(panel.locator(".thumbnailFrame")).to_have_count(0)
                        panel.locator("#showThumbnails").check()
                        expect(panel.locator(".thumbnail")).to_have_count(3)
                        print("PASS: default previews, lazy thumbnail URL, toggle",flush=True)
                        panel.locator("#inspect").click()
                        expect(panel.locator("#scanStatus")).to_have_text("Sprawdzono jakość: 3 / 3",timeout=120000)
                        expect(panel.locator(".video").nth(0)).to_contain_text("720p")
                        expect(panel.locator(".video").nth(1)).to_contain_text("480p")
                        expect(panel.locator(".video").nth(2)).to_contain_text("240p")
                        print("PASS: metadata preflight, 720p preferred to 360p; thumbnails",flush=True)
                        a=root/"category-a";b=root/"category-b"
                        panel.locator("#folder").fill(str(a));panel.locator("details summary").click();panel.locator("#segments").select_option("1")
                        panel.locator("#parallel").select_option("2");panel.locator("#saveSpeed").click();expect(panel.locator("#message")).to_contain_text("Ustawienia wydajności zapisane");panel.locator("#saveFolder").click()
                        expect(panel.locator("#message")).to_contain_text("Aktywny katalog zapisany")
                        panel.locator(".video input").nth(2).uncheck()
                        expect(panel.locator("#selectedCount")).to_have_text("2 / 3")
                        panel.locator("#download").click()
                        expect(panel.locator("#message")).to_contain_text("Dodano: 2",timeout=10000)
                        panel.locator("#folder").fill(str(b));panel.locator("#saveFolder").click()
                        expect(panel.locator("#message")).to_contain_text("Aktywny katalog zapisany")
                        deadline=time.monotonic()+90
                        while time.monotonic()<deadline:
                            if a.exists() and len(list(a.glob("*.mp4")))==2:break
                            panel.wait_for_timeout(500)
                        else:raise AssertionError("Nie zakończono dwóch zleceń: "+panel.locator("#jobs").inner_text())
                        heights=sorted(probe(p)[0] for p in a.glob("*.mp4"))
                        assert heights==[480,720],heights
                        print("PASS: selected two items, MP4 + TS remux; previous folder retained",flush=True)
                        panel.locator("#selectNone").click()
                        panel.locator(".video input").nth(2).check()
                        expect(panel.locator("#selectedCount")).to_have_text("1 / 3")
                        panel.locator("#download").click()
                        expect(panel.locator("#message")).to_contain_text("Dodano: 1",timeout=10000)
                        deadline=time.monotonic()+60
                        while time.monotonic()<deadline:
                            if b.exists() and len(list(b.glob("*.mp4")))==1:break
                            panel.wait_for_timeout(500)
                        else:raise AssertionError("Nie zakonczono pobrania B: "+panel.locator("#jobs").inner_text())
                        assert probe(next(b.glob("*.mp4")))[0]==240
                        assert len(list(a.glob("*.mp4")))==2
                        expect(panel.locator("#jobs .job")).to_have_count(0,timeout=10000)
                        expect(panel.locator("#jobs")).to_contain_text("Nie ma zadań do wykonania.")
                        expect(panel.locator("#queueCompleted")).to_have_text("3 / 3 gotowe",timeout=10000)
                        expect(panel.locator("#queueLast")).to_contain_text("Ostatnie zakończenie:",timeout=10000)
                        with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                            audit=db.execute("SELECT selected_height,verified_height,available_heights FROM jobs WHERE status='gotowe'").fetchall()
                        assert sorted((h,v) for h,v,_ in audit)==[(240,240),(480,480),(720,720)],audit
                        assert all(h==max(json.loads(variants)) for h,_,variants in audit),audit
                        print("PASS: global folder switch, verified highest MP4s, completed jobs hidden, queue summary and completion time",flush=True)
                        # A missing local synthetic source produces an error; retry and forget through Chrome.
                        payload={"items":[{"title":"Missing synthetic test","urls":[base+"/missing.mp4"]}],"expected_folder":str(b)}
                        req=urllib.request.Request(f"http://127.0.0.1:{port}/enqueue",data=json.dumps(payload).encode(),
                              headers={"X-TranyVid-Token":token,"Content-Type":"application/json"})
                        with urllib.request.urlopen(req,timeout=10) as response:assert json.load(response)["added"]==1
                        expect(panel.locator("#jobs .jobFailed")).to_have_count(1,timeout=30000)
                        expect(panel.locator("#queueErrors")).to_have_text("1")
                        expect(panel.locator("#resetCounter")).to_be_enabled()
                        panel.once("dialog",lambda dialog:dialog.dismiss())
                        panel.locator("#resetCounter").click()
                        expect(panel.locator("#queueCompleted")).to_have_text("3 / 4 gotowe")
                        panel.once("dialog",lambda dialog:dialog.accept())
                        panel.locator("#resetCounter").click()
                        expect(panel.locator("#queueCompleted")).to_have_text("0 / 1 gotowe")
                        expect(panel.locator("#queueErrors")).to_have_text("1")
                        expect(panel.locator("#queueLast")).to_have_text("Ostatnie zakończenie: —")
                        expect(panel.locator("#resetCounter")).to_be_disabled()
                        assert len(list(a.glob("*.mp4")))==2 and len(list(b.glob("*.mp4")))==1
                        panel.reload()
                        expect(panel.locator("#connection")).to_have_text("Połączony")
                        expect(panel.locator("#queueCompleted")).to_have_text("0 / 1 gotowe")
                        expect(panel.locator("#jobs .jobFailed")).to_have_count(1)
                        with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                            assert db.execute("SELECT COUNT(*) FROM jobs WHERE status='gotowe' AND counter_hidden=1").fetchone()[0]==3
                        print("PASS: reset confirmation, retained error/history/files and persistence after panel reload",flush=True)
                        with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                            before=db.execute("SELECT finished_at FROM jobs WHERE title='Missing synthetic test'").fetchone()[0]
                        panel.locator("#jobs .jobFailed").get_by_role("button",name="Ponów od początku").click()
                        deadline=time.monotonic()+35
                        while time.monotonic()<deadline:
                            with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                                r=db.execute("SELECT status,finished_at FROM jobs WHERE title='Missing synthetic test'").fetchone()
                            if r[0]=="błąd" and r[1] and r[1]>before:break
                            panel.wait_for_timeout(500)
                        else:raise AssertionError("Błąd nie został ponowiony")
                        expect(panel.locator("#jobs .jobFailed")).to_have_count(1,timeout=10000)
                        panel.locator("#jobs .jobFailed").get_by_role("button",name="Zapomnij").click()
                        expect(panel.locator("#jobs .job")).to_have_count(0,timeout=10000)
                        expect(panel.locator("#queueErrors")).to_have_text("0")
                        expect(panel.locator("#queueCompleted")).to_have_text("0 / 0 gotowe")
                        print("PASS: red failure, manual restart, forget, no completed rows",flush=True)
                        # A completed item is skipped by default and the reason stays in the summary.
                        expect(panel.locator("#redownload")).to_be_enabled()
                        expect(panel.locator("#redownload")).not_to_be_checked()
                        panel.locator("#selectNone").click()
                        panel.locator(".video input").nth(2).check()
                        panel.locator("#download").click()
                        expect(panel.locator("#lastBatch")).to_contain_text("Wybrano: 1 · Dodano: 0 · Pominięto: 1")
                        expect(panel.locator("#lastBatch")).to_contain_text("Już ukończone: 1")
                        expect(panel.locator("#queueCompleted")).to_have_text("0 / 0 gotowe")
                        panel.reload()
                        expect(panel.locator("#lastBatch")).to_contain_text("Już ukończone: 1")
                        expect(panel.locator("#redownload")).not_to_be_checked()
                        panel.locator("#selectNone").click()
                        panel.locator(".video input").nth(2).check()
                        panel.locator("#redownload").check()
                        panel.locator("#download").click()
                        expect(panel.locator("#lastBatch")).to_contain_text("Wybrano: 1 · Dodano: 1 · Pominięto: 0")
                        expect(panel.locator("#lastBatch")).to_contain_text("Ponowne pobrania: 1")
                        expect(panel.locator("#redownload")).not_to_be_checked()
                        expect(panel.locator("#queueCompleted")).to_have_text("1 / 1 gotowe",timeout=60000)
                        with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                            assert db.execute("SELECT COUNT(*) FROM jobs WHERE status='gotowe'").fetchone()[0]==4
                        assert len(list(b.glob("*.mp4")))==1
                        print("PASS: persisted batch accounting and opt-in repeat, historical rows preserved, existing identical file reused",flush=True)
                        expect(panel.locator("#lastBatch")).to_contain_text("Zlecenie zakończone · Gotowe: 1 / 1")
                        alarm=worker.evaluate("async () => await chrome.alarms.get('tranyvid-completion')")
                        assert alarm and alarm["periodInMinutes"]>0,alarm
                        permission=worker.evaluate("async () => await chrome.notifications.getPermissionLevel()")
                        # Headless Chromium may not expose an OS notification surface.
                        if permission=="granted":
                            worker.evaluate("async () => await pollCompletion()")
                            with closing(sqlite3.connect(root/"state"/"TranyVid"/"queue.sqlite3")) as db:
                                status=db.execute("SELECT COUNT(*) FROM completion_batches WHERE delivered=1").fetchone()[0]
                            print("CHROME_NOTIFICATION_API acknowledged events:",status,flush=True)
                        else:
                            print("CHROME_NOTIFICATION_API permission:",permission,flush=True)
                        print("PASS: panel completion state and background alarm",flush=True)
                        assert not errors,errors
                        print("BROWSER_ACCEPTANCE_PASS",flush=True)
                    finally:context.close()
                fixture.shutdown()
        finally:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()

if __name__=="__main__":
    main()
