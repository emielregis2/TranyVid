"""Manual single-item acceptance test using an authorized URL and folder.

This deliberately does not follow related links. No browser cookies are imported.
"""
import argparse
import sys
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
from engine import transfer, valid_url, probe

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url")
    parser.add_argument("--folder")
    parser.add_argument("--segments",type=int,choices=(1,4,8,16),default=8)
    parser.add_argument("--authorized",action="store_true")
    args=parser.parse_args()
    url=args.url or input("URL materiału: ").strip()
    folder=args.folder or input("Pełna ścieżka katalogu: ").strip()
    if not valid_url(url) or not Path(folder).is_absolute():
        parser.error("Wymagany adres HTTP(S) i pełna ścieżka")
    if not args.authorized:
        if input("Czy masz uprawnienia do zapisu materiału? [tak/N] ").strip().lower()!="tak":
            return
    job={"id":uuid.uuid4().hex,"title":"","urls":[url],"folder":folder,"segments":args.segments}
    def progress(status, percent, detail):
        print(f"{status}: {percent}% {detail}",flush=True)
    file=transfer(job,progress,lambda:False)
    height,meta=probe(file)
    print(f"PASS: {height}p, MP4, {Path(file).stat().st_size} B",flush=True)

if __name__=="__main__":
    main()
