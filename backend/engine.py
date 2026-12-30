"""Media extraction, transfer, container conversion and verification."""
import errno
import itertools
import os
import json
import re
import shutil
import subprocess
import stat
import hashlib
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from quality import choose_format, selector, MAX_HEIGHT, source_mp4, number, eligible_video, video_evidence, VIDEO_EXTENSIONS
from transfer_policy import RetryableTransfer, retryable_error, http_status, permanent_access_error
from workdirs import make_workdir, clear_job_workspace
from disk_space import peak_budget, disk_error

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def valid_url(url):
    try:
        p = urlsplit(url)
        return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password
    except (ValueError, TypeError):
        return False

def run(args, timeout=None):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=CREATE_NO_WINDOW, check=True).stdout

def probe(path):
    raw = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=height,codec_name:format=duration,format_name", "-of", "json", str(path)], 45)
    data = json.loads(raw)
    if not data.get("streams"):
        raise ValueError("Brak strumienia obrazu")
    height = int(data["streams"][0].get("height", 0))
    if height < 1:
        raise ValueError("Nieznana rozdzielczość")
    return height, data.get("format", {})

def safe_title(title):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title or "video").strip(" .")
    title=re.sub(r"\.(?:mp4|ts|webm|mov|mkv|flv)$","",title,flags=re.I)
    title=(title or "video")[:110].rstrip(" .") or "video"
    # Windows device names (even with a file extension) are not valid filenames.
    stem=title.split(".")[0].strip().upper()
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])",stem):
        title="_"+title
    return title

@contextmanager
def publication_lock(directory):
    """Serialize publications without leaving a lock in the destination directory."""
    key=hashlib.sha256(os.path.normcase(str(directory.resolve())).encode("utf-8")).hexdigest()
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        create=kernel.CreateMutexW
        create.argtypes=[wintypes.LPVOID,wintypes.BOOL,wintypes.LPCWSTR];create.restype=wintypes.HANDLE
        wait=kernel.WaitForSingleObject
        wait.argtypes=[wintypes.HANDLE,wintypes.DWORD];wait.restype=wintypes.DWORD
        release=kernel.ReleaseMutex
        release.argtypes=[wintypes.HANDLE];release.restype=wintypes.BOOL
        close=kernel.CloseHandle
        close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
        handle=create(None,False,"Local\\TranyVidPublish_"+key)
        if not handle:raise ctypes.WinError(ctypes.get_last_error())
        try:
            if wait(handle,0xffffffff) not in (0,0x80):
                raise ctypes.WinError(ctypes.get_last_error())
            try:yield
            finally:release(handle)
        finally:close(handle)
    else:
        import fcntl
        control=Path(tempfile.gettempdir())/("tranyvid-publish-"+str(os.getuid()))
        control.mkdir(mode=0o700,exist_ok=True)
        with (control/(key+".lock")).open("a+b") as lock:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
            try:yield
            finally:fcntl.flock(lock.fileno(),fcntl.LOCK_UN)

def file_stamp(info):
    # Windows may report different st_ctime on path and handle for a freshly
    # closed file; use identity, size and last-write time there.
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,
            None if os.name=="nt" else info.st_ctime_ns)

def identical_snapshot(result,candidate):
    """Size prefilter, then exact byte comparison. Never follow a target symlink."""
    try:
        src_info=result.stat()
        dst_info=candidate.stat(follow_symlinks=False)
        if not stat.S_ISREG(dst_info.st_mode) or src_info.st_size!=dst_info.st_size:
            return None
        stamp=file_stamp(dst_info)
        with result.open("rb") as src,candidate.open("rb") as dst:
            if file_stamp(os.fstat(dst.fileno()))!=stamp:return None
            while True:
                a=src.read(1024*1024);b=dst.read(1024*1024)
                if a!=b:return None
                if not a:break
            if file_stamp(os.fstat(src.fileno()))!=file_stamp(src_info):return None
            if file_stamp(os.fstat(dst.fileno()))!=stamp:return None
        if file_stamp(candidate.stat(follow_symlinks=False))==stamp:return stamp
    except OSError:
        # Unreadable or concurrently moved existing entries are not safe to replace.
        pass
    return None

