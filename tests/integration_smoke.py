"""Neutral local HTTP smoke test; creates only temporary files."""
import os
import sys
import tempfile
import threading
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
from engine import run, transfer, probe

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-test-") as temp:
        root=Path(temp)
        src=root/"sources"
        src.mkdir()
        # Synthetic colour pattern and tone; no online material.
        run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=size=320x240:rate=15",
             "-f","lavfi","-i","sine=frequency=440","-t","2","-c:v","libx264","-c:a","aac",str(src/"sample.mp4")])
        run(["ffmpeg","-v","error","-y","-i",str(src/"sample.mp4"),"-c","copy","-f","mpegts",str(src/"sample.ts")])
        with ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(src))) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            for ext in ("mp4","ts"):
                url=f"http://127.0.0.1:{server.server_port}/sample.{ext}"
                job={"id":uuid.uuid4().hex,"title":"Test "+ext,"urls":[url],"folder":str(root/"output"),"segments":1}
                file=transfer(job,lambda *a:print("stage:",a,flush=True),lambda:False)
                height,meta=probe(file)
                assert height==240 and "mp4" in meta["format_name"] and Path(file).suffix==".mp4"
                print(ext+" -> MP4 PASS",flush=True)
            server.shutdown()
        os.environ["LOCALAPPDATA"]=str(root/"state")
        import server as queue
        queue.init()
        folder1=root/"category1"
        folder2=root/"category2"
        queue.save_settings({"folder":str(folder1)})
        queue.enqueue([{"title":"Test1","urls":["https://example.com/1.mp4"]}])
        queue.save_settings({"folder":str(folder2)})
        queue.enqueue([{"title":"Test2","urls":["https://example.com/2.mp4"]}])
        items=queue.list_jobs()
        assert items[0]["folder"]==str(folder2) and items[1]["folder"]==str(folder2)
        assert queue.enqueue([{"title":"Test2","urls":["https://example.com/2.mp4"]}])["skipped"]==1
        print("Folder redirection & duplicate prevention PASS",flush=True)

if __name__=="__main__":
    main()
