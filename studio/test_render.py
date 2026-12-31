"""Run with STUDIO_TEST_BROWSER=auto or an executable path for optional browser checks."""

import http.client
import json
import os
import socket
import struct
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import render
else:
    import render


MOCK = """
window.renderPage = async (p, image, assets) => {
  if (p.fail) throw new Error('测试中止');
  if (!image.naturalWidth || !assets['底图'].naturalWidth) throw new Error('missing image');
  const canvas = document.createElement('canvas'), layer = document.createElement('canvas');
  canvas.width = layer.width = image.naturalWidth;
  canvas.height = layer.height = image.naturalHeight;
  canvas.getContext('2d').drawImage(image, 0, 0);
  return {canvas, layer, warnings: ['提示 ' + p.id]};
};
"""


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


class RenderTests(unittest.TestCase):
    def require_loopback(self):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", 0))
            except PermissionError:
                self.skipTest("local socket binding is restricted in this sandbox")

    def setUp(self):
        td = tempfile.TemporaryDirectory(prefix="studio 测试 ")
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.dest = self.root / "结果 B"
        self.input = self.root / "原图 样本.png"
        self.input.write_bytes(b"\x89PNG\r\n\x1a\n"
                               + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 0, 0, 0, 0))
                               + chunk(b"IDAT", zlib.compress(b"\x00\x7f\xff")) + chunk(b"IEND", b""))
        self.job = self.root / "译稿.json"
        self.pages = [dict(id=pid, image=self.input.name, assets={"底图": self.input.name},
                           items=[dict(id="1", ja="夜", zh="夜晚")]) for pid in ("001", "002")]
        self.letter = self.root / "letter.js"
        self.letter.write_text(MOCK, encoding="utf-8")
        stub = patch.object(render, "LETTER", self.letter)
        stub.start()
        self.addCleanup(stub.stop)

    def run_job(self):
        self.job.write_text(json.dumps({"pages": self.pages}), encoding="utf-8")
        browser = os.environ.get("STUDIO_TEST_BROWSER", "auto")
        return render.render(self.job, self.dest, None if browser == "auto" else browser)

    def test_preflight_and_no_overwrite(self):
        self.pages[0]["items"][0]["zh"] = ""
        with patch.object(render, "find_browser", side_effect=AssertionError):
            self.assertEqual(self.run_job()["status"], "blocked")
            self.assertFalse(self.dest.exists())
            self.pages[0]["items"][0]["zh"] = "夜晚"
            self.dest.mkdir()
            with self.assertRaises(FileExistsError):
                self.run_job()
            self.assertEqual(list(self.dest.iterdir()), [])

    def test_invalid_id(self):
        for pid in ("../other", "a\\b", "a/b", "C:abc", "cOn", "AUX", "LPT1", "002"):
            with self.subTest(pid=pid):
                self.pages[0]["id"] = pid
                with self.assertRaises(ValueError):
                    render.plan(self.root, self.pages, self.dest)

    def test_only_declared_routes(self):
        self.require_loopback()
        with render.Server(*render.plan(self.root, self.pages, self.dest)) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                def get(route):
                    conn = http.client.HTTPConnection(server.host, timeout=2)
                    try:
                        conn.request("GET", route)
                        res = conn.getresponse()
                        return res.status, res.read()
                    finally:
                        conn.close()
                self.assertEqual(get("/image/0")[0], 404)
                self.assertEqual(get(server.prefix + "image/0"), (200, self.input.read_bytes()))
                self.assertEqual(get(server.prefix + "../letter.js")[0], 404)
            finally:
                server.shutdown()
                thread.join()

    def test_timeout_cleanup(self):
        self.require_loopback()
        with patch.object(render.subprocess, "Popen") as start:
            process = start.return_value.__enter__.return_value
            process.poll.return_value = None
            with self.assertRaises(TimeoutError):
                render.run_browser("dummy", {}, {}, timeout=0)
            process.terminate.assert_called_once()
            self.assertNotIn("--no-sandbox", start.call_args.args[0])

    @unittest.skipUnless(os.getenv("STUDIO_TEST_BROWSER"), "set STUDIO_TEST_BROWSER to enable Chrome tests")
    def test_real_browser(self):
        before = self.input.read_bytes()
        report = self.run_job()
        self.assertEqual(report["pages"][1]["warnings"], ["提示 002"])
        self.assertEqual(report["warnings"], 2)
        self.assertEqual(json.loads((self.dest / "report.json").read_text(encoding="utf-8")), report)
        for name in ("001.png", "002.png", "layers/001.png", "layers/002.png"):
            self.assertEqual((self.dest / name).read_bytes()[:24], before[:24])
        self.assertEqual(before, self.input.read_bytes())
        self.dest = self.root / "失败测试"
        self.pages[-1]["fail"] = True
        with self.assertRaisesRegex(ValueError, "测试中止"):
            self.run_job()
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.root.glob(".studio-*")))


if __name__ == "__main__":
    unittest.main()
