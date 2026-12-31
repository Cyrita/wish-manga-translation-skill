#!/usr/bin/env python3
"""用独立的临时浏览器配置在本机嵌字。只接受新输出目录。"""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from .proofread import proofread
else:
    from proofread import proofread


LETTER = Path(__file__).with_name("letter.js")
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".avif": "image/avif", ".gif": "image/gif", ".bmp": "image/bmp"}
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
INDEX = b'<!doctype html><meta charset="utf-8"><script src="letter.js" defer></script><script src="run.js" defer></script>'
RUN = b"""
(async () => {
  const post = async (url, body) => {
    const res = await fetch(url, {method: 'POST', body});
    if (!res.ok) throw new Error('upload ' + url + ': ' + res.status);
  };
  const load = async url => {
    const image = new Image();
    image.src = url;
    await image.decode();
    return image;
  };
  const save = async (url, canvas) => {
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
    if (!blob) throw new Error('PNG encoding failed');
    await post(url, blob);
  };
  let id = '';
  try {
    const jobs = await (await fetch('pages.json')).json();
    const results = [];
    for (const [i, {page, source, files}] of jobs.entries()) {
      id = page.id;
      const image = await load(source);
      const assets = Object.create(null);
      for (const [key, url] of Object.entries(files)) assets[key] = await load(url);
      const {canvas, layer, warnings = [], fonts = {}} = await window.renderPage(page, image, assets);
      if (!Array.isArray(warnings) || warnings.some(s => typeof s !== 'string'))
        throw new Error('warnings must be an array of strings');
      if (!canvas.width || !canvas.height || canvas.width !== layer.width || canvas.height !== layer.height)
        throw new Error('canvas and layer dimensions must match');
      await save('page/' + i, canvas);
      await save('layer/' + i, layer);
      results.push({id, width: canvas.width, height: canvas.height, warnings, fonts});
    }
    await post('done', JSON.stringify(results));
  } catch (e) {
    await post('error', JSON.stringify(id + ': ' + String(e)));
  }
})();
"""


def find_browser(requested=None):
    if requested:
        exe = shutil.which(str(requested))
        if not exe:
            raise ValueError(f"找不到浏览器可执行文件 {requested}")
        return exe
    choices = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
               "microsoft-edge", "microsoft-edge-stable", "chrome", "msedge"]
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for app in ("Google Chrome", "Microsoft Edge", "Chromium"):
                choices.append(str(root / (app + ".app") / "Contents" / "MacOS" / app))
    if os.name == "nt":
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            if key in os.environ:
                for name in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                             "Chromium/Application/chrome.exe"):
                    choices.append(str(Path(os.environ[key]) / name))
    for choice in choices:
        found = shutil.which(choice)
        if found:
            return found
    raise ValueError("未找到 Chrome、Edge 或 Chromium，请用 --browser 指定可执行文件")


def plan(root, pages, stage):
    """Map opaque, fixed routes to declared local inputs and validated outputs."""
    inputs, outputs, jobs, ids = {}, {}, [], set()

    def image(value):
        if not isinstance(value, str) or not value or Path(value).anchor:
            raise ValueError(f"图片须使用相对路径 {value!r}")
        path = root / value
        mime = TYPES.get(path.suffix.lower())
        if not mime or not path.is_file():
            raise ValueError(f"图片不存在或格式不支持 {path}")
        url = f"image/{len(inputs)}"
        inputs[url] = mime, path
        return url

    for i, page in enumerate(pages):
        pid = str(page["id"])
        key = unicodedata.normalize("NFC", pid).casefold()
        if (not re.fullmatch(r"[\w-]+", pid) or key in ids or
                re.fullmatch(r"con|aux|prn|nul|com[1-9¹²³]|lpt[1-9¹²³]", key)):
            raise ValueError(f"页号不适合作为文件名或有重名 {pid!r}")
        ids.add(key)
        assets = page.get("assets", {})
        if not isinstance(assets, dict):
            raise ValueError(f"{pid} 的 assets 应为对象")
        jobs.append(dict(page=dict(page, id=pid), source=image(page.get("image")),
                         files={k: image(v) for k, v in assets.items()}))
        outputs[f"page/{i}"] = stage / (pid + ".png")
        outputs[f"layer/{i}"] = stage / "layers" / (pid + ".png")
    inputs.update({"": ("text/html", INDEX), "run.js": ("text/javascript", RUN),
                   "letter.js": ("text/javascript", LETTER.read_bytes()),
                   "pages.json": ("application/json", json.dumps(jobs, allow_nan=False).encode())})
    return inputs, outputs


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Do not log the per-run secret.

    def route(self):
        if self.headers.get("Host") == self.server.host and self.path.startswith(self.server.prefix):
            return self.path[len(self.server.prefix):]
        return None

    def do_GET(self):
        entry = self.server.inputs.get(self.route())
        if not entry:
            return self.send_error(404)
        mime, data = entry
        try:
            size = data.stat().st_size if isinstance(data, Path) else len(data)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; "
                             "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if isinstance(data, Path):
                with data.open("rb") as src:
                    shutil.copyfileobj(src, self.wfile)
            else:
                self.wfile.write(data)
        except OSError as err:
            self.server.fail(str(err))

    def do_POST(self):
        route, server = self.route(), self.server
        dest = server.outputs.get(route)
        if (self.headers.get("Origin") != "http://" + server.host or
                (not dest and route not in ("done", "error"))):
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (512 if dest else 8) * 1024 * 1024:
                raise ValueError("浏览器返回数据长度异常")
            if dest:
                with dest.open("xb") as out:
                    header = self.rfile.read(len(PNG))
                    if header != PNG:
                        raise ValueError("浏览器未返回 PNG")
                    out.write(header)
                    length -= len(header)
                    while length:
                        chunk = self.rfile.read(min(length, 1024 * 1024))
                        if not chunk:
                            raise ValueError("PNG 接收不完整")
                        out.write(chunk)
                        length -= len(chunk)
                server.last_write = time.monotonic()
            else:
                result = json.loads(self.rfile.read(length))
                if route == "error":
                    raise ValueError(str(result))
                if (not isinstance(result, list) or len(result) * 2 != len(server.outputs)
                        or not all(p.is_file() for p in server.outputs.values())):
                    raise ValueError("浏览器返回页数不完整")
                server.result = result
            self.send_response(204)
            self.end_headers()
            if not dest:
                server.done.set()
        except (OSError, ValueError) as err:
            server.fail(str(err))


