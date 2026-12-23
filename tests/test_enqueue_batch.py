"""Batch accounting, historical deduplication and explicit new attempts."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))

class EnqueueBatchTests(unittest.TestCase):
    def test_batch_and_redownload(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{"LOCALAPPDATA":temp}):
            spec=importlib.util.spec_from_file_location("batch_server_test",ROOT/"backend"/"server.py")
            app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
            app.init()
            out=Path(temp)/"output";app.save_settings({"folder":str(out)})
            items=[{"title":"Clip "+str(i),"urls":["https://example.test/clip/"+str(i)]} for i in range(13)]
            self.assertEqual(app.enqueue(items[:7])["added"],7)
            with app.connect() as db:
                for i in range(7):
                    file=out/f"Clip {i}.mp4";file.write_bytes(b"published")
                    db.execute("UPDATE jobs SET status='gotowe',finished_at=10,result=? WHERE title=?",(str(file),"Clip "+str(i)))
                original_ids={r[0] for r in db.execute("SELECT id FROM jobs")}
            app.reset_queue_counter()
            batch=app.enqueue(items)
            self.assertEqual((batch["selected"],batch["added"],batch["skipped"],batch["skipped_completed"]),(13,6,7,7))
            summary=app.queue_summary()
            self.assertEqual((summary["total"],summary["waiting"],summary["completed"]),(6,6,0))
            self.assertEqual(summary["last_enqueue"]["skipped_completed"],7)
            # Explicitly repeat completed items, with no duplicate unfinished jobs.
            repeat=app.enqueue(items,redownload=True)
            self.assertEqual((repeat["added"],repeat["redownloaded"],repeat["skipped_queued"]),(7,7,6))
            self.assertEqual(app.queue_summary()["waiting"],13)
            self.assertEqual(app.enqueue(items,redownload=True)["skipped_queued"],13)
            with app.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],20)
                archived={r[0] for r in db.execute("SELECT id FROM jobs WHERE counter_hidden=1")}
                self.assertEqual(archived,original_ids)
                db.execute("UPDATE jobs SET status='błąd' WHERE status='oczekuje' AND title='Clip 0'")
                db.execute("UPDATE jobs SET status='anulowano' WHERE status='oczekuje' AND title='Clip 1'")
            invalid=app.enqueue([items[0],items[1],{},"bad"],redownload=True)
            self.assertEqual((invalid["selected"],invalid["added"],invalid["skipped_failed"],invalid["skipped_invalid"]),(4,0,2,2))
            app.init()
            self.assertEqual(app.queue_summary()["last_enqueue"]["skipped"],4)
            self.assertEqual(app.queue_summary()["errors"],1)
            self.assertEqual(app.queue_summary()["canceled"],1)
            with app.connect() as db:
                row=dict(db.execute("SELECT * FROM jobs WHERE status='oczekuje' AND title='Clip 2'").fetchone())
            with patch.object(app,"supervise",return_value=str(out/"clip.mp4")),patch.object(app,"clear_job_workspace"):
                app.execute(row)
            self.assertEqual(app.queue_summary()["completed"],1)
            # Repeated successes count independently of historical records.
            again=app.enqueue([items[2]],redownload=True)
            self.assertEqual((again["added"],again["redownloaded"]),(1,1))
            self.assertEqual(app.queue_summary()["completed"],1)
            app.reset_queue_counter()
            self.assertIsNone(app.queue_summary()["last_enqueue"])
            self.assertEqual(app.queue_summary()["completed"],0)

if __name__=="__main__":unittest.main()
