"""Metadata omissions must not be mistaken for inaccessible/DRM video."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from quality import choose_format,selector
from engine import resolve,format_failure,extraction_failure
from transfer_policy import RetryableTransfer,retryable_error

def fmt(height,codec=None,drm=False,ext="mp4"):
    return {"height":height,"ext":ext,"vcodec":codec,"acodec":None,"format_id":str(height)+str(codec),
            "has_drm":drm,"protocol":"https"}

class DiagnosticTests(unittest.TestCase):
    def test_metadata_missing_codec_but_height_is_known(self):
        rows=[fmt(240),fmt(720),fmt(1440),fmt(2160)]
        result=choose_format(rows)
        self.assertEqual(result[0]["height"],1440)
        self.assertEqual(list(selector(result))[0]["vcodec"],"unknown")

    def test_mixed_known_unknown_codecs(self):
        self.assertEqual(choose_format([fmt(1080,"av1"),fmt(1440)])[0]["height"],1440)

    def test_drm_and_explicit_audio_only_remain_excluded(self):
        self.assertIsNone(choose_format([fmt(1440,drm=True),fmt(1440,"none"),fmt(None)]))

    def test_diagnostic_reasons(self):
        self.assertIn("DRM",format_failure([fmt(720,drm=True)]))
        self.assertIn("1440p",format_failure([fmt(2160)]))
        self.assertIn("rozdzielczości",format_failure([fmt(None)]))
        self.assertIn("403",extraction_failure(RuntimeError("HTTP Error 403")))
        self.assertIn("404",extraction_failure(RuntimeError("HTTP Error 404")))
        self.assertFalse(retryable_error(RuntimeError("HTTP Error 403")))
        self.assertTrue(retryable_error(RuntimeError("HTTP Error 500")))

    @patch("yt_dlp.YoutubeDL")
    def test_extractor_all_missing_codecs_accepted(self,ydl):
        ydl.return_value.__enter__.return_value.extract_info.return_value={"formats":[fmt(720),fmt(1440)]}
        info=resolve(["https://example.test/video"])
        self.assertEqual(info[2][0]["height"],1440)

    @patch("yt_dlp.YoutubeDL")
    def test_access_denial_not_disguised_as_quality(self,ydl):
        ydl.return_value.__enter__.return_value.extract_info.side_effect=RuntimeError("HTTP Error 403")
        with self.assertRaisesRegex(ValueError,"403"):resolve(["https://example.test/video"])

    @patch("yt_dlp.YoutubeDL")
    def test_transient_distinguished(self,ydl):
        ydl.return_value.__enter__.return_value.extract_info.side_effect=RuntimeError("HTTP Error 503")
        with self.assertRaisesRegex(RetryableTransfer,"503"):resolve(["https://example.test/video"])

if __name__=="__main__":unittest.main()
