"""CLI distribution and release tests. No account or publication requests."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "plugins/zuku-game-maker/skills/zuku-cli"
script = SKILL / "scripts/cli.py"
spec = importlib.util.spec_from_file_location("zuku_cli_skill", script)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class GuardTests(unittest.TestCase):
    def test_bare_help(self):
        self.assertEqual(cli.route([]), ["help"])

    def test_native_routes(self):
        covered = {x for x in cli.COMMANDS if x not in {"login", "upload", "deploy"}}
        for command in covered:
            with self.subTest(command=command):
                self.assertEqual(cli.route([command]), [command])
        for login in ("zuku", "chatgpt"):
            self.assertEqual(cli.route(["login",login]), ["login",login])

    def test_no_implicit_release(self):
        for args in (["deploy","a.zwf"], ["upload","a.zwf"], ["--yolo"], ["agent","--yolo"],
                     ["login","codex"], ["login","zuku","--generate"], ["unrecognized"],
                     ["publish-confirmed"], ["publish-confirmed","--content","wrong"],
                     ["draft-confirmed","--content","cnt_abc"], ["agent","--experimental=1"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                cli.route(args)

    def test_draft_and_release_are_distinct(self):
        self.assertEqual(cli.route(["draft-confirmed","game.zwf"]),["upload","game.zwf","--verify"])
        self.assertEqual(cli.route(["publish-confirmed","--content","cnt_abc"]),
                         ["deploy","--content","cnt_abc","--yolo"])

    def test_checksum_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with self.assertRaises(ValueError):
                cli.install(b"incorrect",home/"cache")
            self.assertFalse((home/"cache").exists())
            (home/"cli").write_text("altered")
            with self.assertRaises(ValueError):
                cli.verify(home)
            if os.name != "nt":
                (home/"linked").symlink_to(home/"cli")
                with self.assertRaisesRegex(ValueError,"Linked"):
                    cli.verify(home)


@unittest.skipUnless(os.environ.get("ZUKU_TEST_TARBALL"), "set ZUKU_TEST_TARBALL to the official 0.4.2 tgz")
class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.tmp.name)
        cls.cache = cls.home / ".zuku-cli-skill" / cli.VERSION
        cls.cache.parent.mkdir()
        cli.install(Path(os.environ["ZUKU_TEST_TARBALL"]).read_bytes(),cls.cache)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def command(self,*args,ok=True):
        env = dict(HOME=str(self.home), USERPROFILE=str(self.home), PATH=os.environ["PATH"])
        p = subprocess.run([sys.executable,"-IBS",str(script),*args],env=env,cwd=self.home,
                           stdin=subprocess.DEVNULL,capture_output=True,timeout=65)
        self.assertEqual(p.returncode==0,ok,p.stderr[:180])
        data = json.loads(p.stdout if ok else p.stderr)
        self.assertEqual(data["success"],ok)
        return data.get("data",data.get("error"))

    def test_01_versions_and_account(self):
        self.assertEqual(self.command("setup")["cli_version"],cli.VERSION)
        commands = self.command("help","--json")
        self.assertEqual({item["alias"] for item in commands},cli.COMMANDS)
        self.assertFalse(self.command("account","--json")["connected"])
        self.assertFalse(self.command("aist","status","--json")["signedIn"])

    def test_02_create_validate_package(self):
        self.command("create","lantern","--json")
        self.command("create","lantern","--json",ok=False)
        self.assertTrue(self.command("validate","lantern","--json")["valid"])
        for kind in ("zip","zwf"):
            result = self.command("package","lantern","--format",kind,"--json")
            path = Path(result["path"])
            self.assertEqual(self.command("validate",str(path),"--json")["sha256"],result["sha256"])
            self.command("package","lantern","--format",kind,"--json",ok=False)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),result["sha256"])

    def test_03_aist_jump_roundtrip(self):
        demo = self.command("aist","demo","--out","starlight","--json")
        self.assertEqual(demo["provider"],"offline-example")
        self.assertEqual(demo["status"],"completed")
        native = Path(demo["zwf"])
        self.assertEqual(native.read_bytes()[:4],b"ZGIS")
        self.assertEqual(self.command("validate",str(native),"--json",ok=False)["code"],"PACKAGE_INVALID")
        args=("jump-zwf",demo["jumpZip"],"starlight.zwf","별빛 수집가")
        export=self.command(*args)
        self.assertEqual(self.command(*args,ok=False)["code"],"OUTPUT_EXISTS")
        actual=self.command("validate","starlight.zwf","--json")
        self.assertEqual(export["sha256"],actual["sha256"])
        package=(self.home/"starlight.zwf").read_bytes()
        self.assertEqual(package[:4],b"ZWF2")
        self.assertEqual(package[16+int.from_bytes(package[8:12],"little"):],Path(demo["jumpZip"]).read_bytes())

    def test_04_modified_cli_never_runs(self):
        (self.cache/"index.mjs").write_text("process.exit(0);")
        self.assertIn("changed",self.command("version","--json",ok=False))


if __name__=="__main__":
    unittest.main()
