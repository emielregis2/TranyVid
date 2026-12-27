"""Regression tests for the active directory, native picker and stale state protection."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))

def main():
    with tempfile.TemporaryDirectory(prefix="tranyvid-folder-") as temp:
        os.environ["LOCALAPPDATA"]=temp
        import server as app
        app.init()
        a=str(Path(temp)/"category-a");b=str(Path(temp)/"category-b")
        item={"title":"Neutral","urls":["https://example.com/fixture.mp4"]}
        created=app.save_settings({"folder":a})
        assert created["folder_created"] and app.settings()["folder"]==a and Path(a).is_dir()
        nested=str(Path(temp)/"new"/"category"/"subfolder")
        assert app.save_settings({"folder":nested})["folder_created"] and Path(nested).is_dir()
        assert not app.save_settings({"folder":a})["folder_created"]
        with patch.object(app.subprocess,"check_output",return_value=json.dumps(b.replace("\\","/"))):
            app.pick_folder()
            deadline=time.monotonic()+3
            while app.settings_view()["picker"]["state"]=="open" and time.monotonic()<deadline:time.sleep(.02)
        view=app.settings_view()
        assert view["picker"]["state"]=="saved" and view["folder"]==b
        assert view["recent"][:3]==[b,a,nested]
        app.save_settings({"segments":4,"parallel":1})
        assert app.settings()["folder"]==b
        try:app.enqueue([item],expected_folder=a)
        except ValueError:pass
        else:raise AssertionError("Stale active folder was accepted")
        assert app.enqueue([item],expected_folder=b)["folder"]==b
        app.save_settings({"folder":a})
        assert app.list_jobs()[0]["folder"]==a
        assert app.settings()["last_folder_change"]["moved"]==1
        app.init()
        assert app.settings()["folder"]==a
        assert app.settings()["segments"]==4 and app.settings()["parallel"]==1
        print("PASS: native-picker value normalized/persisted, speed-only save preserves folder, stale folder rejected, queue redirection, restart persistence",flush=True)

if __name__=="__main__":
    main()