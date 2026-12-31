"""从本地仓库安装或更新 manga-zh-studio，无需网络或第三方库。"""

import argparse
import hashlib
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path


NAME = "manga-zh-studio"
MARKER = ".manga-zh-studio.sha256"
REQUIRED = ("SKILL.md", "agents/openai.yaml", "LICENSE", "THIRD_PARTY_NOTICES.md")


def default_dest():
    home = os.environ.get("CODEX_HOME") or "~/.codex"
    return Path(home).expanduser() / "skills" / NAME


def check_link(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    # Windows 的目录联接也可能重定向到安装目录以外。
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"拒绝操作链接或重解析点 {path}")


def copy_payload(src, stage):
    for subdir in ("agents", "studio"):
        check_link(src / subdir)
        (stage / subdir).mkdir()
    files = [src / name for name in REQUIRED]
    files.extend(p for p in (src / "studio").iterdir()
                 if p.suffix in {".py", ".js", ".html"} and not p.name.startswith("test_"))
    for path in files:
        check_link(path)
        if not path.is_file():
            raise ValueError(f"安装资源缺失或不是普通文件 {path}")
        shutil.copyfile(path, stage / path.relative_to(src))


def signature(root):
    """记录每个文件的相对路径与摘要，额外的空目录同样视作改动。"""
    digest = hashlib.sha256()
    for folder in (root, root / "agents", root / "studio"):
        check_link(folder)
        for path in sorted(folder.iterdir(), key=lambda p: p.name):
            check_link(path)
            if path == root / MARKER or path in (root / "agents", root / "studio"):
                continue
            if not path.is_file():
                raise ValueError(f"发现额外目录或特殊文件 {path}")
            digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return (NAME + " v1 " + digest.hexdigest() + "\n").encode("ascii")


def verified(root):
    check_link(root)
    marker = root / MARKER
    check_link(marker)
    if not marker.is_file():
        raise ValueError(f"不是本安装器创建的目录，未覆盖 {root}")
    saved = marker.read_bytes()
    if saved != signature(root):
        raise ValueError(f"安装目录有本地改动，未覆盖 {root}")
    return saved


def install(src, dest):
    src, dest = src.absolute(), dest.expanduser().absolute()
    for path in (*reversed(dest.parents), dest, src):
        check_link(path)
    if src.resolve() == dest.resolve() or dest.resolve() in src.resolve().parents:
        raise ValueError("请从独立的仓库副本执行安装")
    before = verified(dest) if dest.exists() else None
    dest.parent.mkdir(parents=True, exist_ok=True)
    # 在同一文件系统暂存。仅在完整复制后切换，失败时保留旧版。
    temp = Path(tempfile.mkdtemp(prefix=".studio-", dir=dest.parent))
    stage, old = temp / "new", temp / "old"
    try:
        stage.mkdir()
        copy_payload(src, stage)
        after = signature(stage)
        if before == after:
            return "已是当前版本"
        (stage / MARKER).write_bytes(after)
        if before is not None:
            dest.rename(old)
        try:
            if before is not None and verified(old) != before:
                raise ValueError("安装期间目录发生变化")
            if os.path.lexists(dest):
                raise ValueError("安装期间目标路径已被占用")
            stage.rename(dest)
        except Exception:
            if before is not None:
                if os.path.lexists(dest):
                    raise ValueError(f"目标路径被占用，原版本保留在 {old}")
                old.rename(dest)
            raise
        if before is not None:
            shutil.rmtree(old)
        return "已更新" if before is not None else "已安装"
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        if not os.path.lexists(old):
            temp.rmdir()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, help="完整安装目录，默认位于 Codex 的 skills 下")
    args = parser.parse_args(argv)
    try:
        dest = args.dest or default_dest()
        action = install(Path(__file__).parent.parent, dest)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"安装未完成，{exc}", file=sys.stderr)
        return 1
    print(f"{action} {dest.expanduser().absolute()}。请重启 Codex 或新开会话加载技能。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
