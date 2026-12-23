import os
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from workdirs import make_workdir,clear_job_workspace,reconcile_workdirs,windows_attributes

class WorkdirTests(unittest.TestCase):
    def test_hidden_and_immediate_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            work=make_workdir(folder,"a"*32)
            (work/"media.mp4.part").write_bytes(b"partial")
            final=folder/"finished.mp4";final.write_bytes(b"final")
            if os.name=="nt":
                self.assertEqual(windows_attributes(work)&6,6)
                self.assertEqual(windows_attributes(work.parent)&6,6)
            self.assertTrue(clear_job_workspace(folder,"a"*32))
            self.assertFalse(work.exists())
            self.assertFalse(work.parent.exists())
            self.assertEqual(final.read_bytes(),b"final")

    def test_reconcile_only_terminal(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            dirs={c:make_workdir(folder,c*32) for c in "abcdef"}
            for p in dirs.values():(p/"media.mp4.part").write_bytes(b"partial")
            statuses={"a"*32:"gotowe","b"*32:"błąd","c"*32:"odroczono",
                      "d"*32:"anulowano","e"*32:"oczekuje"}
            reconcile_workdirs(folder,statuses,{"d"*32})
            self.assertFalse(dirs["a"].exists())
            self.assertFalse(dirs["b"].exists())
            for c in "cdef":self.assertTrue(dirs[c].is_dir())
            reconcile_workdirs(folder,statuses)
            self.assertFalse(dirs["d"].exists())
            self.assertTrue(dirs["c"].exists())
            self.assertTrue(dirs["f"].exists())

    def test_legacy_lock_removed_when_no_job(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            work=make_workdir(folder,"1"*32)
            (work.parent/"publication.lock").write_bytes(b"0")
            self.assertTrue(clear_job_workspace(folder,"1"*32))
            self.assertFalse(work.parent.exists())

    def test_invalid_identifier_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):make_workdir(Path(temp),"../other")
            self.assertFalse((Path(temp)/".tranyvid").exists())

if __name__=="__main__":unittest.main()
