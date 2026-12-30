"""python -m unittest -v   (needs no internet)"""
import json
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

from abrielle_agent import __main__ as app
from abrielle_agent import calendar_sa, content, images, render, schedule, video, wording

ROOT = Path(__file__).resolve().parent.parent
CFG = app.load_config()
START = date.fromisoformat(str(CFG["schedule"]["start_date"]))
TWO_YEARS = list(app.plan(START, 730, CFG, history=[]))


class Wording(unittest.TestCase):
    def test_nothing_repeats_for_two_years(self):
        body = [wording.body(p["caption"]) for p in TWO_YEARS]
        self.assertGreater(len(body), 370)
        self.assertEqual(len(body), len(set(body)))

    def test_same_topic_is_well_spaced(self):
        last = {}
        for p in TWO_YEARS:
            d = date.fromisoformat(p["date"])
            if p["topic"] in last:
                self.assertGreater((d - last[p["topic"]]).days, 30, p["topic"])
            last[p["topic"]] = d

    def test_captions_are_clean(self):
        for p in TWO_YEARS:  # build_post already refuses blocked words; check the rest here
            tags = [w for w in p["caption"].split() if w.startswith("#")]
            self.assertTrue(8 <= len(tags) <= 15 and len(tags) == len(set(tags)), tags)
            self.assertNotIn("%23", p["caption"])
            self.assertEqual(len(p["tips"]), 3)

    def test_blocked_words_are_refused(self):
        for bad in ("Time to braai", "best charcoal", "hypoallergenic cat", "kittens available", "only R1500", "20% off"):
            with self.assertRaises(ValueError, msg=bad):
                wording.check({"date": "x", "caption": bad, "headline": ["a", "b"], "tips": []})

    def test_every_text_in_the_library_is_clean(self):
        for t in content.TOPICS + list(content.SPECIAL.values()):
            wording.check({"date": t["id"], "caption": "\n".join(t["openers"] + t["tags"]),
                           "headline": [x for h in t["heads"] for x in h], "tips": t["tips"]})


class Calendar(unittest.TestCase):
    def test_holidays_on_the_day(self):
        for d, name in calendar_sa.special_days(2027).items():
            if d == date(2027, 12, 31) or d >= START:
                self.assertTrue(schedule.is_posting_day(d, CFG), name)
                self.assertEqual(content.build_post(d, [])["topic"], name)
        self.assertEqual(calendar_sa.easter_sunday(2027), date(2027, 3, 28))

    def test_nothing_before_start(self):
        self.assertFalse(schedule.is_posting_day(START - timedelta(days=2), CFG))


    def test_photo_posts_and_reels_take_turns(self):
        kinds = [schedule.kind(START + timedelta(days=2 * i), CFG) for i in range(6)]
        self.assertEqual(kinds, ["post", "reel", "post", "reel", "post", "reel"])
        self.assertEqual(schedule.kind(date(2027, 3, 26), CFG), "post")  # Good Friday


