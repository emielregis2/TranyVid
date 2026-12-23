"""Persistent neutral completion events and on-disk duplicate checks."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))

class CompletionTests(unittest.TestCase):
    def test_completion_and_missing_file(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{"LOCALAPPDATA":temp}):
            spec=importlib.util.spec_from_file_location("completion_server_test",ROOT/"backend"/"server.py")
            app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
            app.init()
            out=Path(temp)/"output";app.save_settings({"folder":str(out)})
            items=[{"title":"Clip "+str(i),"urls":["https://example.test/clip/"+str(i)]} for i in range(25)]
            first=app.enqueue(items[:17])
            with app.connect() as db:
                for i in range(17):
                    file=out/f"Clip {i}.mp4";file.write_bytes(b"published")
                    db.execute("UPDATE jobs SET status='gotowe',finished_at=1,result=? WHERE title=?",
                        (str(file),"Clip "+str(i)))
            app.acknowledge_completion(app.completion_events()[0]["id"])
            batch=app.enqueue(items)
            self.assertEqual((batch["added"],batch["skipped_completed"]),(8,17))
            self.assertEqual(app.completion_events(),[])
            pending=app.queue_summary()["last_enqueue"]["completion"]
            self.assertEqual((pending["completed"],pending["pending"]),(17,8))
            with app.connect() as db:
                for i in range(17,24):
                    file=out/f"Clip {i}.mp4";file.write_bytes(b"published")
                    db.execute("UPDATE jobs SET status='gotowe',result=? WHERE title=?",(str(file),"Clip "+str(i)))
                db.execute("UPDATE jobs SET status='odroczono' WHERE title='Clip 24'")
            self.assertEqual(app.completion_events(),[])
            with app.connect() as db:
                file=out/"Clip 24.mp4";file.write_bytes(b"published")
                db.execute("UPDATE jobs SET status='gotowe',result=? WHERE title='Clip 24'",(str(file),))
            event=app.completion_events()[0]
            self.assertEqual((event["id"],event["completed"],event["selected"],event["issues"]),
                (batch["batch_id"],25,25,0))
            self.assertEqual(app.completion_events(),[event])
            app.init()
            self.assertEqual(app.completion_events(),[event])
            app.acknowledge_completion(event["id"])
            self.assertEqual(app.completion_events(),[])
            # Move one previously completed file and truncate another.
            elsewhere=Path(temp)/"elsewhere";elsewhere.mkdir()
            (out/"Clip 0.mp4").rename(elsewhere/"Clip 0.mp4")
            (out/"Clip 1.mp4").write_bytes(b"")
            missing=app.enqueue(items[:3])
            self.assertEqual((missing["added"],missing["restored"],missing["skipped_completed"]),(2,2,1))
            self.assertTrue((elsewhere/"Clip 0.mp4").exists())
            shared=app.enqueue(items[:3])
            self.assertEqual((shared["added"],shared["skipped_queued"],shared["skipped_completed"]),(0,2,1))
            self.assertEqual(app.completion_events(),[])
            with app.connect() as db:
                db.execute("UPDATE jobs SET status='błąd' WHERE status='oczekuje' AND title='Clip 0'")
                db.execute("UPDATE jobs SET status='anulowano' WHERE status='oczekuje' AND title='Clip 1'")
            events=app.completion_events()
            self.assertEqual({e["id"] for e in events},{missing["batch_id"],shared["batch_id"]})
            self.assertTrue(all(e["completed"]==1 and e["issues"]==2 and e["done"] for e in events))
            for e in events:app.acknowledge_completion(e["id"])
            self.assertEqual(app.completion_events(),[])
            # All skipped as really present is also an immediate successful batch.
            present=app.enqueue([items[2]])
            self.assertEqual(present["added"],0)
            event=app.completion_events()[0]
            self.assertEqual((event["completed"],event["selected"],event["issues"]),(1,1,0))

if __name__=="__main__":unittest.main()
