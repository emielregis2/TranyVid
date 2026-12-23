import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "backend"))
from quality import choose_format
from engine import safe_title, valid_url

def fmt(height, ext="mp4", protocol="https", bitrate=1000, drm=False):
    return dict(height=height,ext=ext,protocol=protocol,tbr=bitrate,
                vcodec="h264",acodec="aac",has_drm=drm,format_id=str(height)+"-"+ext)

class QualityTests(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(choose_format([fmt(2160),fmt(1440),fmt(1080)])[0]["height"],1440)
    def test_ts_over_lower_mp4(self):
        self.assertEqual(choose_format([fmt(1440,"ts"),fmt(1080)])[0]["ext"],"ts")
    def test_mp4_over_ts_same_height(self):
        self.assertEqual(choose_format([fmt(1440,"ts",bitrate=5000),fmt(1440)])[0]["ext"],"mp4")
    def test_bitrate(self):
        self.assertEqual(choose_format([fmt(1440,bitrate=2000),fmt(1440,bitrate=4000)])[0]["tbr"],4000)
    def test_drm_and_unknown(self):
        self.assertIsNone(choose_format([fmt(1440,drm=True),fmt(None),fmt(2160)]))
    def test_split_audio(self):
        f=fmt(1440);f["acodec"]="none"
        a=dict(vcodec="none",acodec="aac",ext="m4a",abr=128,format_id="audio")
        self.assertEqual(choose_format([f,a])[1]["format_id"],"audio")
    def test_paths(self):
        self.assertEqual(safe_title('x:y/z?'),'x_y_z_')
        self.assertFalse(valid_url("file:///C:/test.mp4"))
        self.assertFalse(valid_url("https://user:pass@example.com/"))
        self.assertTrue(valid_url("https://example.com/movie.mp4"))

if __name__=="__main__":
    unittest.main()
