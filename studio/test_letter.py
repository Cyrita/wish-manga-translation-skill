"""Integration tests for the shipped Canvas renderer using generated white pages."""
import json
import os
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import doctor, render
else:
    import doctor
    import render


@unittest.skipUnless(os.environ.get("STUDIO_TEST_BROWSER"), "set STUDIO_TEST_BROWSER=auto for lettering")
class LetterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.job = self.root / "稿件.json"
        self.output = self.root / "新页"
        (self.root / "source.png").write_bytes(doctor.white_page())

    def render_pages(self, *pages):
        for i, page in enumerate(pages):
            page.update(id=str(i+1).zfill(3), image="source.png")
        self.job.write_text(json.dumps(dict(pages=pages)), encoding="utf-8")
        exe = os.environ["STUDIO_TEST_BROWSER"]
        return render.render(self.job, self.output, None if exe == "auto" else exe)

    def test_layer_mask_geometry_and_crop(self):
        text = dict(id="1", ja="こんにちは", zh="你好", at=[64,64], size=22)
        result = self.render_pages(
            dict(items=[text], paper=[dict(rect=[10,10,20,20],fill="#111"),
                dict(rect=[35,35,45,45],fill="#111"),dict(interior=[15,15,50,50])]),
            dict(items=[dict(text, at=[1,1])],crop=[0,0,100,90]),
            dict(items=[text,dict(text,id="2",angle=15)]),
            dict(items=[dict(text,angle=-16,fit=[7,15])]))
        a,b,c,d = result["pages"]
        self.assertEqual(a["warnings"], [])
        self.assertEqual((b["width"], b["height"]), (100,90))
        self.assertIn("超出画布",str(b["warnings"]))
        self.assertIn("字框相交",str(c["warnings"]))
        self.assertIn("缩小",str(d["warnings"]))
        doctor.check_ink(self.output)
        ink = {(x,y) for x,y,r,a in doctor.pixels(self.output / "001.png") if r<180 and a}
        self.assertIn((18,18),ink)
        self.assertNotIn((40,40),ink)
        self.assertEqual((self.root/"source.png").read_bytes(),doctor.white_page())

    def test_wrong_text_in_art_layer_aborts(self):
        with self.assertRaisesRegex(ValueError,"分段文字"):
            self.render_pages(dict(items=[dict(id="1",ja="朝",zh="早上",parts=[dict(text="下午")])]))
        self.assertFalse(self.output.exists())

    def test_print_faces_and_text_scale(self):
        fields = [("dialogue", "hei", "FZLTZHK--GBK1-0", "sans"),
                  ("name", "heavy", "FZLTTHK--GBK1-0", "sans"),
                  ("tag", "yuanBold", "STYuanti-SC-Bold", "round")]
        def sample(preset, scale):
            return dict(textScale=scale, items=[
                dict(id="1", ja="田中", zh="田中", at=[64,64], size=22, preset=preset)])
        report = self.render_pages(*(sample(p, scale) for p, *_ in fields for scale in (1,2)))
        self.assertEqual(report["warnings"],0)
        for i, (_, key, ps, fallback) in enumerate(fields):
            original, high = report["pages"][i*2:i*2+2]
            self.assertIn(original["fonts"][key], {ps, "fallback:" + fallback})
            self.assertEqual(high["fonts"], original["fonts"])
            for page in (original, high):
                self.assertEqual((page["width"],page["height"]),(128,128))
                path = self.output / "layers" / (page["id"] + ".png")
                dots = [(x,y) for x,y,_,a in doctor.pixels(path) if a>100]
                self.assertGreater(len(dots),50)
                self.assertTrue(all(30 < x < 98 and 30 < y < 98 for x,y in dots))

    def test_patch_fades_only_inside_clip(self):
        page = dict(assets={"patch":"source.png"},items=[dict(id="1",ja="例",keep=True)],
                    paper=[dict(rect=[0,0,128,128],fill="#000"),
                           dict(asset="patch",rect=[0,0,128,128],feather=8,
                                clip=[[24,24],[104,24],[104,104],[24,104]])])
        self.render_pages(page)
        row = [r for x,y,r,a in doctor.pixels(self.output / "001.png") if y==64]
        self.assertEqual(row[:24], [0]*24)
        self.assertEqual(row[104:], [0]*24)
        self.assertEqual(row[32:96],[255]*64)
        self.assertTrue(0 < row[25] < row[28] < row[30] < 255)

    def test_column_starts_and_caption_spacing(self):
        def sample(**style):
            return dict(items=[dict(id="1",ja="あ",at=[64,64],size=18,**style)])
        report = self.render_pages(
            sample(zh="田田|田田田田"),
            sample(zh="田田|田田田田",align="center"),
            sample(zh="田田|田田田田",preset="dialogue"),
            sample(zh="田中　花子",preset="name"),
            sample(zh="田中花子",preset="name"),
            sample(zh="田中 花子",preset="name",keepSpaces=True),
            sample(zh="人物　说明",preset="bio"),
            sample(zh="人物 说明",preset="bio"))
        self.assertEqual(report["warnings"],0)

        def ink(n):
            path = self.output / "layers" / f"{n:03d}.png"
            return {(x,y) for x,y,_,a in doctor.pixels(path) if a>100}
        def offset(n):
            dots = ink(n)
            return min(y for x,y in dots if x>=64)-min(y for x,y in dots if x<64)
        self.assertLessEqual(abs(offset(1)),1)
        self.assertGreater(offset(2),15)
        self.assertLessEqual(abs(offset(3)),1)
        self.assertEqual(ink(4),ink(5))
        self.assertNotEqual(ink(5),ink(6))
        self.assertEqual(ink(7),ink(8))


if __name__ == "__main__":
    unittest.main()
