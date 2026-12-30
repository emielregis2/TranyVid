"""Conservative, per-volume disk admission and runtime headroom."""
import errno
import math
import os
import shutil
import threading
import time
from pathlib import Path

GIB=1024**3
DEFAULT_RESERVE_GIB=5
UNKNOWN_BUDGET=GIB
ANALYSIS_BUDGET=64*1024**2
CHECK_INTERVAL=1.0

class DiskSpaceWait(RuntimeError):
    def __init__(self, required, detail="Oczekiwanie na wolne miejsce na dysku"):
        super().__init__(detail)
        self.required=max(0,int(required))

def disk_error(exc):
    if isinstance(exc,DiskSpaceWait):return True
    if getattr(exc,"errno",None)==errno.ENOSPC or getattr(exc,"winerror",None) in (39,112):return True
    s=str(exc).lower()
    return any(x in s for x in ("no space left on device","not enough space on the disk","disk full",
                                 "not enough disk space","brak miejsca na dysku","insufficient disk space"))

def positive(value):
    try:
        n=float(value or 0)
        return n if math.isfinite(n) and n>0 else 0
    except (ValueError,TypeError,OverflowError):return 0

def stream_bytes(fmt,duration):
    size=positive(fmt.get("filesize")) or positive(fmt.get("filesize_approx"))
    if size:return int(size)
    rate=positive(fmt.get("tbr")) or positive(fmt.get("vbr")) or positive(fmt.get("abr"))
    duration=positive(fmt.get("duration")) or positive(duration)
    return int(rate*1000*duration/8) if rate and duration else 0

def peak_budget(video,audio,duration):
    """Plan for download, split-stream merge and an additional MP4 copy.
    Sizes are estimates; unknown streams are monitored continuously."""
    v=stream_bytes(video,duration)
    a=stream_bytes(audio,duration) if audio else 0
    unknown=not v or (audio is not None and not a)
    estimate=v+a
    if audio and not a:estimate+=256*1024**2
    if not v:estimate+=UNKNOWN_BUDGET
    # General conversion/merge safety margin. Even direct MP4 may need fixup.
    return max(UNKNOWN_BUDGET if unknown else 64*1024**2, math.ceil(estimate*(3.25 if audio else 2.25)))

def volume_info(folder):
    """Use the actual filesystem of the closest existing ancestor, including mounts."""
    path=Path(folder)
    if not path.is_absolute():raise OSError("Non-absolute destination")
    for candidate in (path,*path.parents):
        try:
            st=candidate.stat()
            if not candidate.is_dir():raise OSError("Destination is not a directory")
            usage=shutil.disk_usage(candidate)
            return st.st_dev,int(usage.free),int(usage.total)
        except FileNotFoundError:
            continue
    raise OSError("Destination volume is unavailable")

class SpaceGuard:
    """Reservations are deliberately conservative: other active jobs count at
    their full projected budget even as their writes reduce physical free space.
    This can delay a job briefly, but cannot double-spend a known budget."""
    def __init__(self,reader=None):
        self.reader=reader or volume_info
        self.lock=threading.RLock()
        self.reservations={}
        self.snapshots={}
    def snapshot(self,folder,fresh=False):
        key=os.path.normcase(os.path.normpath(str(folder)))
        now=time.monotonic()
        old=self.snapshots.get(key)
        if not fresh and old and now-old[0]<CHECK_INTERVAL:return old[1]
        try:result=self.reader(folder)
        except (OSError,ValueError,RuntimeError):result=None
        self.snapshots[key]=(now,result)
        return result
    def reserve(self,jid,folder,required,reserve_gib,fresh=False):
        required=max(0,int(required))
        with self.lock:
            info=self.snapshot(folder,fresh)
            if info is None:raise DiskSpaceWait(required,"Dysk docelowy niedostępny — oczekiwanie")
            volume,free,_=info
            others=sum(n for other,(dev,n) in self.reservations.items() if other!=jid and dev==volume)
            if free-reserve_gib*GIB-others<required:
                raise DiskSpaceWait(required,"Brak wolnego miejsca lub rezerwy dla równoległych transferów")
            self.reservations[jid]=(volume,required)
    def monitor(self,jid,folder,reserve_gib):
        with self.lock:
            info=self.snapshot(folder)
            required=self.reservations.get(jid,(None,UNKNOWN_BUDGET))[1]
            if info is None:raise DiskSpaceWait(required,"Dysk docelowy niedostępny — transfer wstrzymany")
            if info[1]<=reserve_gib*GIB:
                raise DiskSpaceWait(required,"Osiągnięto rezerwę dysku — transfer wstrzymany")
    def release(self,jid):
        with self.lock:self.reservations.pop(jid,None)
    def view(self,folder,reserve_gib):
        with self.lock:
            info=self.snapshot(folder)
            return {"free_bytes":info[1] if info else None,
                    "total_bytes":info[2] if info else None,
                    "reserve_bytes":reserve_gib*GIB,
                    "available":bool(info and info[1]>reserve_gib*GIB)}
