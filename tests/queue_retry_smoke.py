"""Temporary SQLite queue: defer, lower segments, work on another host, resume."""
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from transfer_policy import RetryableTransfer

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-queue-retry-") as temp:
        os.environ["LOCALAPPDATA"]=temp
        import server as app
        app.init()
        out=str(Path(temp)/"output")
        app.save_settings({"folder":out,"parallel":1,"segments":8})
        app.enqueue([{"title":"blocked","urls":["https://one.example/video/1"]},{"title":"next same host","urls":["https://one.example/video/2"]},
                     {"title":"other host","urls":["https://two.example/video/3"]}])
        first=app.claim_jobs()[0]
        assert first["title"]=="blocked"
        with patch.object(app,"supervise",side_effect=RetryableTransfer("No data")):
            app.execute(first)
        postponed=next(j for j in app.list_jobs() if j["title"]=="blocked")
        assert postponed["status"]=="odroczono" and postponed["effective_segments"]==4 and postponed["next_attempt"]>time.time()
        s=app.queue_summary()
        assert s["deferred"]==1 and s["waiting"]==2
        other=app.claim_jobs()[0]
        assert other["title"]=="other host"
        with patch.object(app,"supervise",return_value=str(Path(out)/"other.mp4")):app.execute(other)
        assert not app.claim_jobs() # host cooldown, no aggressive retry
        same=app.claim_jobs(now=time.time()+180)[0]
        assert same["title"]=="next same host" and same["effective_segments"]==4
        with patch.object(app,"supervise",return_value=str(Path(out)/"next.mp4")):app.execute(same)
        retry=app.claim_jobs(now=time.time()+180)[0]
        assert retry["title"]=="blocked" and retry["attempts"]==2 and retry["effective_segments"]==4
        with patch.object(app,"supervise",return_value=str(Path(out)/"blocked.mp4")):app.execute(retry)
        s=app.queue_summary()
        assert s["completed"]==3 and s["last_completed"] and s["deferred"]==0 and s["active"]==0
        assert all(j["finished_at"] for j in app.list_jobs())
        assert app.list_jobs(include_completed=False)==[]
        print("PASS: defer, host cooldown, other host first, reduced segments, resumed task, summary and timestamps",flush=True)

if __name__=="__main__":
    main()