def publish_unique(result, directory, title):
    """Replace only a byte-identical verified MP4; give different content a suffix."""
    result=Path(result)
    directory=Path(directory)
    with publication_lock(directory):
        return _publish_locked(result,directory,safe_title(title))

def _publish_locked(result,directory,base):
    for n in itertools.count():
        candidate=directory / (base + (f"_{n}" if n else "") + ".mp4")
        if os.path.lexists(candidate):
            if result==candidate:return candidate
            snapshot=identical_snapshot(result,candidate)
            if snapshot is not None:
                try:
                    if file_stamp(candidate.stat(follow_symlinks=False))==snapshot:
                        os.replace(result,candidate)
                        # POSIX rename can be a no-op for two hard links to one inode.
                        if result.exists() and result!=candidate:
                            try:result.unlink()
                            except OSError:pass
                        return candidate
                except OSError:
                    # For example, a viewer has the target locked. Preserve it.
                    pass
            if os.path.lexists(candidate):continue
        try:
            if os.name=="nt":
                # Windows rename is atomic within this volume and fails if target exists.
                os.rename(result,candidate)
            else:
                # POSIX rename can overwrite; use atomic exclusive hard-link instead.
                try:
                    os.link(result,candidate)
                except OSError as exc:
                    if exc.errno not in (errno.EPERM,errno.EOPNOTSUPP,errno.ENOSYS,errno.EXDEV,errno.EMLINK):
                        raise
                    # Filesystems without hard links: exclusive creation, never overwrite.
                    created=False
                    try:
                        with candidate.open("xb") as dst:
                            created=True
                            with result.open("rb") as src:
                                shutil.copyfileobj(src,dst,1024*1024)
                    except Exception:
                        if created:
                            candidate.unlink(missing_ok=True)
                        raise
        except FileExistsError:
            continue
        except PermissionError:
            if os.path.lexists(candidate):
                continue
            raise
        if os.name!="nt":
            # Publication succeeded; never retry allocation due to a cleanup error.
            try:
                result.unlink()
            except OSError:
                pass
        return candidate

class QuietLogger:
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass

def common_opts():
    return {"quiet": True, "no_warnings": True, "logger": QuietLogger(),
            "noplaylist": True, "socket_timeout": 25, "retries": 4,
            "fragment_retries": 4, "skip_unavailable_fragments": False,
            "continuedl": True, "allow_unplayable_formats": False}

def format_failure(formats):
    if not formats:return "Ekstraktor nie zwrócił wariantów"
    usable=[f for f in formats if not f.get("has_drm")]
    videos=[f for f in usable if video_evidence(f)]
    if not usable or (not videos and any(f.get("has_drm") and video_evidence(f) for f in formats)):
        return "Rozpoznano wyłącznie warianty obrazu oznaczone jako DRM"
    if videos and all(number(f.get("height"))>MAX_HEIGHT for f in videos):
        return "Rozpoznane warianty obrazu przekraczają limit 1440p"
    if any(f.get("vcodec")!="none" and not number(f.get("height"))
           and (f.get("vcodec") or str(f.get("ext") or "").lower() in VIDEO_EXTENSIONS) for f in usable):
        return "Ekstraktor nie podał rozdzielczości; nie udało się jej potwierdzić"
    if not videos:return "Ekstraktor nie rozpoznał strumienia obrazu"
    return "Nie znaleziono wariantu spełniającego wymagania jakości"

def extraction_failure(exc):
    code=http_status(exc)
    if code in (401,403,451):
        return f"Serwer odmówił dostępu do materiału (HTTP {code})"
    if code in (404,410):
        return f"Adres materiału jest niedostępny (HTTP {code})"
    if retryable_error(exc):
        return f"Tymczasowy problem serwera (HTTP {code})" if code else "Tymczasowy błąd połączenia lub analizy"
    message=str(exc).lower()
    if "unsupported url" in message:return "Ekstraktor nie obsługuje tego adresu"
    if "drm" in message:return "Ekstraktor zgłosił zabezpieczenie DRM"
    if code:return f"Ekstraktor nie pobrał metadanych (HTTP {code})"
    return "Ekstraktor nie odczytał metadanych materiału ("+type(exc).__name__+")"

