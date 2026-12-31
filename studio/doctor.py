#!/usr/bin/env python3
"""在临时目录实测浏览器、中文字体和 PNG 导出。无需漫画图源。"""

import argparse
import json
import struct
import sys
import tempfile
import zlib
from pathlib import Path


def white_page():
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    # 128 × 128, grayscale, filter 0.
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 128, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * 128) * 128))
            + chunk(b"IEND", b""))


def pixels(path):
    """Decode just the 8-bit RGB/RGBA PNGs exported by the test canvases."""
    data = path.read_bytes()
    if (data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or data[16:25] != struct.pack(">IIB", 128, 128, 8)
            or data[25] not in (2, 6) or data[26:29] != bytes(3)):
        raise ValueError(f"{path.name} 尺寸或格式异常")
    channels = 4 if data[25] == 6 else 3
    blocks, pos = [], 8
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos+4], "big")
        if data[pos+4:pos+8] == b"IDAT":
            blocks.append(data[pos+8:pos+8+length])
        pos += length + 12
    raw = zlib.decompress(b"".join(blocks))
    stride = channels * 128 + 1
    if len(raw) != stride * 128:
        raise ValueError("浏览器导出的 PNG 数据不完整")
    prev = bytearray(stride - 1)
    for offset in range(0, len(raw), stride):
        method = raw[offset]
        if method > 4:
            raise ValueError("无法解码 PNG 滤波数据")
        row = bytearray(raw[offset+1:offset+stride])
        for i, value in enumerate(row):
            a = row[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if method == 4:
                p = a + b - c
                pred = min((a, b, c), key=lambda v: abs(p - v))
            else:
                pred = (0, a, b, (a + b) // 2)[method]
            row[i] = (value + pred) & 255
        for i in range(0, len(row), channels):
            yield i // channels, offset // stride, row[i], row[i+3] if channels == 4 else 255
        prev = row


def check_ink(folder):
    visible = {(x, y) for x, y, red, alpha in pixels(folder / "001.png") if red < 180 and alpha}
    ink = {(x, y) for x, y, _, alpha in pixels(folder / "layers" / "001.png") if alpha > 80}
    if len(visible & ink) < 30 or len(ink) > 2000:
        raise ValueError("合成图或透明文字层异常，请检查浏览器的 Canvas 支持")
    top = {(x, y) for x, y in ink if y < 64}
    bottom = ink - top
    if min(len(top), len(bottom)) < 15:
        raise ValueError("测试文字缺失，请安装简体中文字体后重试")
    # The two glyphs have a 24.2 px baseline step. A missing-glyph box often
    # produces the same bitmap in both positions. This is a heuristic only.
    overlap = max(2 * len({(x, y+dy) for x, y in top} & bottom) / len(ink)
                  for dy in (23, 24, 25))
    if overlap >= 0.9:
        raise ValueError("“你”和“好”字形几乎相同，疑似缺字方框，请检查简体中文字体")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="指定 Chrome、Edge 或 Chromium 可执行文件")
    args = parser.parse_args(argv)
    print("Python", sys.version.split()[0])
    if sys.version_info < (3, 9):
        print("请安装 Python 3.9 或更高版本。")
        return 1
    sys.dont_write_bytecode = True
    if __package__:
        from . import render
    else:
        import render
    try:
        browser = render.find_browser(args.browser)
        print("浏览器", browser, flush=True)
        with tempfile.TemporaryDirectory(prefix="studio-check-") as tmp:
            root = Path(tmp)
            (root / "blank.png").write_bytes(white_page())
            page = dict(id="001", image="blank.png",
                        items=[dict(id="1", ja="こんにちは", zh="你好", at=[64, 64], size=22)])
            job = root / "job.json"
            job.write_text(json.dumps({"pages": [page]}), encoding="utf-8")
            report = render.render(job, root / "out", browser)
            if report["status"] != "ok":
                raise ValueError("内置测试译稿未通过预检")
            check_ink(root / "out")
    except PermissionError as exc:
        print(f"自检受限，{exc}。请检查临时目录、浏览器启动和本机回环端口权限。")
        return 1
    except (OSError, ValueError, zlib.error) as exc:
        print(f"自检失败，{exc}")
        return 1
    print("自检通过。已生成 128 × 128 合成图和透明文字层，“你”和“好”均有字迹且字形不同。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
