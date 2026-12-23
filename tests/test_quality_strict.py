import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from quality import choose_format

def fmt(height,ext,acodec="aac",drm=False):
    return {"format_id":f"{ext}-{height}","height":height,"ext":ext,"protocol":"https",
            "vcodec":"h264","acodec":acodec,"has_drm":drm,"tbr":3000}

class StrictQualityTests(unittest.TestCase):
    def test_highest_under_cap(self):
        rows=[fmt(2160,"mp4"),fmt(1440,"ts"),fmt(1080,"mp4")]
        self.assertEqual(choose_format(rows)[0]["height"],1440)
    def test_mp4_at_same_resolution(self):
        rows=[fmt(1440,"ts"),fmt(1440,"mp4"),fmt(1080,"mp4")]
        self.assertEqual(choose_format(rows)[0]["ext"],"mp4")
    def test_drm_excluded(self):
        self.assertEqual(choose_format([fmt(1440,"mp4",drm=True),fmt(720,"mp4")])[0]["height"],720)
    def test_silent_highest_not_discarded(self):
        self.assertEqual(choose_format([fmt(1440,"mp4",acodec="none"),fmt(1080,"mp4")])[0]["height"],1440)

if __name__=="__main__":unittest.main()