def resolve(urls, segments=8):
    import yt_dlp
    found = []
    failures=[]
    transient=[]
    for url in urls:
        if not valid_url(url):
            continue
        try:
            with yt_dlp.YoutubeDL(common_opts()) as ydl:
                info = ydl.extract_info(url, download=False)
            if not info or info.get("_type") in ("playlist", "multi_video") or info.get("is_live"):
                failures.append("Adres nie wskazuje pojedynczego dostępnego nagrania")
                continue
            formats = info.get("formats") or [info]
            # Probe unlabelled direct video dimensions, never DRM or explicitly audio-only.
            for f in formats:
                if not number(f.get("height")) and not f.get("has_drm") and f.get("protocol") in ("http", "https") and valid_url(f.get("url")):
                    if f.get("vcodec") != "none" and f.get("ext") in VIDEO_EXTENSIONS:
                        try:
                            height, _ = probe(f["url"])
                            f["height"] = height
                            if not f.get("vcodec"):
                                f["vcodec"] = "unknown"
                        except Exception:
                            pass
            chosen = choose_format(formats)
            if chosen:
                found.append((chosen[2], url, info, chosen))
            else:
                failures.append(format_failure(formats))
        except Exception as exc:
            detail=extraction_failure(exc)
            if retryable_error(exc):transient.append(detail)
            else:failures.append(detail)
    if not found:
        if transient:
            raise RetryableTransfer(transient[0])
        if failures:
            # Distinct causes from aliases are useful, without disclosing raw URLs.
            raise ValueError("; ".join(dict.fromkeys(failures))[:230])
        raise ValueError("Brak prawidłowych adresów materiału")
    _, url, info, chosen = max(found, key=lambda item: item[0])
    return url, info, chosen

