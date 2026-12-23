"""Verify loopback API authorization and active-folder semantics without browser or downloads."""
import os
import sys
import json
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-api-") as temp:
        os.environ["LOCALAPPDATA"]=temp
        import server as app
        app.init()
        with app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as httpd:
            app.PORT=httpd.server_port
            base=f"http://127.0.0.1:{app.PORT}"
            threading.Thread(target=httpd.serve_forever,daemon=True).start()
            origin="chrome-extension://"+("a"*32)
            def call(path,payload=None,token=app.TOKEN,source=origin):
                data=json.dumps(payload).encode() if payload is not None else None
                req=urllib.request.Request(base+path,data=data,headers={"X-TranyVid-Token":token,"Origin":source,"Content-Type":"application/json"})
                try:
                    with urllib.request.urlopen(req,timeout=5) as res:
                        return res.status,json.load(res)
                except urllib.error.HTTPError as error:
                    return error.code,json.load(error)
            assert call("/settings",token="invalid")[0]==403
            assert call("/settings",source="https://example.com")[0]==403
            assert call("/settings")[0]==200
            target=str(Path(temp)/"download")
            assert call("/settings",{"folder":target})[1]["folder"]==target
            item={"urls":["https://example.com/video.mp4"],"title":"Neutral"}
            assert call("/enqueue",{"items":[item]})[1]["added"]==1
            assert call("/jobs")[1][0]["folder"]==target
            assert call("/enqueue",{"items":[item]})[1]["skipped"]==1
            print("PASS: authorized and unauthorized API, folder change, enqueue, duplicate detection",flush=True)
            httpd.shutdown()

if __name__=="__main__":
    main()
