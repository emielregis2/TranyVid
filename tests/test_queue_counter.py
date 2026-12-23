"""Counter reset is non-destructive, persistent, and counts future successes."""
import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))

class QueueCounterTests(unittest.TestCase):
    def test_reset_migration_and_future_success(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{"LOCALAPPDATA":temp}):
            spec=importlib.util.spec_from_file_location("counter_server_test",ROOT/"backend"/"server.py")
            app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
            # Original schema before migrations, including an old completion without timestamp.
            with app.connect() as db:
                db.execute("""CREATE TABLE jobs (id TEXT PRIMARY KEY,title TEXT NOT NULL,urls TEXT NOT NULL,
                    folder TEXT NOT NULL,segments INTEGER NOT NULL,status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,detail TEXT NOT NULL DEFAULT '',result TEXT,
                    created REAL NOT NULL,UNIQUE(urls,folder))""")
                db.execute("INSERT INTO jobs(id,title,urls,folder,segments,status,created) VALUES(?,?,?,?,?,?,?)",
                    ("legacy","Legacy",'["https://example.test/legacy"]',temp,8,"gotowe",1))
            app.init()
            out=Path(temp)/"output";app.save_settings({"folder":str(out)})
            statuses=["gotowe","pobieranie","oczekuje","odroczono","błąd","anulowano"]
            items=[{"title":"Test "+str(i),"urls":["https://example.test/video/"+str(i)]} for i in range(len(statuses))]
            self.assertEqual(app.enqueue(items)["added"],len(statuses))
            final=out/"published.mp4";final.write_bytes(b"published")
            with app.connect() as db:
                for i,status in enumerate(statuses):
                    db.execute("UPDATE jobs SET status=?,finished_at=?,progress=20,bytes_downloaded=123 WHERE title=?",
                        (status,10 if status=="gotowe" else None,"Test "+str(i)))
                db.execute("UPDATE jobs SET result=? WHERE title='Test 0'",(str(final),))
                before=[dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY id")]
            old=app.queue_summary()
            self.assertEqual((old["total"],old["completed"],old["unknown_completed"],old["last_completed"]),(7,2,1,10))
            summary=app.reset_queue_counter()
            self.assertEqual((summary["total"],summary["completed"],summary["last_completed"],summary["unknown_completed"]),(5,0,None,0))
            for key in ("active","waiting","deferred","errors","canceled"):
                self.assertEqual(summary[key],old[key])
            with app.connect() as db:
                after=[dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY id")]
            self.assertEqual(len(before),len(after))
            for a,b in zip(before,after):
                flag=b.pop("counter_hidden")
                a.pop("counter_hidden")
                self.assertEqual(a,b)
                self.assertEqual(flag,int(a["status"]=="gotowe"))
            self.assertEqual(final.read_bytes(),b"published")
            self.assertEqual(app.enqueue([items[0]])["added"],0)
            self.assertEqual(app.reset_queue_counter(),summary)
            # A process restart retains the reset; active claims may be requeued normally.
            app.init()
            self.assertEqual(app.queue_summary()["completed"],0)
            with app.connect() as db:
                row=dict(db.execute("SELECT * FROM jobs WHERE title='Test 1'").fetchone())
            with patch.object(app,"supervise",return_value=str(final)),patch.object(app,"clear_job_workspace"):
                app.execute(row)
            new=app.queue_summary()
            self.assertEqual((new["completed"],new["total"]),(1,5))
            self.assertIsNotNone(new["last_completed"])
            self.assertEqual(app.reset_queue_counter()["completed"],0)
            self.assertEqual(app.queue_summary()["total"],4)

if __name__=="__main__":unittest.main()
