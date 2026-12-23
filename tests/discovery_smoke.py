"""Regression: quality controls excluded; 25 detected films, 13 selected by default."""
import base64
import functools
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-discovery-") as temp:
        root=Path(temp);src=root/"fixture";src.mkdir()
        # Neutral single-pixel image, served locally; no external resources.
        (src/"cover.png").write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0o8AAAAASUVORK5CYII="))
        variants=[]
        for i in range(14):
            h=(240,360,480,720,1080,1440,2160)[i//2]
            label=f"Download MP4 ({h}p, AV1, 30.58 MB)" if i%2==0 else f"MP4 ({h}p, h264, 37.24 MB)"
            href=f"/download/{i}/movie.mp4" if i%2==0 else f"/download/{i}"
            variants.append(f'<a href="{href}">{label}</a>')
        cards=[]
        for i in range(1,13):
            href=f"/video-{i}/neutral-clip-{i}/"
            title=f"Neutral clip {i}"
            if i<=4:
                cards.append(f'<article><a href="{href}" title="{title}">{title}</a><a href="{href}"><img data-src="/cover.png" alt="{title}"></a><span>00:05</span></article>')
            elif i<=8:
                cards.append(f'<div class="tile"><a href="{href}"><span class="thumb" style="background-image:url(/cover.png);display:block;width:120px;height:80px"></span></a><a href="{href}" title="{title}">{title}</a></div>')
            else:
                cards.append(f'<div class="tile"><img data-original="/cover.png" alt="{title}"><a href="{href}" title="{title}">{title}</a><span>00:08</span></div>')
        extras=[f'<article><a href="/video-extra-{i}/neutral-extra-{i}/" title="Extra clip {i}"><img src="/cover.png" alt="Extra clip {i}"></a></article>' for i in range(1,13)]
        (src/"index.html").write_text('<!doctype html><meta charset="utf-8"><title>Neutral main</title><main><video poster="/cover.png" preload="none"><source src="/primary.mp4"></video><div class="downloads">'+''.join(variants)+'</div><section id="extraRecommendations" hidden>'+''.join(extras)+'</section><h2>Related videos</h2><section>'+''.join(cards)+'</section></main><nav><a href="/videos">All videos</a><a href="/documentation">Help</a></nav>',encoding="utf-8")
        with ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(src))) as fixture:
            threading.Thread(target=fixture.serve_forever,daemon=True).start()
            base=f"http://127.0.0.1:{fixture.server_port}"
            ext=str(ROOT/"chrome_extension")
            with sync_playwright() as pw:
                context=pw.chromium.launch_persistent_context(str(root/"profile"),channel="chromium",headless=True,
                    args=[f"--disable-extensions-except={ext}",f"--load-extension={ext}"],viewport={"width":1100,"height":800})
                try:
                    worker=context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker",timeout=20000)
                    eid=worker.url.split("/")[2]
                    source=context.pages[0] if context.pages else context.new_page();source.goto(base+"/index.html")
                    tabs=worker.evaluate("async () => await chrome.tabs.query({})")
                    tid=next(t["id"] for t in tabs if t.get("url")==base+"/index.html")
                    panel=context.new_page()
                    errors=[];panel.on("pageerror",lambda e:errors.append(str(e)))
                    panel.goto(f"chrome-extension://{eid}/popup.html?sourceTab={tid}")
                    expect(panel.locator(".video")).to_have_count(13,timeout=15000)
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 13")
                    expect(panel.locator("#scanStatus")).to_contain_text("Pominięto 14 linków")
                    expect(panel.locator("#videos")).not_to_contain_text("Download MP4")
                    expect(panel.locator("#videos")).not_to_contain_text("h264")
                    for i in range(1,13):expect(panel.locator("#videos")).to_contain_text(f"Neutral clip {i}")
                    expect(panel.locator(".thumbnail")).to_have_count(13)
                    panel.wait_for_function("() => Array.from(document.querySelectorAll('.thumbnail')).length===13 && Array.from(document.querySelectorAll('.thumbnail')).every(i=>i.complete&&i.naturalWidth>0)",timeout=10000)
                    expect(panel.locator("#scanStatus")).to_contain_text("24 powiązanych")
                    expect(panel.locator("#scanStatus")).to_contain_text("Domyślna lista: 13")
                    expect(panel.locator("#showMore")).to_have_text("Pokaż więcej (+12)")
                    expect(panel.locator("#videos")).not_to_contain_text("Extra clip")
                    assert panel.evaluate("selectedCandidates().length")==13
                    panel.locator("#showMore").click()
                    expect(panel.locator(".video")).to_have_count(25)
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 25")
                    expect(panel.locator(".video input").nth(13)).not_to_be_checked()
                    expect(panel.locator(".video").nth(13)).to_contain_text("Extra clip 1")
                    panel.locator(".video input").nth(13).check()
                    expect(panel.locator("#selectedCount")).to_have_text("14 / 25")
                    assert panel.evaluate("selectedCandidates().length")==14
                    panel.locator("#showMore").click()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 13")
                    assert panel.evaluate("selectedCandidates().length")==13
                    panel.locator("#showMore").click()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 25")
                    panel.locator("#selectAll").click()
                    expect(panel.locator("#selectedCount")).to_have_text("25 / 25")
                    panel.locator("#showMore").click()
                    panel.locator("#selectNone").click()
                    expect(panel.locator("#selectedCount")).to_have_text("0 / 13")
                    panel.locator("#selectAll").click()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 13")
                    panel.locator("#showMore").click()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 25")
                    panel.locator("#selectAll").click()
                    panel.locator("#scan").click()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 13")
                    # All 24 related cards rendered: the same default cap applies.
                    source.evaluate("document.getElementById('extraRecommendations').hidden=false")
                    panel.locator("#scan").click()
                    expect(panel.locator("#scan")).to_be_enabled()
                    expect(panel.locator("#selectedCount")).to_have_text("13 / 13")
                    expect(panel.locator("#showMore")).to_have_text("Pokaż więcej (+12)")
                    expect(panel.locator(".video").nth(1)).to_contain_text("Extra clip 1")
                    expect(panel.locator("#videos")).not_to_contain_text("Neutral clip")
                    assert panel.evaluate("selectedCandidates().length")==13
                    assert not errors,errors
                    print("PASS: 25 unique films detected, 13 default, 12 hidden or overflow optional; quality controls excluded; visible priority, thumbnails, explicit selections, collapse and rescan verified",flush=True)
                finally:context.close()
            fixture.shutdown()

if __name__=="__main__":
    main()
