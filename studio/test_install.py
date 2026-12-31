import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from .install import NAME, REQUIRED, default_dest, install
else:
    from install import NAME, REQUIRED, default_dest, install


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.src = self.base / "代码"
        self.dest = self.base / "新目录" / NAME
        for name in (*REQUIRED, "studio/a.py", "studio/b.js", "studio/c.html",
                     "studio/test_a.py", "studio/d.txt", "scripts/legacy.py"):
            file = self.src / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"v1")
        (self.src / "studio/install.py").write_bytes(Path(__file__).with_name("install.py").read_bytes())

    def test_defaults_and_cli(self):
        home = self.base / "home"
        with patch.dict(os.environ, CODEX_HOME=""):
            self.assertEqual(default_dest(), Path.home() / ".codex" / "skills" / NAME)
        cmd = [sys.executable, "-B", str(self.src / "studio/install.py")]
        env = dict(os.environ, CODEX_HOME=str(home), PYTHONIOENCODING="utf-8")
        subprocess.run(cmd, env=env, check=True, capture_output=True)
        self.assertTrue((home / "skills" / NAME / "SKILL.md").is_file())
        subprocess.run(cmd + ["--dest", str(self.dest)], env=env, check=True, capture_output=True)
        self.assertTrue((self.dest / "SKILL.md").is_file())

    def test_selective_copy_and_update(self):
        install(self.src, self.dest)
        self.assertEqual({p.name for p in (self.dest / "studio").iterdir()},
                         {"a.py", "b.js", "c.html", "install.py"})
        self.assertFalse((self.dest / "scripts").exists())
        self.assertEqual(install(self.src, self.dest), "已是当前版本")
        (self.src / "SKILL.md").write_bytes(b"v2")
        (self.src / "studio/a.py").unlink()
        self.assertEqual(install(self.src, self.dest), "已更新")
        self.assertEqual((self.dest / "SKILL.md").read_bytes(), b"v2")
        self.assertFalse((self.dest / "studio/a.py").exists())

    def test_unknown_or_changed_tree(self):
        self.dest.mkdir(parents=True)
        with self.assertRaises(ValueError):
            install(self.src, self.dest)
        self.dest.rmdir()
        install(self.src, self.dest)
        (self.dest / "notes.txt").write_bytes(b"private")
        with self.assertRaises(ValueError):
            install(self.src, self.dest)
        (self.dest / "notes.txt").unlink()
        (self.dest / "SKILL.md").write_bytes(b"my local changes")
        with self.assertRaises(ValueError):
            install(self.src, self.dest)
        self.assertEqual((self.dest / "SKILL.md").read_bytes(), b"my local changes")

    def test_links(self):
        install(self.src, self.dest)
        alias = self.base / "link"
        try:
            alias.symlink_to(self.dest, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"本机无权创建链接 {exc}")
        for dest in (alias, alias / "nested"):
            with self.assertRaises(ValueError):
                install(self.src, dest)
        path = self.dest / "studio/a.py"
        path.unlink()
        path.symlink_to(self.src / "studio/a.py")
        with self.assertRaises(ValueError):
            install(self.src, self.dest)
        (self.src / "studio/link.js").symlink_to(self.src / "studio/b.js")
        with self.assertRaises(ValueError):
            install(self.src, self.base / "other")

    def test_failed_switch_rolls_back(self):
        install(self.src, self.dest)
        (self.src / "SKILL.md").write_bytes(b"v2")
        rename = Path.rename

        def fail_once(path, dest):
            if path.name == "new":
                raise OSError("simulated rename failure")
            return rename(path, dest)

        with patch.object(Path, "rename", fail_once), self.assertRaises(OSError):
            install(self.src, self.dest)
        self.assertEqual((self.dest / "SKILL.md").read_bytes(), b"v1")
        self.assertEqual(install(self.src, self.dest), "已更新")


if __name__ == "__main__":
    unittest.main()
