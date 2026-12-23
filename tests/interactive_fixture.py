"""Interactive, neutral local test page for the installed Chrome extension."""
import functools
import os
import sys
import webbrowser
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from engine import run

def make(path,width,height):
    if not path.exists():
        run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"testsrc2=size={width}x{height}:rate=8",
             "-f","lavfi","-i","sine=frequency=440","-t","2","-c:v","libx264","-preset","ultrafast","-c:a","aac",str(path)])

def main():
    directory=Path(os.environ["LOCALAPPDATA"])/"TranyVid"/"interactive-test"
    src=directory/"sources";src.mkdir(parents=True,exist_ok=True)
    (directory/"downloads-a").mkdir(exist_ok=True)
    (directory/"downloads-b").mkdir(exist_ok=True)
    make(src/"main360.mp4",640,360)
    make(src/"main720.mp4",1280,720)
    make(src/"related480.ts",854,480)
    make(src/"related240.mp4",320,240)
    if not (src/"cover.png").exists():
        run(["ffmpeg","-v","error","-y","-i",str(src/"main360.mp4"),"-frames:v","1",str(src/"cover.png")])
    (src/"index.html").write_text("""<!doctype html><html lang="pl"><meta charset="utf-8"><title>TranyVid — test użytkownika</title>
<style>body{margin:40px auto;max-width:900px;background:#10141c;color:#eee;font:18px Segoe UI,sans-serif}video{width:100%;max-height:380px;background:#222}a{color:#86e2d2;text-decoration:none}article{display:inline-block;margin:12px 20px 12px 0}img{display:block;width:220px;border-radius:8px}p{color:#bbc8d5}</style><main><h1>Test integracji TranyVid</h1>
<p>Neutralne, syntetyczne materiały. Otwórz ikonę rozszerzenia, sprawdź jakość, wybierz pliki i dodaj je do kolejki.</p>
<video poster="/cover.png" controls preload="none"><source src="/main360.mp4"><source src="/main720.mp4"></video>
<h2>Filmy powiązane</h2><article class="video-card"><a href="/related480.ts" title="Test TS 480p"><img src="/cover.png" alt="Test TS">00:02 · 480p TS</a></article>
<article class="video-card"><a href="/related240.mp4" title="Test MP4 240p"><img src="/cover.png" alt="Test MP4">00:02 · 240p MP4</a></article></main></html>""",encoding="utf-8")
    print("TranyVid fixture: http://127.0.0.1:18746/",flush=True)
    print("Katalog A:",directory/"downloads-a",flush=True)
    print("Katalog B:",directory/"downloads-b",flush=True)
    with ThreadingHTTPServer(("127.0.0.1",18746),functools.partial(SimpleHTTPRequestHandler,directory=str(src))) as server:
        server.serve_forever()

if __name__=="__main__":
    main()
