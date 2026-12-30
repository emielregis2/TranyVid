"""Disk guard regressions with fake volumes; no real media or disk filling."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from disk_space import SpaceGuard,DiskSpaceWait,GIB,ANALYSIS_BUDGET,peak_budget,disk_error
from supervisor import supervise

class DiskGuardTests(unittest.TestCase):
    def test_budget_and_unknown(self):
        self.assertGreater(peak_budget({"filesize":GIB},None,0),2*GIB)
        self.assertGreater(peak_budget({"filesize":GIB},{"filesize":GIB//4},0),3*GIB)
        self.assertGreater(peak_budget({},None,0),GIB)
        self.assertGreater(peak_budget({"tbr":5000},None,3600),GIB)
        self.assertTrue(disk_error(OSError(28,"No space left on device")))
    def test_reservations_are_per_volume_and_release(self):
        free={1:10*GIB,2:20*GIB}
        def reader(folder):
            dev=2 if folder=="other" else 1
            return dev,free[dev],40*GIB
        gate=SpaceGuard(reader)
        gate.reserve("a","first",3*GIB,5)
        with self.assertRaises(DiskSpaceWait):gate.reserve("b","same",3*GIB,5)
        gate.reserve("c","other",3*GIB,5)
        gate.release("a")
        gate.reserve("b","same",3*GIB,5)
        free[1]=4*GIB;gate.snapshots.clear()
        with self.assertRaises(DiskSpaceWait):gate.monitor("b","same",5)
        gate.monitor("c","other",5)
    def test_unavailable_volume_fails_closed(self):
        def reader(folder):raise OSError("unavailable")
        gate=SpaceGuard(reader)
        with self.assertRaises(DiskSpaceWait):gate.reserve("a","missing",ANALYSIS_BUDGET,5)
        self.assertIsNone(gate.view("missing",5)["free_bytes"])
    def test_worker_waits_for_permission(self):
        script='import sys,json; sys.stdin.readline(); print("TRANYVID_EVENT:"+json.dumps({"event":"space_request","required":123}),flush=True); assert json.loads(sys.stdin.readline())["ok"]; print("TRANYVID_EVENT:"+json.dumps({"event":"result","path":"neutral.mp4"}),flush=True)'
        seen=[]
        self.assertEqual(supervise({},lambda *a:None,lambda:False,
            command=[sys.executable,"-u","-c",script],space_check=seen.append),"neutral.mp4")
        self.assertEqual(seen,[123])
        def reject(n):raise DiskSpaceWait(n)
        with self.assertRaises(DiskSpaceWait) as err:
            supervise({},lambda *a:None,lambda:False,command=[sys.executable,"-u","-c",script],space_check=reject)
        self.assertEqual(err.exception.required,123)
    def test_runtime_monitor_stops_child(self):
        script='import sys,time; sys.stdin.readline(); time.sleep(20)'
        def stop():raise DiskSpaceWait(GIB)
        start=time.monotonic()
        with self.assertRaises(DiskSpaceWait):
            supervise({},lambda *a:None,lambda:False,command=[sys.executable,"-u","-c",script],
                      space_check=lambda n:None,space_monitor=stop)
        self.assertLess(time.monotonic()-start,12)

class QueueDiskTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env=patch.dict(os.environ,{"LOCALAPPDATA":self.temp.name})
        self.env.start();self.addCleanup(self.env.stop)
        spec=importlib.util.spec_from_file_location("disk_server_test",ROOT/"backend"/"server.py")
        self.app=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.app)
        self.app.init()
        self.a=Path(self.temp.name)/"a";self.b=Path(self.temp.name)/"b"
        self.app.save_settings({"folder":str(self.a)})
        self.b.mkdir()
        self.free={1:4*GIB,2:50*GIB}
        def reader(folder):
            vol=2 if str(folder)==str(self.b) else 1
            return vol,self.free[vol],80*GIB
        self.app.SPACE=SpaceGuard(reader)
    def test_block_resume_other_disk_and_no_attempt_consumed(self):
        a=self.app
        a.enqueue([{"title":"one","urls":["https://example.test/1"]},{"title":"two","urls":["https://example.test/2"]}])
        with a.connect() as db:db.execute("UPDATE jobs SET folder=? WHERE title='two'",(str(self.b),))
        claimed=a.claim_jobs()
        self.assertEqual([x["title"] for x in claimed],["two"])
        self.assertEqual(a.queue_summary()["disk_blocked"],1)
        self.assertEqual(a.queue_summary()["errors"],0)
        with a.connect() as db:
            row=dict(db.execute("SELECT * FROM jobs WHERE title='one'").fetchone())
            self.assertEqual((row["status"],row["attempts"],row["disk_wait"]),("oczekuje",0,1))
        self.free[1]=30*GIB;a.SPACE.snapshots.clear()
        new=a.claim_jobs()
        self.assertEqual([x["title"] for x in new],["one"])
        self.assertEqual(a.queue_summary()["disk_blocked"],0)
        # Disk refusal after metadata must not consume attempts or create host cooldown.
        with patch.object(a,"supervise",side_effect=DiskSpaceWait(40*GIB)):
            a.execute(new[0])
        with a.connect() as db:
            row=dict(db.execute("SELECT * FROM jobs WHERE title='one'").fetchone())
            self.assertEqual((row["status"],row["attempts"],row["disk_wait"],row["disk_required"]),("oczekuje",0,1,40*GIB))
            self.assertEqual(db.execute("SELECT count(*) FROM host_limits").fetchone()[0],0)
        self.assertEqual(a.claim_jobs(now=time.time()+30),[])
        self.free[1]=60*GIB;a.SPACE.snapshots.clear()
        resumed=a.claim_jobs(now=time.time()+30)
        self.assertEqual([x["title"] for x in resumed],["one"])
    def test_single_engine_across_processes(self):
        a=self.app
        script="import sys;sys.path.insert(0,sys.argv[1]);import server\nwith server.engine_instance():print('ACQUIRED')"
        cmd=[sys.executable,"-c",script,str(ROOT/"backend")]
        with a.engine_instance():
            denied=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(denied.returncode,0)
        allowed=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
        self.assertEqual(allowed.returncode,0,allowed.stderr)
        self.assertIn("ACQUIRED",allowed.stdout)
    def test_partial_disk_wait_preserved(self):
        a=self.app
        self.free[1]=30*GIB;a.SPACE.snapshots.clear()
        a.enqueue([{"title":"test","urls":["https://example.test/clip"]}])
        job=a.claim_jobs()[0]
        work=self.a/".tranyvid"/job["id"];work.mkdir(parents=True)
        fragment=work/"media.part";fragment.write_bytes(b"partial")
        with patch.object(a,"supervise",side_effect=DiskSpaceWait(8*GIB)):
            a.execute(job)
        self.assertEqual(fragment.read_bytes(),b"partial")
        self.assertEqual(a.queue_summary()["deferred"],1)
        self.assertEqual(a.queue_summary()["disk_blocked"],1)
        self.assertEqual(a.queue_summary()["errors"],0)
        a.init()
        self.assertEqual(a.queue_summary()["disk_blocked"],1)
        self.assertEqual(a.save_settings({"disk_reserve_gib":10})["disk"]["reserve_bytes"],10*GIB)
        with self.assertRaises(ValueError):a.save_settings({"disk_reserve_gib":0})

if __name__=="__main__":unittest.main()
