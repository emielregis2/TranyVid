"""Verify direct-download segmentation against a neutral local Range server."""
import re
import shutil
import struct
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
from engine import run, probe
from supervisor import supervise
from disk_space import SpaceGuard,GIB

def main():
    if not shutil.which("aria2c"):
        print("SKIP: aria2c absent from PATH")
        return
    with tempfile.TemporaryDirectory(prefix="tranyvid-range-") as temp:
        root=Path(temp)
        src=root/"synthetic.mp4"
        run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=size=320x240:rate=15","-t","2","-c:v","libx264",str(src)])
        # Pad using a valid MP4 'free' box so an 8-way split is possible.
        size=16*1024*1024
        with src.open("ab") as f:
            f.write(struct.pack(">I4s",size,b"free"))
            f.write(bytes(size-8))
        total=src.stat().st_size
        ranges=set()
        lock=threading.Lock()
        counts={"active":0,"max":0}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_HEAD(self): self.serve(False)
            def do_GET(self): self.serve(True)
            def serve(self,body):
                start,end=0,total-1
                match=re.match(r"bytes=(\d+)-(\d*)",self.headers.get("Range",""))
                if match:
                    start=int(match[1]);end=int(match[2]) if match[2] else end
                    if start>=total or end<start:
                        self.send_error(416);return
                    end=min(end,total-1)
                self.send_response(206 if match else 200)
                self.send_header("Content-Type","video/mp4")
                self.send_header("Accept-Ranges","bytes")
                self.send_header("Content-Length",str(end-start+1))
                if match:
                    self.send_header("Content-Range",f"bytes {start}-{end}/{total}")
                self.end_headers()
                if not body:return
                if match:
                    with lock:
                        ranges.add(start)
                        counts["active"]+=1
                        counts["max"]=max(counts["max"],counts["active"])
                try:
                    with src.open("rb") as f:
                        f.seek(start)
                        remaining=end-start+1
                        while remaining:
                            chunk=f.read(min(65536,remaining))
                            self.wfile.write(chunk)
                            remaining-=len(chunk)
                            time.sleep(.08)
                except (ConnectionResetError,BrokenPipeError,ConnectionAbortedError):
                    pass
                finally:
                    if match:
                        with lock: counts["active"]-=1
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            url=f"http://127.0.0.1:{server.server_port}/synthetic.mp4"
            job={"id":uuid.uuid4().hex,"title":"Range test","urls":[url],"folder":str(root/"out"),"segments":8}
            events=[]
            gate=SpaceGuard(lambda folder:(1,30*GIB,100*GIB))
            try:
                result=Path(supervise(job,lambda *a:events.append(a),lambda:False,stall_seconds=20,
                    space_check=lambda n:gate.reserve(job["id"],job["folder"],n,5,fresh=True),
                    space_monitor=lambda:gate.monitor(job["id"],job["folder"],5)))
            finally:gate.release(job["id"])
            assert any(a[3] and a[3]>0 and a[4] and a[4]>0 for a in events),events
            print("PASS: actual aria2 byte increments and transfer speed received by supervisor",flush=True)
            assert result.stat().st_size==total
            assert probe(result)[0]==240
            assert len(ranges)>1 and counts["max"]>1,(ranges,counts)
            print(f"PASS: {len(ranges)} distinct Range starts, {counts['max']} simultaneous requests; verified MP4",flush=True)
            server.shutdown()

if __name__=="__main__":
    main()