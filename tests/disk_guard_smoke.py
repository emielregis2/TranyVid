"""Neutral local HTTP smoke test of actual worker disk admission and MP4/TS."""
import sys
import tempfile
import threading
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from engine import run,probe
from supervisor import supervise
from disk_space import SpaceGuard,DiskSpaceWait,GIB

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-disk-smoke-") as temp:
        root=Path(temp);src=root/"src";src.mkdir();out=root/"out"
        run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=size=320x240:rate=15","-t","2","-c:v","libx264",str(src/"sample.mp4")])
        run(["ffmpeg","-v","error","-y","-i",str(src/"sample.mp4"),"-c","copy","-f","mpegts",str(src/"sample.ts")])
        free=[5*GIB+1024**2]
        guard=SpaceGuard(lambda folder:(1,free[0],100*GIB))
        with ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(src))) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            for ext in ("mp4","ts"):
                job={"id":uuid.uuid4().hex,"title":"Test "+ext,
                     "urls":[f"http://127.0.0.1:{server.server_port}/sample.{ext}"],"folder":str(out),"segments":1}
                def do_transfer():
                    return supervise(job,lambda *a:None,lambda:False,
                        space_check=lambda n:guard.reserve(job["id"],out,n,5,fresh=True),
                        space_monitor=lambda:guard.monitor(job["id"],out,5))
                free[0]=5*GIB+1024**2;guard.snapshots.clear()
                try:
                    do_transfer()
                except DiskSpaceWait:pass
                else:raise AssertionError("Insufficient space was accepted")
                finally:guard.release(job["id"])
                assert not (out/f"Test {ext}.mp4").exists()
                free[0]=30*GIB;guard.snapshots.clear()
                try:result=Path(do_transfer())
                finally:guard.release(job["id"])
                assert result.is_file() and probe(result)[0]==240
                print(f"PASS {ext}: blocked before payload, allowed after space recovery, verified MP4",flush=True)
            server.shutdown()

if __name__=="__main__":main()
