"""Exercise background waiting, identity checks and single idle transition."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import background_launcher as launch

class BackgroundTests(unittest.TestCase):
    def test_outstanding(self):
        self.assertEqual(launch.outstanding({"waiting":9,"active":3,"deferred":2,"errors":1}),14)
        self.assertEqual(launch.outstanding({"completed":10,"errors":3}),0)

    @patch.object(launch.time,"sleep")
    @patch.object(launch,"port_open",side_effect=[True,True,True,False,False,False])
    @patch.object(launch,"summary",side_effect=[{"active":1},{"active":0},{"active":0},{"waiting":0}])
    @patch.object(launch,"console_pid",return_value=42)
    @patch.object(launch.os,"kill")
    def test_wait_then_switch(self,kill,pid,summary,port,sleep):
        self.assertTrue(launch.wait_for_console(SimpleNamespace(PORT=18745)))
        kill.assert_called_once_with(42,launch.signal.SIGTERM)
        self.assertEqual(summary.call_count,4)

    @patch.object(launch,"port_open",return_value=True)
    @patch.object(launch,"summary",return_value={"active":0})
    @patch.object(launch,"console_pid",return_value=None)
    @patch.object(launch.os,"kill")
    def test_unknown_process_not_stopped(self,kill,pid,summary,port):
        self.assertFalse(launch.wait_for_console(SimpleNamespace(PORT=18745)))
        kill.assert_not_called()

if __name__=="__main__":unittest.main()
