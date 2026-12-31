#!/usr/bin/env python3
"""日中漫画译稿预检。退出码 0 通过（可有提示），1 需修订，2 输入输出错误。"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path


KANA = re.compile(r"[ぁ-ゖゝゞァ-ヺヽヾㇰ-ㇿｦ-ﾝ]")
OPEN = "（〔［【《〈「『“‘([{"
CLOSE = "，。、；：！？）〕］】》〉」』”’％,.!?:;%)]}"


def field(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} 应为非空字符串")
    return value.strip()


def identifier(record, label):
    if not isinstance(record, dict):
        raise ValueError(f"{label} 应为对象")
    key = record.get("id")
    return str(key) if type(key) is int else field(key, f"{label}.id")


def records(record, label):
    values = record.get(label)
    if not isinstance(values, list) or not values:
        raise ValueError(f"{label} 应为非空数组")
    return values


def characters(text):
    """不把标点、空格、心形符等当成文字。"""
    return any(c.isalnum() for c in text)


def parentheses(text, *, japanese=False):
    """数出含正文的括注，另行记录括号缺失或先闭后开的情况。"""
    text = unicodedata.normalize("NFKC", text)
    if japanese:
        # 只忽略汉字后紧跟的注音，独立的全假名括注仍可能是内心独白。
        text = re.sub(r"(?<=[㐀-䶿一-鿿々])\([ぁ-ゖァ-ヺー]+\)", "", text)
    stack = []
    pairs = 0
    unmatched = False
    for i, c in enumerate(text):
        if c == "(":
            stack.append(i)
        elif c == ")":
            if not stack:
                unmatched = True
                continue
            body = text[stack.pop() + 1:i].strip()
            # 跳过纯符号以及 (T_T)、(^o^) 等以符号分隔单字的表情。
            if body.strip("。？！?!…～~.♡♥♪").isalnum() or re.search(r"[㐀-䶿一-鿿]|[^\W_]{2}", body):
                pairs += 1
    return pairs, unmatched or bool(stack)


def columns(text):
    """按竖排阅读顺序检查手工分栏，独立的感叹和表情属于合法台词。"""
    parts = [s.strip() for s in text.split("|")]
    if len(parts) == 1:
        return
    for i, part in enumerate(parts, 1):
        if not part:
            yield "error", "empty_column", f"第 {i} 列为空"
        elif characters(part):
            if (i > 1 and part[0] in CLOSE) or (i < len(parts) and part[-1] in OPEN):
                yield "warning", "punctuation", f"第 {i} 列有标点挂在分栏处"
            if len(part) == 1:
                yield "warning", "orphan", f"第 {i} 列只有一个字，检查是否刻意强调"
        elif all(c in "，。、；：,.;:" for c in part):
            yield "warning", "punctuation", f"第 {i} 列只有停顿标点"


def proofread(job):
    if not isinstance(job, dict):
        raise ValueError("译稿应为 JSON 对象")
    terms = job.get("terms", {})
    forbidden = job.get("forbidden", [])
    if not isinstance(terms, dict) or not isinstance(forbidden, list):
        raise ValueError("terms 应为对象，forbidden 应为数组")
    terms = {field(k, "日文术语"): field(v, "固定译名") for k, v in terms.items()}
    forbidden = [field(v, "禁用译名") for v in forbidden]
    # 同一起点的全名与简称优先匹配全名。
    pattern = re.compile("|".join(map(re.escape, sorted(terms, key=len, reverse=True)))) if terms else None
    pages = records(job, "pages")
    seen_pages, issues = set(), []
    count = kept = 0

    def note(severity, code, message):
        issues.append(dict(severity=severity, code=code, page=pid, id=rid, message=message))

    for page in pages:
        pid, rid = identifier(page, "页面"), None
        if pid in seen_pages:
            note("error", "duplicate_page", "页号重复")
        seen_pages.add(pid)
        seen = set()
        for item in records(page, "items"):
            rid = identifier(item, f"页 {pid} 的条目")
            count += 1
            if rid in seen:
                note("error", "duplicate_item", "页内条目号重复")
            seen.add(rid)
            ja = field(item.get("ja"), f"{pid}/{rid} 的 ja")
            keep = item.get("keep", False)
            if not isinstance(keep, bool):
                raise ValueError(f"{pid}/{rid} 的 keep 应为布尔值")
            pinned = item.get("pinned")
            if pinned is not None:
                pinned = field(pinned, f"{pid}/{rid} 的 pinned")
            raw = ja if keep else item.get("zh", "")
            if not isinstance(raw, str):
                raise ValueError(f"{pid}/{rid} 的 zh 应为字符串")
            zh = unicodedata.normalize("NFC", raw.replace("|", "").strip())
            if not zh:
                note("error", "missing", "缺少译文，保留日文请设 keep=true")
                continue
            if pinned and zh != unicodedata.normalize("NFC", pinned.replace("|", "")):
                note("error", "pinned", "与指定原句不一致")
            if keep:
                kept += 1
                continue
            if pattern:
                for key in dict.fromkeys(pattern.findall(ja)):
                    if terms[key] not in zh:
                        note("error", "term", f"「{key}」需译为「{terms[key]}」")
            for name in forbidden:
                if name in zh:
                    note("error", "forbidden", f"出现禁用译名「{name}」")
            if KANA.search(zh):
                if zh == unicodedata.normalize("NFC", ja):
                    note("error", "untranslated", "日文未翻译，原样保留请设 keep=true")
                else:
                    note("warning", "kana", "译文中有假名，请核对")
            pairs, unmatched = parentheses(zh)
            if unmatched and characters(zh):
                note("warning", "unbalanced_parentheses", "译文圆括号不配对，请检查左右括号及其顺序")
            elif parentheses(ja, japanese=True)[0] > pairs:
                note("warning", "missing_parentheses", "译文可能漏了原文括注的圆括号，请核对")
            for issue in columns(raw):
                note(*issue)

    errors = sum(i["severity"] == "error" for i in issues)
    return dict(status="blocked" if errors else "ok", pages=len(pages), items=count,
                kept=kept, errors=errors, warnings=len(issues) - errors, issues=issues)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path, help="UTF-8 译稿 JSON")
    parser.add_argument("--report", type=Path, help="另存为新报告，不覆盖已有文件")
    args = parser.parse_args(argv)
    try:
        report = proofread(json.loads(args.job.read_text(encoding="utf-8-sig")))
        output = json.dumps(report, ensure_ascii=False, indent=2)
        if args.report:
            with args.report.open("x", encoding="utf-8") as dest:
                dest.write(output + "\n")
    except FileExistsError:
        print(json.dumps(dict(status="error", message="报告路径已存在，未覆盖"), ensure_ascii=False))
        return 2
    except (OSError, ValueError) as exc:
        print(json.dumps(dict(status="error", message=f"译稿或报告读写失败，{exc}"), ensure_ascii=False))
        return 2
    print(output)
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
