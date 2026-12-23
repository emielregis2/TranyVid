"""Start a single hidden backend. Switch from an older console only when it is idle."""
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import threading
import time
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
NO_WINDOW=getattr(subprocess,"CREATE_NO_WINDOW",0)
LOG=logging.getLogger("tranyvid.background")

def refresh_path():
    if os.name!="nt":return
    import winreg
    paths=[]
    for hive,key in ((winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                     (winreg.HKEY_CURRENT_USER,r"Environment")):
        try:
            with winreg.OpenKey(hive,key) as k:
                paths.append(os.path.expandvars(winreg.QueryValueEx(k,"Path")[0]))
        except OSError:pass
    os.environ["PATH"]=os.pathsep.join(paths+[os.environ.get("PATH","")])

def configure_log(data):
    data.mkdir(parents=True,exist_ok=True)
    LOG.setLevel(logging.INFO)
    handler=RotatingFileHandler(data/"background.log",maxBytes=256*1024,backupCount=2,encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(handler)

def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=1):
            return True
    except OSError:return False

def summary(app):
    req=urllib.request.Request(f"http://127.0.0.1:{app.PORT}/queue-summary",
                               headers={"X-TranyVid-Token":app.TOKEN})
    with urllib.request.urlopen(req,timeout=4) as response:
        return json.load(response)

def outstanding(s):
    return sum(int(s.get(k,0)) for k in ("active","waiting","deferred"))

def console_pid(port):
    """Only recognize this project's existing venv console process, not arbitrary services."""
    if os.name!="nt":return None
    script=f"""$l=Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if($l) {{
 $p=Get-CimInstance Win32_Process -Filter "ProcessId=$($l.OwningProcess)"
 $parent=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"
 [PSCustomObject]@{{pid=$p.ProcessId;command=$p.CommandLine;executable=$p.ExecutablePath;parent=$parent.ExecutablePath}} | ConvertTo-Json -Compress
}}"""
    try:
        result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
                              capture_output=True,text=True,errors="replace",creationflags=NO_WINDOW,timeout=10,check=True)
        p=json.loads(result.stdout)
        expected=ROOT/".venv"/"Scripts"/"python.exe"
        normalize=lambda s:os.path.normcase(os.path.normpath(s or ""))
        if normalize(p.get("parent"))!=normalize(str(expected)):return None
        if not re.search(r'(?:^|[\\/"\s])backend[\\/]server\.py(?:["\s]|$)',p.get("command") or "",re.I):return None
        if not normalize(p.get("executable")).endswith("python.exe"):return None
        return int(p["pid"])
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):return None

def wait_for_console(app):
    """Allow all active/waiting/deferred work to drain; do not interrupt a download."""
    announced=False
    while port_open(app.PORT):
        if not announced:
            LOG.info("Oczekiwanie na bezpieczne przeniesienie silnika do tla.")
            announced=True
        try:
            if outstanding(summary(app)):
                time.sleep(5);continue
            pid=console_pid(app.PORT)
            if pid is None:
                LOG.info("Istniejacy silnik nie jest rozpoznanym procesem konsolowym projektu; bez zmian.")
                return False
            # Recheck queue and identity, to avoid interrupting newly queued jobs.
            time.sleep(3)
            if not port_open(app.PORT):break
            if outstanding(summary(app)) or console_pid(app.PORT)!=pid:continue
            if outstanding(summary(app)):continue
            os.kill(pid,signal.SIGTERM)
            deadline=time.monotonic()+15
            while port_open(app.PORT) and time.monotonic()<deadline:time.sleep(.25)
            if port_open(app.PORT):
                LOG.error("Port nadal zajety; nie uruchamiam drugiego silnika.")
                return False
            LOG.info("Kolejka zakonczona, stary silnik zatrzymany.")
        except (OSError,ValueError,TypeError,KeyError):
            if port_open(app.PORT):
                time.sleep(5)
                continue
            break
    return True

def serve(app):
    from http.server import ThreadingHTTPServer
    with ThreadingHTTPServer(("127.0.0.1",app.PORT),app.Handler) as httpd:
        app.init()
        httpd.daemon_threads=True
        threading.Thread(target=app.scheduler,daemon=True).start()
        LOG.info("Silnik TranyVid dziala w tle. PID=%s, port=%s",os.getpid(),app.PORT)
        httpd.serve_forever()

def main():
    refresh_path()
    import server as app
    configure_log(app.DATA)
    # A one-byte Windows lock prevents duplicate background launchers (including waiters).
    if os.name=="nt":
        import msvcrt
        with (app.DATA/"background.lock").open("a+b") as lock:
            lock.seek(0,os.SEEK_END)
            if lock.tell()==0:lock.write(b"0");lock.flush()
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:return
            try:
                if wait_for_console(app):serve(app)
            except Exception:
                LOG.exception("Nie udalo sie uruchomic silnika w tle.")
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
    else:
        if wait_for_console(app):serve(app)

if __name__=="__main__":
    main()
