"""One-time Windows registration for this unpacked Chrome extension."""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NAME="com.tranyvid.host"
ID=re.compile(r"^[a-p]{32}$")
REGISTRY=r"Software\Google\Chrome\NativeMessagingHosts"+chr(92)+NAME

def discover(profile_root,extension):
    """Only collect IDs whose installed path matches this exact project."""
    expected=os.path.normcase(os.path.normpath(str(Path(extension).resolve())))
    found=set()
    for profile in Path(profile_root).iterdir() if Path(profile_root).is_dir() else []:
        if not profile.is_dir():continue
        for filename in ("Preferences","Secure Preferences"):
            try:obj=json.loads((profile/filename).read_text(encoding="utf-8"))
            except (OSError,ValueError):continue
            entries=obj.get("extensions",{}).get("settings",{})
            if not isinstance(entries,dict):continue
            for ext_id,info in entries.items():
                if not ID.fullmatch(ext_id) or not isinstance(info,dict):continue
                path=info.get("path")
                if not isinstance(path,str) or not Path(path).is_absolute():continue
                try:actual=os.path.normcase(os.path.normpath(str(Path(path).resolve())))
                except (OSError,ValueError,RuntimeError):continue
                if actual==expected:found.add(ext_id)
    return sorted(found)

def manifest(ids,exe):
    if not ids or any(not ID.fullmatch(i) for i in ids):
        raise ValueError("Nieprawidłowy identyfikator rozszerzenia")
    return {"name":NAME,"description":"TranyVid local engine bootstrap",
            "path":str(Path(exe).resolve()),"type":"stdio",
            "allowed_origins":["chrome-extension://"+i+"/" for i in sorted(set(ids))]}

def build_host():
    windows=Path(os.environ["WINDIR"])
    candidates=[windows/"Microsoft.NET"/arch/"v4.0.30319"/"csc.exe"
                for arch in ("Framework64","Framework")]
    compiler=next((x for x in candidates if x.is_file()),None)
    if compiler is None:raise RuntimeError("Brak kompilatora .NET Framework 4.x (csc.exe)")
    out=ROOT/"build"/"TranyVidHost.exe";out.parent.mkdir(exist_ok=True)
    subprocess.run([str(compiler),"/nologo","/target:exe","/optimize+","/reference:System.Web.Extensions.dll",
                    "/out:"+str(out),str(ROOT/"native_host"/"TranyVidHost.cs")],check=True)
    return out

def register(ids):
    if os.name!="nt":raise RuntimeError("Rejestracja wymaga systemu Windows")
    import winreg
    if not (ROOT/".venv"/"Scripts"/"pythonw.exe").is_file():raise RuntimeError("Najpierw wykonaj instalację Python")
    exe=build_host()
    data=Path(os.environ["LOCALAPPDATA"])/"TranyVid";data.mkdir(parents=True,exist_ok=True)
    path=data/"native-host.json"
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(manifest(ids,exe),ensure_ascii=False),encoding="utf-8")
    os.replace(temp,path)
    # Chrome checks both Windows registry views. Only current-user registration.
    access=winreg.KEY_WRITE
    for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,REGISTRY,0,access|view) as key:
            winreg.SetValueEx(key,"",0,winreg.REG_SZ,str(path))
    print("Zarejestrowano TranyVid dla rozszerzeń:",", ".join(ids))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--extension-id",action="append",default=[])
    parser.add_argument("--prompt",action="store_true")
    args=parser.parse_args()
    profiles=Path(os.environ["LOCALAPPDATA"])/"Google"/"Chrome"/"User Data"
    ids=sorted(set(args.extension_id or discover(profiles,ROOT/"chrome_extension")))
    if not ids and args.prompt:
        print("Otwórz chrome://extensions, włącz tryb programisty i odczytaj identyfikator TranyVid.")
        ids=[input("Identyfikator rozszerzenia: ").strip()]
    if not ids or any(not ID.fullmatch(i) for i in ids):
        parser.error("Nie znaleziono identyfikatora. Najpierw załaduj rozszerzenie Chrome.")
    register(ids)

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print("Rejestracja nie powiodła się:",str(exc),file=sys.stderr)
        sys.exit(1)
