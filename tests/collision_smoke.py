"""Download two real neutral test videos with identical names in parallel."""
import functools
import sys
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from engine import transfer,probe,run

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-collision-") as temp:
        root=Path(temp);src=root/"src";src.mkdir();out=root/"out";out.mkdir()
        for name,width,height in (("a.mp4",320,240),("b.mp4",640,360),("c.mp4",854,480),("d.mp4",1280,720)):
            run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"testsrc2=size={width}x{height}:rate=8","-t","1.5","-c:v","libx264","-preset","ultrafast",str(src/name)])
        original=out/"Test video.mp4";original.write_bytes((src/"a.mp4").read_bytes())
        existing=out/"Test video_1.mp4";existing.write_bytes((src/"b.mp4").read_bytes())
        old=[original.read_bytes(),existing.read_bytes()]
        with ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(src))) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def download(name):
                job={"id":uuid.uuid4().hex,"title":"Test video","urls":[f"http://127.0.0.1:{server.server_port}/{name}"],"folder":str(out),"segments":1}
                return Path(transfer(job,lambda *a:None,lambda:False))
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(download,["a.mp4","b.mp4"]))
            assert {p.name for p in results}=={"Test video.mp4","Test video_1.mp4"}
            assert sorted(probe(p)[0] for p in results)==[240,360]
            assert original.read_bytes()==old[0] and existing.read_bytes()==old[1]
            with ThreadPoolExecutor(max_workers=2) as pool:
                new=list(pool.map(download,["c.mp4","d.mp4"]))
            assert {p.name for p in new}=={"Test video_2.mp4","Test video_3.mp4"}
            assert sorted(probe(p)[0] for p in new)==[480,720]
            assert original.read_bytes()==old[0] and existing.read_bytes()==old[1]
            print("PASS: parallel MP4s: identical files replaced, distinct files get _2 and _3",flush=True)
            server.shutdown()

if __name__=="__main__":
    main()