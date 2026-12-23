"""Watchdog regression: stationary progress must not keep a transfer alive."""
import sys
import time
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from supervisor import aria_progress,supervise
from transfer_policy import RetryableTransfer,retry_plan,retryable_error

class SupervisorTests(unittest.TestCase):
    def test_parse_aria(self):
        got=aria_progress("[#4af041 14MiB/351MiB(4%) CN:8 DL:4.2MiB ETA:1m19s]")
        self.assertEqual(got[0],14*1024**2)
        self.assertEqual(got[1],351*1024**2)
        self.assertEqual(got[3],4)
        self.assertGreater(got[2],4*1024**2)

    def test_frozen_bytes_requeued(self):
        # The process keeps printing a progress line, but the byte count is unchanged.
        script="import sys,time; sys.stdin.readline(); print('TRANYVID_EVENT:{\"event\":\"stage\",\"status\":\"pobieranie\",\"percent\":0,\"detail\":\"test\"}',flush=True)\nfor i in range(100):\n print('[#abc123 14MiB/351MiB(4%) CN:8 DL:0B]',flush=True);time.sleep(.12)"
        start=time.monotonic()
        with self.assertRaises(RetryableTransfer):
            supervise({},lambda *a:None,lambda:False,stall_seconds=1.1,analysis_seconds=5,
                      command=[sys.executable,"-u","-c",script])
        self.assertLess(time.monotonic()-start,12)

    def test_slow_but_progressing_not_killed(self):
        script="import sys,time;sys.stdin.readline(); print('TRANYVID_EVENT:{\"event\":\"stage\",\"status\":\"pobieranie\",\"percent\":0,\"detail\":\"test\"}',flush=True)\nfor i in range(1,9):\n print(f'[#abc123 {i}MiB/9MiB({i*11}%) CN:1 DL:1MiB]',flush=True);time.sleep(.24)\nprint('TRANYVID_EVENT:{\"event\":\"result\",\"path\":\"test.mp4\"}',flush=True)"
        seen=[]
        result=supervise({},lambda *a:seen.append(a),lambda:False,stall_seconds=.8,analysis_seconds=5,
                         command=[sys.executable,"-u","-c",script])
        self.assertEqual(result,"test.mp4")
        self.assertGreaterEqual(sum(1 for a in seen if a[3] and a[3]>0),5)

    def test_bounded_retry_policy(self):
        self.assertEqual(retry_plan(1,8),(60,30,4))
        self.assertEqual(retry_plan(2,4),(180,90,2))
        self.assertEqual(retry_plan(3,2),(300,180,1))
        self.assertIsNone(retry_plan(4,1))
        self.assertTrue(retryable_error(RuntimeError("HTTP Error 429: Too Many Requests")))
        self.assertFalse(retryable_error(RuntimeError("HTTP Error 403: Forbidden")))

if __name__=="__main__":
    unittest.main()