def transfer(job, update, canceled, activity=None, selection=None, disk_check=None):
    import yt_dlp
    directory = Path(job["folder"])
    directory.mkdir(parents=True, exist_ok=True)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Brak FFmpeg lub FFprobe w PATH")
    if disk_check is None and shutil.disk_usage(directory).free < 100 * 1024**2:
        raise ValueError("Mniej niż 100 MB wolnego miejsca")
    update("analiza", 0, "Wybieranie jakości")
    url, info, choice = resolve(job["urls"])
    video, audio, _ = choice
    if disk_check:disk_check(peak_budget(video,audio,info.get("duration")))
    work = make_workdir(directory,job["id"])
    height = int(video["height"])
    title = safe_title(job["title"] or info.get("title") or "video")

    def progress(data):
        if canceled():
            raise InterruptedError("Anulowano")
        if data.get("status") == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            percent = min(99, round(100 * data.get("downloaded_bytes", 0) / total, 1)) if total else 0
            speed = data.get("speed") or 0
            if activity:activity(data.get("downloaded_bytes") or 0,total,speed)
            update("pobieranie", percent, f"{height}p | {speed / 1024**2:.1f} MB/s")
        elif data.get("status") == "finished":
            update("pobieranie", 99, "Finalizacja transferu")

    def fresh_selector(ctx):
        nonlocal height
        formats=ctx.get("formats", [])
        # Preserve a size verified by FFprobe for the same unlabelled direct format,
        # even when another lower-resolution format already has a declared size.
        for f in formats:
            if f.get("format_id")==video.get("format_id") and not f.get("has_drm") and not number(f.get("height")):
                f["height"]=int(video["height"])
                f["vcodec"]=f.get("vcodec") or "unknown"
        chosen=choose_format(formats)
        if chosen is None:
            raise ValueError("Wariant jakości nie jest już dostępny")
        selected, sound, _=chosen
        if disk_check:disk_check(peak_budget(selected,sound,ctx.get("duration") or info.get("duration")))
        height=int(selected["height"])
        container="MP4" if source_mp4(selected) else str(selected.get("ext") or "strumień").upper()
        if str(selected.get("protocol","")).startswith("m3u8"):container="HLS → MP4"
        elif container!="MP4":container+=" → MP4"
        possible=sorted({int(number(f.get("height"))) for f in formats if eligible_video(f)},reverse=True)
        fingerprint={"id":str(selected.get("format_id")),"height":height,
                     "ext":selected.get("ext"),"vcodec":selected.get("vcodec"),
                     "audio":str(sound.get("format_id")) if sound else None,
                     "protocol":selected.get("protocol")}
        marker=work/"selection.json"
        try:previous=json.loads(marker.read_text(encoding="utf-8"))
        except (OSError,ValueError):previous=None
        if fingerprint!=previous:
            # Never reuse fragments belonging to a different or unknown quality.
            for partial in work.iterdir():
                if partial.name.startswith("media.") or partial.name=="verified.mp4":
                    if partial.is_file() or partial.is_symlink():partial.unlink()
            marker.write_text(json.dumps(fingerprint),encoding="utf-8")
        if selection:selection(height,container,possible)
        update("pobieranie",0,f"{height}p | {container}")
        yield from selector(chosen)

    opts = common_opts()
    opts.update({"format": fresh_selector,
                 "outtmpl": str(work / "media.%(ext)s"),
                 "merge_output_format": "mkv",
                 "progress_hooks": [progress],
                 "concurrent_fragment_downloads": job["segments"],
                 "overwrites": False,
                 "nopart": False,
                 "fixup": "detect_or_warn"})

    aria = shutil.which("aria2c")
    if aria and job["segments"] > 1:
        opts["external_downloader"] = {"http": aria, "https": aria, "default": "native"}
        opts["external_downloader_args"] = {"aria2c": [
            "-x", str(job["segments"]), "-s", str(job["segments"]), "-k", "1M",
            "--max-tries=4", "--continue=true", "--file-allocation=none", "--summary-interval=1", "--auto-save-interval=5", "--show-console-readout=true"]}
    if canceled():
        raise InterruptedError("Anulowano")
    update("pobieranie", 0, f"{height}p | {'aria2/HLS' if aria else 'native/HLS'}")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        if not aria or canceled() or permanent_access_error(exc) or disk_error(exc):
            raise
        # Server or external downloader declined the transfer; use native downloader.
        opts.pop("external_downloader", None)
        opts.pop("external_downloader_args", None)
        # Keep aria2-controlled incomplete files intact; native resumes only its own .part.
        for marker in work.glob("*.aria2"):
            raise RetryableTransfer("aria2 pozostawił transfer częściowy; wznowienie po przerwie")
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    if canceled():
        raise InterruptedError("Anulowano")

    source = next((p for p in work.iterdir() if p.name.startswith("media.") and
                   p.suffix.lower() in (".mp4", ".ts", ".webm", ".mkv", ".mov", ".flv") and
                   not re.search(r"\.f\d+\.", p.name)), None)
    if not source:
        raise RuntimeError("Nie odnaleziono kompletnego pliku")
    sh, _ = probe(source)
    if sh > MAX_HEIGHT:
        raise ValueError("Plik przekracza 1440p i nie zostanie opublikowany")
    if sh != height:
        raise ValueError(f"Otrzymano {sh}p zamiast wybranego {height}p; plik nie zostanie opublikowany")
    update("konwersja", 99, "Weryfikacja / MP4")
    result = work / "verified.mp4"
    if source.suffix.lower() == ".mp4":
        result = source
    else:
        if disk_check:disk_check(int(source.stat().st_size*1.35))
        base = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(source),
                "-map", "0:v:0", "-map", "0:a:0?"]
        try:
            run(base + ["-c", "copy", "-movflags", "+faststart", str(result)])
        except subprocess.CalledProcessError:
            update("konwersja", 99, "Remux niemożliwy: kodowanie awaryjne")
            run(base + ["-c:v", "libx264", "-preset", "fast", "-crf", "18",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(result)])
    result_height, metadata = probe(result)
    if result_height != sh or "mp4" not in metadata.get("format_name", "") or float(metadata.get("duration") or 0) <= 0:
        raise RuntimeError("Nieudana kontrola MP4; źródło pozostaje zachowane")
    if canceled():
        raise InterruptedError("Anulowano")
    final=publish_unique(result,directory,title)
    # A cleanup problem must not mark an already published MP4 as failed.
    clear_job_workspace(directory,job["id"])
    return str(final)