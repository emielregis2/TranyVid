"""Path-scoped native host registration tests without modifying the registry."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("native_register_test",ROOT/"native_host"/"register.py")
reg=importlib.util.module_from_spec(spec);spec.loader.exec_module(reg)

class NativeRegistrationTests(unittest.TestCase):
    def test_exact_extension_path_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile=root/"Default";profile.mkdir()
            extension=root/"project"/"chrome_extension";extension.mkdir(parents=True)
            data={"extensions":{"settings":{
                "b"*32:{"path":str(extension)},
                "c"*32:{"path":str(root/"unrelated")},
                "invalid":{"path":str(extension)}
            }}}
            (profile/"Preferences").write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(reg.discover(root,extension),["b"*32])
            self.assertEqual(reg.discover(root,root/"other"),[])
            manifest=reg.manifest(["b"*32],root/"host.exe")
            self.assertEqual(manifest["allowed_origins"],["chrome-extension://"+"b"*32+"/"])
            self.assertEqual(manifest["type"],"stdio")
    def test_reject_invalid_or_empty_origins(self):
        for ids in ([],["*"],["https://example.test"],["z"*32]):
            with self.assertRaises(ValueError):reg.manifest(ids,"host.exe")

if __name__=="__main__":unittest.main()
