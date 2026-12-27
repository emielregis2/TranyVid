"""Persisted queue pause, safe directory changes, and cumulative deduplication."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))

class QueueControlsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.patch=patch.dict(os.environ,{"LOCALAPPDATA":self.temp.name})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        spec=importlib.util.spec_from_file_location("queue_controls_server",ROOT/"backend"/"server.py")
        self.app=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.app)
        self.app.init()
        self.a=Path(self.temp.name)/"a"
        self.b=Path(self.temp.name)/"b"
        self.app.save_settings({"folder":str(self.a)})
    def item(self,i):
        return {"title":f"Clip {i}","urls":[f"https://example.test/clip/{i}"]}
    def test_pause_migrates_zero_and_survives_restart(self):
        a=self.app
        a.enqueue([self.item(1)])
        with a.connect() as db:
            db.execute("UPDATE settings SET value='0' WHERE key='parallel'")
        a.init()
        self.assertTrue(a.queue_summary()["paused"])
        self.assertEqual(a.settings()["parallel"],3)
        self.assertEqual(a.claim_jobs(),[])
        a.save_settings({"parallel":2})
        self.assertEqual(a.claim_jobs(),[])
        a.init()
        self.assertTrue(a.queue_summary()["paused"])
        with self.assertRaises(ValueError):a.set_queue_paused({"paused":1})
        self.assertFalse(a.set_queue_paused({"paused":False})["paused"])
        claimed=a.claim_jobs()
        self.assertEqual(len(claimed),1)
        self.assertTrue(a.set_queue_paused({"paused":True})["paused"])
        self.assertEqual(a.queue_summary()["active"],1)
        a.enqueue([self.item(2)])
        self.assertEqual(a.claim_jobs(),[])
        self.assertEqual(a.queue_summary()["waiting"],1)
        self.assertEqual(a.job_status(claimed[0]["id"]),"analiza")
    def test_redirect_only_pristine_waiting(self):
        a=self.app
        a.set_queue_paused({"paused":True})
        a.enqueue([self.item(i) for i in range(7)])
        with a.connect() as db:
            rows={int(r["title"].split()[-1]):dict(r) for r in db.execute("SELECT * FROM jobs")}
            db.execute("UPDATE jobs SET status='pobieranie',attempts=1,started_at=1 WHERE id=?",(rows[1]["id"],))
            db.execute("UPDATE jobs SET status='odroczono',bytes_downloaded=1234,attempts=1 WHERE id=?",(rows[2]["id"],))
            db.execute("UPDATE jobs SET attempts=1,started_at=1 WHERE id=?",(rows[3]["id"],))
            # Legacy orphan scratch must also remain untouched.
            work=self.a/".tranyvid"/rows[4]["id"];work.mkdir(parents=True)
            data=work/"media.part";data.write_bytes(b"partial")
            # A matching unfinished job already in B must not be deleted or duplicated.
            self.b.mkdir()
            db.execute("""INSERT INTO jobs(id,title,urls,folder,segments,status,created)
                       VALUES (?,?,?,?,?,'oczekuje',1)""",
                       (uuid.uuid4().hex,"existing",rows[5]["urls"],str(self.b),8))
            db.execute("UPDATE jobs SET status='gotowe' WHERE id=?",(rows[6]["id"],))
        change=a.save_settings({"folder":str(self.b)})["last_folder_change"]
        self.assertEqual((change["moved"],change["protected"],change["conflicts"]),(1,4,1))
        with a.connect() as db:
            for i,row in rows.items():
                current=db.execute("SELECT folder FROM jobs WHERE id=?",(row["id"],)).fetchone()[0]
                self.assertEqual(current,str(self.b if i==0 else self.a))
        self.assertEqual(data.read_bytes(),b"partial")
        a.enqueue([self.item(9)],expected_folder=str(self.b))
        self.assertEqual(a.claim_jobs(),[])
        a.init()
        self.assertTrue(a.queue_summary()["paused"])
        self.assertEqual(a.settings()["folder"],str(self.b))
        self.assertEqual(a.settings()["last_folder_change"]["moved"],1)
    def test_skipped_counter_counts_only_present_files_and_resets(self):
        a=self.app
        items=[self.item(i) for i in range(3)]
        a.enqueue(items)
        with a.connect() as db:
            for i,item in enumerate(items):
                file=self.a/f"{i}.mp4"
                file.write_bytes(b"video")
                db.execute("UPDATE jobs SET status='gotowe',result=? WHERE title=?",(str(file),item["title"]))
        (self.a/"1.mp4").unlink()
        (self.a/"2.mp4").write_bytes(b"")
        self.assertEqual(a.enqueue(items)["skipped_completed"],1)
        self.assertEqual(a.queue_summary()["skipped_completed"],1)
        self.assertEqual(a.enqueue(items)["skipped_completed"],1)
        self.assertEqual(a.queue_summary()["skipped_completed"],2)
        a.enqueue(items,redownload=True)
        a.init()
        self.assertEqual(a.queue_summary()["skipped_completed"],2)
        self.assertEqual(a.reset_queue_counter()["skipped_completed"],0)
        self.assertTrue((self.a/"0.mp4").exists())
        self.assertEqual(a.queue_summary()["waiting"],3)

if __name__=="__main__":unittest.main()
