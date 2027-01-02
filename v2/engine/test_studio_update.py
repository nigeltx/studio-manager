import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import studio_update as u


class Updates(unittest.TestCase):
    def manifest(self, data=None):
        b = bytearray(1200) if data is None else bytearray(data)
        b[:2] = b"MZ"
        b[60:64] = (128).to_bytes(4, "little")
        b[128:132] = b"PE\0\0"
        m = {"schema":1, "app":u.APP, "channel":u.REF,"platform":"windows-x64",
             "version":"0.6.10","commit":"a"*40,"filename":u.installer_name("0.6.10"),
             "size":len(b),"sha256":hashlib.sha256(b).hexdigest(),"notes":"Synthetic update"}
        return m,bytes(b)

    def test_manifest_strict(self):
        m,_=self.manifest()
        self.assertEqual(u.parse_manifest(json.dumps(m).encode()),m)
        for key,value in [("app","StudioManager"),("channel","refs/heads/main"),
                          ("version","0.6.10/evil"),("size",True),("filename","../../a.exe"),
                          ("sha256","abc"),("platform","macOS")]:
            with self.subTest(key=key),self.assertRaises(u.UpdateError):
                u.parse_manifest(json.dumps(dict(m,**{key:value})).encode())

    def test_only_v2_prereleases_numerical_and_no_downgrade(self):
        def item(tag,**kw):
            return dict({"tag_name":tag,"draft":False,"prerelease":True},**kw)
        content=[item("v2-preview-0.6.9"),item("v2-preview-0.6.10"),item("v2-preview-0.7.0",draft=True),
                 item("v2-preview-0.8.0",prerelease=False),item("v2-preview-0.5.0"),item("v1.90.0",prerelease=False)]
        get=Mock(return_value=json.dumps(content).encode())
        self.assertEqual(u.releases("0.6.3",get),"0.6.10")
        self.assertIsNone(u.releases("0.6.10",get))
        with self.assertRaises(u.UpdateError):u.load_release("0.6.10","0.6.9",get)

    def test_installer_hash_size_header(self):
        m,b=self.manifest()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"installer.exe"
            path.write_bytes(b);u.verify_installer(path,m)
            path.write_bytes(b[:-1]);self.assertRaises(u.UpdateError,u.verify_installer,path,m)
            path.write_bytes(b[:-1]+b"\x01");self.assertRaises(u.UpdateError,u.verify_installer,path,m)
            x=bytearray(b);x[128:132]=b"xxxx"
            path.write_bytes(x);self.assertRaises(u.UpdateError,u.verify_installer,path,dict(m,sha256=hashlib.sha256(x).hexdigest()))

    def test_wrong_signed_tag_and_unsigned_fails(self):
        m,_=self.manifest()
        def get(url,limit=1):
            if "api.github.com" in url:
                return json.dumps({"tag_name":"v2-preview-0.6.11","draft":False,"prerelease":True}).encode()
            return json.dumps(m).encode()
        with self.assertRaises(u.UpdateError):
            u.load_release("0.6.3","0.6.11",get,verify=lambda *_:m)
        with self.assertRaises(u.UpdateError):
            u.verify_manifest(json.dumps(m).encode(),b"invalid signature")

    def test_inactive_pending_recovery_does_not_block_signed_stage(self):
        from fixture_engine import stage_update
        import take5_preview as t5
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"local/presets/snapshot.db"
            folder=t5.location(dest)
            folder.mkdir(parents=True)
            records={"take5-recovery.json":b'{"schema":1,"synthetic":"edit"}',
                     "take5-slot-recovery.json":b'{"schema":1,"synthetic":"slot"}'}
            for name, data in records.items():
                (folder/name).write_bytes(data)
            with patch.object(u,"stage",return_value={"version":"0.7.3"}) as stage:
                self.assertEqual(stage_update(dest,"0.7.2","0.7.3"),{"version":"0.7.3"})
                stage.assert_called_once_with("0.7.2","0.7.3")
            for name,data in records.items():
                self.assertEqual((folder/name).read_bytes(),data)

    def test_active_operation_still_blocks_stage(self):
        from fixture_engine import stage_update
        import preset_library as presets
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"local/presets/snapshot.db"
            with presets.operation_lock(dest),patch.object(u,"stage") as stage:
                with self.assertRaises(presets.LibraryError):
                    stage_update(dest,"0.7.2","0.7.3")
                stage.assert_not_called()

    def test_url_restrictions(self):
        for url in ["http://github.com/x","https://github.com.evil.test/x","https://foo:bar@github.com/x","file:///x"]:
            with self.assertRaises(u.UpdateError):u._safe_url(url)
        with self.assertRaises(u.UpdateError):u.asset_url("0.6.4","../evil.exe")


if __name__=="__main__":
    unittest.main()
