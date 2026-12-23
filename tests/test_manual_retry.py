"""Manual restart and forget only delete task scratch data, never published videos."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))

class ManualTests(unittest.TestCase):
    def test_retry_and_forget(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ,{"LOCALAPPDATA":temp}):
                # Import the module under an independent name, avoiding other tests' global DB.
                import importlib.util
                root=Path(__file__).resolve().parents[1]
                spec=importlib.util.spec_from_file_location("manual_server_test",root/"backend"/"server.py")
                app=importlib.util.module_from_spec(spec);spec.loader.exec_module(app)
                app.init()
                out=Path(temp)/"output"
                app.save_settings({"folder":str(out),"parallel":1,"segments":8})
                items=[{"title":"Test","urls":["https://example.test/video"]}]
                app.enqueue(items)
                job=app.list_jobs()[0]; jid=job["id"]
                work=out/".tranyvid"/jid;work.mkdir(parents=True)
                (work/"media.mp4.part").write_bytes(b"partial")
                final=out/"Test.mp4";final.write_bytes(b"published")
                with app.connect() as db:
                    db.execute("UPDATE jobs SET status='błąd',attempts=4,bytes_downloaded=123,effective_segments=1 WHERE id=?",(jid,))
                app.change_job(jid,"restart")
                j=app.list_jobs()[0]
                self.assertEqual((j["status"],j["attempts"],j["bytes_downloaded"],j["effective_segments"]),("oczekuje",0,0,8))
                self.assertFalse(work.exists())
                self.assertFalse(work.parent.exists())
                self.assertEqual(final.read_bytes(),b"published")
                with app.connect() as db:db.execute("UPDATE jobs SET status='błąd' WHERE id=?",(jid,))
                work.mkdir(parents=True);(work/"media.mp4.part").write_bytes(b"partial again")
                app.change_job(jid,"forget")
                self.assertEqual(app.list_jobs(),[])
                self.assertEqual(app.queue_summary()["errors"],0)
                self.assertFalse(work.exists())
                self.assertTrue(final.exists())
                self.assertEqual(app.enqueue(items)["added"],1)

if __name__=="__main__":unittest.main()