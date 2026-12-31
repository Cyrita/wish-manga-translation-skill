"""只在临时目录中用合成字节测试建档和原图核对。"""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .prepare import main
else:
    from prepare import main


class PrepareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "项目"
        self.source = self.root / "原图"
        self.source.mkdir(parents=True)
        self.job = self.root / "工作 目录" / "job.json"

    def run_cli(self, code, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            actual = main(list(map(str, args)))
        self.assertEqual(actual, code, output.getvalue())
        return json.loads(output.getvalue())

    def add(self, *names):
        for name in names:
            (self.source / name).write_bytes(name.encode("utf-8"))

    def test_natural_order_and_schema(self):
        names = ["页1.PNG", "页2.jpg", "页10.JPEG", "页20.WeBp"]
        self.add(*reversed(names), "页0.gif", "notes.txt")
        (self.source / "页3.png").mkdir()
        (self.source / "页3.png" / "4.png").write_bytes(b"nested")
        report = self.run_cli(0, self.source, self.job)
        self.assertEqual(report["pages"], 4)
        data = json.loads(self.job.read_text(encoding="utf-8"))
        pages = []
        for i, name in enumerate(names, 1):
            payload = name.encode("utf-8")
            self.assertEqual((self.source / name).read_bytes(), payload)
            pages.append(dict(id=f"{i:03d}", image="../原图/" + name, items=[],
                              sha256=hashlib.sha256(payload).hexdigest()))
        self.assertEqual(data, dict(terms={}, forbidden=[], pages=pages))

    def test_limit_after_screenshot_sort(self):
        names = ["截屏2026-11-9下午11.09.00.png", "截屏2026-11-10上午12.20.00.png",
                 "截屏2026-11-10上午9.02.09.png", "截屏2026-11-10下午12.02.09.png"]
        self.add(*reversed(names))
        self.run_cli(0, self.source, self.job, "--limit", 3)
        pages = json.loads(self.job.read_text(encoding="utf-8"))["pages"]
        self.assertEqual([Path(p["image"]).name for p in pages], names[:3])

    def test_english_screenshot_sort(self):
        times = ["12.04.58 AM", "9.57.48\u202fAM", "10.03.59 AM", "12.10.08 PM", "1.00.01 PM"]
        names = [f"Screenshot 2025-02-01 at {time}.png" for time in times]
        self.add(*reversed(names))
        self.run_cli(0, "--limit", 10, self.source, self.job)
        pages = json.loads(self.job.read_text(encoding="utf-8"))["pages"]
        self.assertEqual([Path(p["image"]).name for p in pages], names)

    def test_check_after_move_and_windows_separators(self):
        self.add("01.png", "02.png", "03.png")
        self.run_cli(0, self.source, self.job)
        moved = self.root.rename(self.root.with_name("迁移后"))
        job = moved / self.job.relative_to(self.root)
        self.run_cli(0, "--check", job)
        data = json.loads(job.read_text(encoding="utf-8"))
        data["pages"][0]["image"] = r"..\原图\01.png"
        job.write_text(json.dumps(data), encoding="utf-8-sig")
        before = job.read_bytes()
        self.run_cli(0, "--check", job)
        (moved / "原图" / "02.png").write_bytes(b"changed")
        (moved / "原图" / "03.png").unlink()
        issues = self.run_cli(1, "--check", job)["issues"]
        self.assertEqual([(p["id"], p["reason"]) for p in issues],
                         [("002", "changed"), ("003", "missing")])
        self.assertEqual(job.read_bytes(), before)

    def test_empty_nonpositive_and_no_overwrite(self):
        self.run_cli(2, self.source, self.job)
        self.add("01.png")
        for limit in (0, -2):
            self.run_cli(2, self.source, self.job, "--limit", limit)
        self.assertFalse(self.job.exists())
        for existing in (self.source / "01.png", self.root / "existing.json"):
            existing.write_bytes(b"do not replace")
            self.run_cli(2, self.source, existing)
            self.assertEqual(existing.read_bytes(), b"do not replace")

    def test_check_rejects_malformed_records(self):
        self.job.parent.mkdir()
        for entry in ({}, dict(image="a.jpg"), dict(image="a.jpg", sha256="xyz"),
                      dict(image="/tmp/a.jpg", sha256="0" * 64),
                      dict(image=r"C:\pages\a.jpg", sha256="0" * 64)):
            self.job.write_text(json.dumps(dict(pages=[entry])), encoding="utf-8")
            self.run_cli(2, "--check", self.job)


if __name__ == "__main__":
    unittest.main()