class Reels(unittest.TestCase):
    def test_parts_never_run_past_the_clip(self):
        info = lambda s: {"seconds": s}
        self.assertEqual(len(video.choose_parts([info(30)])), 3)
        self.assertEqual(video.choose_parts([info(8)]), [(0, 0.0, 7.9)])
        for infos, starts in (([info(26)], [0, 9, 20]), ([info(3), info(20), info(5)], None)):
            for i, start, length in video.choose_parts(infos, starts):
                self.assertLessEqual(start + length, infos[i]["seconds"])
        with self.assertRaises(ValueError):
            video.choose_parts([info(10)], [9.5])

    def test_reel_moves_all_the_time(self):
        """Sideways, silent and upright test clips: the result is upright, about 10 s, and never frozen."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name, size, audio in (("a.mp4", "640x360", []), ("b.mp4", "360x640", ["-f", "lavfi", "-i", "sine=d=6"])):
                subprocess.run([render.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                                f"testsrc2=s={size}:d=6:r=25", *audio, "-pix_fmt", "yuv420p", str(tmp / name)], check=True)
            made = video.make_reel([tmp / "a.mp4", tmp / "b.mp4"], ["One", "two."], tmp / "reel.mp4")
            got = video.probe(tmp / "reel.mp4")
            self.assertEqual((got["w"], got["h"], got["sound"]), (1080, 1920, True))
            self.assertAlmostEqual(got["seconds"], made["seconds"], delta=0.1)
            self.assertAlmostEqual(made["seconds"], 10, delta=0.2)
            p = subprocess.run([render.ffmpeg(), "-hide_banner", "-i", str(tmp / "reel.mp4"), "-vf",
                                "freezedetect=n=-60dB:d=0.3", "-an", "-f", "null", "-"], capture_output=True)
            self.assertNotIn(b"freeze_start", p.stderr)
            self.assertEqual([x.name for x in tmp.glob("_*")], [])

    def test_black_borders_and_iphone_hdr(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "hdr.mov"
            subprocess.run([render.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=720x1200:d=8:r=30",
                            "-vf", "pad=720:1280:0:0:black,format=yuv420p10le,setparams=color_primaries=bt2020:"
                            "color_trc=arib-std-b67:colorspace=bt2020nc:range=tv", "-c:v", "libx265", "-x265-params",
                            "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", str(clip)], check=True)
            info = video.probe(clip)
            self.assertTrue(info["hdr"])
            x, y, w, h = video.picture_area(clip, info)
            self.assertEqual((x, y, w), (0, 0, 720))
            self.assertAlmostEqual(h, 1200, delta=6)
            video.make_reel([clip], ["One"], Path(tmp) / "reel.mp4", sound="none")
            self.assertFalse(video.probe(Path(tmp) / "reel.mp4")["hdr"])

    def test_captions(self):
        a = content.build_reel(START, ["A dumpling?", "No, a kitten."], "Fresh from the steamer.", tags=["Dumpling"], history=[])
        self.assertIn("#Dumpling", a["caption"])
        with self.assertRaises(ValueError):  # the same words twice
            content.build_reel(START + timedelta(days=4), ["A dumpling?", "No, a kitten."], "New.", history=[a])
        with self.assertRaises(ValueError):  # blocked words on the screen
            content.build_reel(START, ["Kittens available", "now"], "Hello.", history=[])


class Pictures(unittest.TestCase):
    def test_library(self):
        lib = json.loads((ROOT / "photos/library.json").read_text())
        on_disk = {p.relative_to(ROOT / "photos").as_posix() for p in (ROOT / "photos").rglob("*.jpg")}
        self.assertEqual(set(lib), on_disk)
        for t in content.TOPICS + list(content.SPECIAL.values()):
            n = [v for v in lib.values() if (v.get("cat") == t["cat"] if t["cat"] else v["group"] in t["photos"])]
            self.assertTrue(n, t["id"])

    def test_named_cat_posts_show_only_that_cat(self):
        lib = json.loads((ROOT / "photos/library.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            post = {"date": "2027-01-06", "cat": "Efim", "photo_groups": ["adult"]}
            got = images.pick_photos(post, 2, Path(tmp) / "u.json", Path(tmp) / "b.json", extra=1)
        self.assertEqual({lib[p["id"]].get("cat") for p in got}, {"Efim"})
        self.assertEqual(len(got), 2)

    def test_only_siberian_cats_from_pixabay(self):
        for ok in ("siberian cat, cat, pet", "cat, siberian, kitten, animal"):
            self.assertTrue(images.is_siberian(ok), ok)
        for bad in ("siberian husky, dog", "siberian tiger, cat, zoo", "cat, pet, animal", "siberian iris, flower",
                    "siberian cat, dog, friends", "siberian cat, maine coon", "siberian cat, illustration", "siberia, snow"):
            self.assertFalse(images.is_siberian(bad), bad)

    def test_headlines_fit_beside_the_logo(self):
        for t in content.TOPICS + list(content.SPECIAL.values()):
            for h in t["heads"]:
                for line, kind in zip(h, ("head", "italic")):
                    self.assertLessEqual(render._fit(line, kind, 710 if kind == "head" else 960, 94, 48).getlength(line),
                                         710 if kind == "head" else 960, line)

    def test_posters_have_the_right_size(self):
        lib = json.loads((ROOT / "photos/library.json").read_text())
        post = {"headline": ["What is your cat", "telling you?"]}
        for name in ("adult/bear1.jpg", "adult/abrielle-cat-photo-4.jpg", "play/img_4061.jpg", "tiny/img_3414.jpg"):
            photo = {"image": Image.open(ROOT / "photos" / name).convert("RGB"), "face": lib[name]["face"]}
            self.assertEqual(render.feed(post, photo).size, render.FEED)
            self.assertEqual(render.story(post, photo).size, render.TALL)


if __name__ == "__main__":
    unittest.main()
