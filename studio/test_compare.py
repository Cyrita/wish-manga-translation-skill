"""Exercise the offline viewer generator on tiny synthetic PNGs."""

import contextlib
import io
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from urllib.parse import unquote

if __package__:
    from .compare import build, pages
else:
    from compare import build, pages


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("A", "B", "日文"):
            (self.root / name).mkdir()

    def add(self, name, folders=("A", "B"), width=2):
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", width, 1, 8, 0, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(width + 1))) + chunk(b"IEND", b""))
        for folder in folders:
            (self.root / folder / name).write_bytes(png)

    def test_natural_order_and_optional_original(self):
        self.add("10.png", ("A", "B", "日文"))
        self.add("2.png")
        self.add("2.png", ("日文",), width=3)
        self.add("3.png", ("B",))
        with contextlib.redirect_stderr(io.StringIO()):
            pairs = list(pages(self.root))
        self.assertEqual([(p["file"], p["jp"]) for p in pairs],
                         [("2.png", False), ("10.png", True)])

    def test_escaping_and_output_protection(self):
        name = "第 1 张 #%.png"
        self.add(name)
        pair = next(pages(self.root))
        self.assertEqual(unquote(pair["file"]), name)
        self.assertNotIn("#", pair["file"])
        path = build(self.root)
        self.assertIn(pair["file"], path.read_text(encoding="utf-8"))
        path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            build(self.root)
        self.assertEqual(path.read_bytes(), b"keep")

    def test_reject_empty_and_misaligned_pairs(self):
        with self.assertRaises(ValueError):
            build(self.root)
        self.add("01.png")
        self.add("01.png", ("B",), width=3)
        with self.assertRaises(ValueError):
            build(self.root)
        self.assertFalse((self.root / "对比.html").exists())

    def test_select_start_by_stem(self):
        self.add("002.png", ("日文", "A", "B"))
        self.add("第 8 张.png")
        with self.assertRaisesRegex(ValueError, "001"):
            build(self.root, "001")
        self.assertFalse((self.root / "对比.html").exists())
        page = build(self.root, "第 8 张").read_text(encoding="utf-8")
        self.assertIn("show(1);", page)
        self.assertNotIn("__START__", page)


if __name__ == "__main__":
    unittest.main()
