"""Filename collision protection, identical files and parallel publishing."""
import sys
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from engine import safe_title,publish_unique

class NamingTests(unittest.TestCase):
    def test_different_size_files_never_overwritten(self):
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

    def test_exact_duplicate_replaced_atomically(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            existing=folder/"film.mp4";existing.write_bytes(b"identical")
            source=folder/"work.tmp";source.write_bytes(b"identical")
            os.utime(existing,(1_600_000_000,1_600_000_000))
            os.utime(source,(1_700_000_000,1_700_000_000))
            new_stamp=source.stat().st_mtime_ns
            result=publish_unique(source,folder,"film")
            self.assertEqual(result,existing)
            self.assertEqual(result.stat().st_mtime_ns,new_stamp)
            self.assertEqual(result.read_bytes(),b"identical")
            self.assertFalse(source.exists())
            self.assertFalse((folder/"film_1.mp4").exists())

    def test_same_size_but_different_content_is_numbered(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            existing=folder/"film.mp4";existing.write_bytes(b"AAAA")
            source=folder/"work.tmp";source.write_bytes(b"BBBB")
            result=publish_unique(source,folder,"film")
            self.assertEqual(result.name,"film_1.mp4")
            self.assertEqual(existing.read_bytes(),b"AAAA")
            self.assertEqual(result.read_bytes(),b"BBBB")

    def test_identical_numbered_variant_reused(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/"film.mp4").write_bytes(b"original")
            (folder/"film_1.mp4").write_bytes(b"duplicate")
            source=folder/"work.tmp";source.write_bytes(b"duplicate")
            self.assertEqual(publish_unique(source,folder,"film").name,"film_1.mp4")
            self.assertFalse((folder/"film_2.mp4").exists())

    def test_parallel_processes_identical_and_different(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/"film.mp4").write_bytes(b"AAAA")
            engine_dir=str(Path(__file__).resolve().parents[1]/"backend")
            code="import sys; sys.path.insert(0,sys.argv[1]); from engine import publish_unique; print(publish_unique(sys.argv[2],sys.argv[3],'film').name)"
            children=[]
            for n,data in enumerate((b"AAAA",b"BBBB",b"AAAA",b"CCCC",b"BBBB")):
                source=folder/f"worker{n}.tmp";source.write_bytes(data)
                child=subprocess.Popen([sys.executable,"-c",code,engine_dir,str(source),str(folder)],
                                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                children.append(child)
            results=[]
            for child in children:
                out,err=child.communicate(timeout=30)
                self.assertEqual(child.returncode,0,err)
                results.append(out.strip())
            self.assertEqual(results.count("film.mp4"),2)
            self.assertEqual(len(set(results)),3)
            self.assertEqual({p.read_bytes() for p in folder.glob("film*.mp4")},{b"AAAA",b"BBBB",b"CCCC"})
            self.assertEqual(len(list(folder.glob("film*.mp4"))),3)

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