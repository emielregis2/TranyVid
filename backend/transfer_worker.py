"""Dedicated child per job; structured progress on stdout; private inputs via stdin."""
import json
import re
import sys
import time
from engine import transfer
from transfer_policy import retryable_error
from disk_space import disk_error

PREFIX="TRANYVID_EVENT:"
def emit(event,**fields):
    print(PREFIX+json.dumps({"event":event,**fields},ensure_ascii=True),flush=True)

def main():
    job=json.loads(sys.stdin.readline())
    last=0
    def update(status, percent, detail):
        emit("stage",status=status,percent=percent,detail=detail)
    def activity(downloaded,total,speed):
        nonlocal last
        now=time.monotonic()
        if now-last>=0.35:
            last=now
            emit("bytes",downloaded=downloaded,total=total,speed=speed)
    def disk_check(required):
        emit("space_request",required=int(required))
        answer=json.loads(sys.stdin.readline())
        if answer.get("ok") is not True:raise RuntimeError("Brak potwierdzenia miejsca")
    try:
        path=transfer(job,update,lambda:False,activity=activity,
                      selection=lambda height,container,available:emit("selection",height=height,container=container,available=available),
                      disk_check=disk_check if job.get("disk_guard") else None)
        emit("result",path=path)
    except Exception as exc:
        retry=retryable_error(exc)
        detail=str(exc).splitlines()[0][:240] if isinstance(exc,(ValueError,RuntimeError,FileExistsError,InterruptedError)) else type(exc).__name__
        detail=re.sub(r"https?://\S+","[URL]",detail)
        emit("error",retryable=retry,disk_full=disk_error(exc),detail=detail or "Błąd transferu")
        sys.exit(1)

if __name__=="__main__":
    main()
