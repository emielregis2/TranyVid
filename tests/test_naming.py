"""Filename collision protection, including parallel publishing."""
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from engine import safe_title,publish_unique

class NamingTests(unittest.TestCase):
    def test_existing_files_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/"film.mp4").write_bytes(b"old 0")
            (folder/"film_1.mp4").write_bytes(b"old 1")
            source=folder/"work.tmp";source.write_bytes(b"new")
            result=publish_unique(source,folder,"film")
            self.assertEqual(result.name,"film_2.mp4")
            self.assertEqual(result.read_bytes(),b"new")
            self.assertEqual((folder/"film.mp4").read_bytes(),b"old 0")
            self.assertEqual((folder/"film_1.mp4").read_bytes(),b"old 1")
            self.assertFalse(source.exists())

    def test_parallel_all_unique(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/"film.mp4").write_bytes(b"original")
            sources=[]
            for n in range(8):
                p=folder/f"work{n}.tmp";p.write_bytes(f"new-{n}".encode());sources.append(p)
            with ThreadPoolExecutor(max_workers=8) as pool:
                results=list(pool.map(lambda p:publish_unique(p,folder,"film"),sources))
            self.assertEqual({p.name for p in results},{f"film_{n}.mp4" for n in range(1,9)})
            self.assertEqual({p.read_bytes() for p in results},{f"new-{n}".encode() for n in range(8)})
            self.assertEqual((folder/"film.mp4").read_bytes(),b"original")

    def test_clean_windows_names(self):
        self.assertEqual(safe_title("film.mp4"),"film")
        self.assertEqual(safe_title("CON"),"_CON")
        self.assertEqual(safe_title("NUL.txt"),"_NUL.txt")

    def test_existing_directory_collision(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);(folder/"film.mp4").mkdir()
            source=folder/"work.tmp";source.write_bytes(b"new")
            self.assertEqual(publish_unique(source,folder,"film").name,"film_1.mp4")
            self.assertTrue((folder/"film.mp4").is_dir())

if __name__=="__main__":
    unittest.main()
