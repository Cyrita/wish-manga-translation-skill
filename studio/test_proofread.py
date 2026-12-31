"""从仓库根目录运行 python3 -B -m unittest discover -s studio -p test_proofread.py。"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

if __package__:
    from .proofread import main, proofread
else:
    from proofread import main, proofread


def draft(*lines):
    return {"pages": [{"id": str(i), "items": [dict(id="01", ja=ja, zh=zh)]}
                      for i, (ja, zh) in enumerate(lines, 1)]}


class Checks(unittest.TestCase):
    def test_cross_page(self):
        job = draft(("先生は来た", "老师|到了"), ("先生は？", "教师呢？"))
        job.update(terms={"先生": "老师", "先": "先"}, forbidden=["教师"])
        issues = proofread(job)["issues"]
        self.assertEqual([(i["page"], i["code"]) for i in issues],
                         [("2", "term"), ("2", "forbidden")])

    def test_pinned_ignores_only_layout(self):
        job = draft(("桃だ！", "这是|桃子！"), ("桃だ！", "这是桃子"))
        for page in job["pages"]:
            page["items"][0]["pinned"] = "这是桃子！"
        self.assertEqual([i["code"] for i in proofread(job)["issues"]], ["pinned"])

    def test_duplicates_and_blanks(self):
        job = draft(("南", " | "), ("北", "北边||公园"))
        job["pages"][1]["id"] = 1
        job["pages"][1]["items"].append(dict(id="01", ja="月", zh="月亮"))
        report = proofread(job)
        self.assertEqual(report["errors"], 4)
        self.assertEqual({i["code"] for i in report["issues"]},
                         {"missing", "duplicate_page", "duplicate_item", "empty_column"})

    def test_keep_and_kana(self):
        job = draft(("みんな", "みんな"), ("猫", "猫ちゃん"), ("クロ", ""))
        job["pages"][-1]["items"][0] = dict(id=1, ja="クロ", keep=True)
        report = proofread(job)
        self.assertEqual((report["errors"], report["warnings"], report["kept"]), (1, 1, 1))
        self.assertEqual([i["code"] for i in report["issues"]], ["untranslated", "kana"])

    def test_expressive_punctuation(self):
        job = draft(("えっ", "啊！？"), ("ね", "等等|！？"), ("好き", "喜欢|♡"),
                    ("…", "……"), ("！", "！"), ("教室", "教室"), ("あ", "♥|……|‼"))
        self.assertEqual(proofread(job)["issues"], [])

    def test_layout_advice_does_not_block(self):
        job = draft(("風", "等等|，还有|风"), ("星", "看到《|星星》"))
        report = proofread(job)
        self.assertEqual(report["status"], "ok")
        self.assertEqual([i["code"] for i in report["issues"]],
                         ["punctuation", "orphan", "punctuation"])

    def test_missing_parentheses_is_advisory(self):
        job = draft(("（まだだよ）", "还没呢"), ("春（朝）と秋(夜)", "春（早上）和秋夜"),
                    ("（え？）", "咦？"))
        report = proofread(job)
        self.assertEqual((report["status"], report["warnings"]), ("ok", 3))
        self.assertEqual({i["code"] for i in report["issues"]}, {"missing_parentheses"})

    def test_unbalanced_parentheses(self):
        job = draft(("（明日）", "（明天"), ("昼", "白天)"), ("今", "）现在（"))
        report = proofread(job)
        self.assertEqual((report["errors"], report["warnings"]), (0, 3))
        self.assertEqual({i["code"] for i in report["issues"]}, {"unbalanced_parentheses"})

    def test_parenthesis_exceptions(self):
        job = draft(("（内緒）", "(秘密)"), ("(一人)", "（独自|一人）"),
                    ("海（うみ）と星(ホシ)", "大海和星星"), ("空(ｿﾗ)", "天空"),
                    ("（♡）", "♡"), ("(^o^)(T_T)", "哈哈"), ("♪", "：）"),
                    ("（このまま）", ""))
        job["pages"][-1]["items"][0]["keep"] = True
        self.assertEqual(proofread(job)["issues"], [])

    def test_cli_new_report(self):
        def run(*argv):
            with redirect_stdout(io.StringIO()) as buf:
                status = main([str(a) for a in argv])
            return status, json.loads(buf.getvalue())

        with tempfile.TemporaryDirectory() as directory:
            path, dest = Path(directory) / "输入.json", Path(directory) / "报告.json"
            path.write_text(json.dumps(draft(("朝", "早上"))), encoding="utf-8-sig")
            original = path.read_bytes()
            self.assertEqual(run(path, "--report", path)[0], 2)
            self.assertEqual(path.read_bytes(), original)
            code, result = run(path, "--report", dest)
            self.assertEqual(code, 0)
            self.assertEqual(result, json.loads(dest.read_text(encoding="utf-8")))
            path.write_text(json.dumps(draft(("夜", ""))), encoding="utf-8")
            self.assertEqual(run(path)[0], 1)
            self.assertEqual(run(path, "--report", dest)[0], 2)
            self.assertEqual(result, json.loads(dest.read_text(encoding="utf-8")))
            path.write_text("{}", encoding="utf-8")
            self.assertEqual(run(path)[0], 2)


if __name__ == "__main__":
    unittest.main()