class Server(ThreadingHTTPServer):
    # Wait for request threads before removing the staging area.
    daemon_threads = False

    def __init__(self, inputs, outputs):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = "%s:%d" % self.server_address
        self.prefix = "/" + secrets.token_urlsafe(32) + "/"
        self.inputs, self.outputs = inputs, outputs
        self.result, self.error = None, None
        self.done = threading.Event()
        self.last_write = time.monotonic()

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(10)
        return sock, addr

    def fail(self, reason):
        self.error = reason
        self.done.set()


def run_browser(exe, inputs, outputs, timeout=120):
    with tempfile.TemporaryDirectory(prefix="studio-browser-") as profile, Server(inputs, outputs) as server:
        url = "http://" + server.host + server.prefix
        command = [exe, "--headless=new", "--user-data-dir=" + profile, "--no-first-run",
                   "--no-default-browser-check", "--disable-background-networking",
                   "--disable-extensions", "--disable-sync", "--no-proxy-server", url]
        thread = threading.Thread(target=server.serve_forever, args=(0.1,))
        thread.start()
        try:
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) as browser:
                try:
                    while not server.done.wait(0.2):
                        if browser.poll() is not None:
                            raise ValueError(f"浏览器提前退出，状态码 {browser.returncode}")
                        if time.monotonic() - server.last_write > timeout:
                            raise TimeoutError(f"浏览器超过 {timeout} 秒未返回图像")
                    if server.error is not None:
                        raise ValueError(f"嵌字失败，{server.error}")
                    return server.result
                finally:
                    if browser.poll() is None:
                        browser.terminate()
                        try:
                            browser.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            browser.kill()
        finally:
            server.shutdown()
            thread.join()


def publish(stage, dest):
    if os.name == "nt":
        stage.rename(dest)  # On Windows rename fails when dest already exists.
        return
    dest.mkdir()  # Reserve the name exclusively before replacing this empty directory.
    try:
        stage.replace(dest)
    except BaseException:
        dest.rmdir()
        raise


def render(job_path, dest, browser=None):
    job = json.loads(job_path.read_text(encoding="utf-8-sig"))
    check = proofread(job)
    if check["errors"]:
        return {"status": "blocked", "proofread": check}
    if os.path.lexists(dest):
        raise FileExistsError(f"输出路径已存在，未覆盖 {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(dest.parent), prefix=".studio-") as tmp:
        stage = Path(tmp) / "result"
        inputs, outputs = plan(job_path.parent, job["pages"], stage)
        (stage / "layers").mkdir(parents=True)
        results = run_browser(find_browser(browser), inputs, outputs)
        report = dict(status="ok", proofread=check, pages=results,
                      warnings=sum(len(p["warnings"]) for p in results))
        (stage / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
        publish(stage, dest)
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path, help="译稿 JSON 路径")
    parser.add_argument("output", type=Path, help="尚不存在的成品目录")
    parser.add_argument("--browser", help="Chrome、Edge 或 Chromium 可执行文件路径")
    args = parser.parse_args(argv)
    try:
        report = render(args.job, args.output, args.browser)
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        print(json.dumps(dict(status="error", message=str(err)), ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())
