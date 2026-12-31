#!/usr/bin/env python3
"""按文件名顺序建立译稿，或核对译稿中记录的原图。全程只读原图。"""

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path, PureWindowsPath


EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
# macOS 截图可能使用“下午1.02.03”或“1.02.03 PM”。先换算为 24 小时制。
CLOCK = re.compile(r"(?:\s*(上午|下午|午前|午後)\s*(\d{1,2})(?=[.:])"
                   r"|(?<!\d)(\d{1,2})([.:]\d{2}[.:]\d{2})\s*(am|pm)\b)")


def clock_key(match):
    prefix, hour, other_hour, minutes, suffix = match.groups()
    value = int(hour or other_hour)
    if not 1 <= value <= 12:
        return match.group()
    pm = (prefix or suffix) in {"下午", "午後", "pm"}
    return (" " if prefix else "") + str(value % 12 + 12 * pm) + (minutes or "")


def natural_key(path):
    name = unicodedata.normalize("NFC", path.name).casefold()
    parts = re.split(r"(\d+)", CLOCK.sub(clock_key, name))
    return [int(s) if s.isdecimal() else s for s in parts], path.name


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def prepare(source, job, limit=None):
    if limit is not None and limit < 1:
        raise ValueError("--limit 必须是正整数")
    images = sorted((p for p in source.resolve().iterdir()
                     if p.suffix.lower() in EXTENSIONS and p.is_file()), key=natural_key)
    if not images:
        raise ValueError("源目录顶层没有 PNG、JPG、JPEG 或 WebP 图片")
    base = job.parent.resolve()
    pages = []
    for number, image in enumerate(images[:limit], 1):
        # 相对路径统一写成 /，迁移时只需保持译稿与原图的相对位置。
        relative = Path(os.path.relpath(image, base)).as_posix()
        pages.append(dict(id=f"{number:03d}", image=relative, sha256=digest(image), items=[]))
    data = dict(terms={}, forbidden=[], pages=pages)
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    base.mkdir(parents=True, exist_ok=True)
    with job.open("xb") as dest:
        dest.write(encoded)
    return dict(status="ok", pages=len(pages), job=str(job))


def check(job):
    data = json.loads(job.read_text(encoding="utf-8-sig"))
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages:
        raise ValueError("pages 应为非空数组")
    issues = []
    for number, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            raise ValueError(f"第 {number} 页应为对象")
        image, expected = page.get("image"), page.get("sha256")
        if not isinstance(image, str) or not image or PureWindowsPath(image).anchor:
            raise ValueError(f"第 {number} 页 image 应为相对路径")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise ValueError(f"第 {number} 页缺少有效的 sha256")
        path = job.parent / image.replace("\\", "/")
        try:
            if digest(path) == expected.lower():
                continue
            reason = "changed"
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            reason = "missing"
        issues.append(dict(id=page.get("id", number), image=image, reason=reason))
    return dict(status="changed" if issues else "ok", pages=len(pages), issues=issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", help="原图目录（不扫描子目录）")
    parser.add_argument("job", type=Path, nargs="?", help="新的译稿 JSON，不覆盖已有文件")
    parser.add_argument("--limit", type=int, help="只取排序后的前 N 张图")
    parser.add_argument("--check", type=Path, metavar="JOB", help="核对已有译稿的原图和 SHA-256")
    args = parser.parse_args(argv)
    try:
        if args.check:
            if args.source or args.job or args.limit is not None:
                parser.error("--check JOB 不能与新建译稿参数混用")
            result = check(args.check)
        else:
            if not args.source or not args.job:
                parser.error("请指定原图目录和新译稿路径，或使用 --check JOB")
            result = prepare(args.source, args.job, args.limit)
    except FileExistsError:
        result = dict(status="error", message="输出路径已存在，未覆盖")
    except (OSError, ValueError) as exc:
        result = dict(status="error", message=str(exc))
    print(json.dumps(result, ensure_ascii=False))
    return {"ok": 0, "changed": 1, "error": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
