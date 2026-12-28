import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from sim_cinema import (
    AudioMixer,
    Timeline,
    Trace,
    build_storyboard_html,
    contact_edges,
    current_style,
    detect_contact_events,
    draw_watermark,
    load_style,
    optical_title_card,
    split_quad,
    write_frames,
)
from sim_cinema.style import main
from sim_cinema.verify import check_frames, check_poses


class TestKit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)
        self.trace = Trace(
            0.001,
            ("body",),
            ("sensor",),
            np.zeros((9, 1, 3)),
            np.tile([1.0, 0, 0, 0], (9, 1, 1)),
            np.zeros((9, 1)),
        )
        self.clock = Timeline.from_keys(24, [(0, 0), (2, 6), (4, 8)])

    def test_frame_map(self):
        np.testing.assert_array_equal(self.clock.steps, [0, 3, 6, 7, 8])
        self.assertEqual(self.clock.movie_time(6), 2 / 24)
        self.assertAlmostEqual(self.clock.movie_time(4), 4 / 3 / 24)
        held = Timeline(30, [0, 2, 2, 2, 4])
        self.assertEqual(held.movie_time(2), 1 / 30)
        self.assertEqual(held.movie_time(3), 3.5 / 30)
        with self.assertRaises(ValueError):
            held.movie_time(5)
        for steps in ([1, 0], [1.2, 2.4], [-1, 2], [1, 1]):
            with self.assertRaises(ValueError):
                Timeline(24, steps)
        with self.assertRaises(ValueError):
            Timeline.from_keys(24, [(0, 0), (0, 3)])

    def test_layers_and_corrupted_csv(self):
        f = self.d / "frames.csv"
        a = list(self.clock.rows(self.trace))
        b = list(self.clock.rows(self.trace, layer="overlay", offset=1))
        write_frames(f, a, b)
        self.assertEqual(check_frames(f, a + b), 10)
        with self.assertRaises(ValueError):
            write_frames(f, a, a)
        f.write_text(f.read_text().replace("trace.npz", "bad.npz", 1))
        with self.assertRaises(ValueError):
            check_frames(f, a + b)

    def test_pose_errors_and_quaternion_cover(self):
        f = self.d / "pose.npz"
        t = self.trace
        t.save(self.d / "trace.npz")
        ref = Trace.load(self.d / "trace.npz")
        self.assertEqual(ref.bodies, t.bodies)
        s = self.clock.steps
        xyz = t.xyz[s]
        quat = -t.quat[s]

        def report():
            np.savez(f, xyz=xyz, quat=quat, steps=s, names=t.bodies, fps=24, version="test")
            return check_poses(ref, self.clock, f)

        self.assertEqual(report()["max_angle_rad"], 0)
        xyz[3, 0, 1] = 0.00001
        with self.assertRaises(ValueError):
            report()
        xyz[:] = 0
        quat[1, 0] = [0.8, 0, 0, 0.6]
        with self.assertRaises(ValueError):
            report()
        quat[1, 0] = [np.nan, 0, 0, 0]
        with self.assertRaises(ValueError):
            report()

    def test_independent_contacts(self):
        # Eight distinct sensor edges at the published THREADLOCK G cue times.
        times = [4.907407, 5.42029, 11.876042, 11.896875, 21.156463, 23.645833, 25.5, 25.559524]
        forces = np.vstack([np.zeros(8), np.eye(8) * 28])

        def hits(mode):
            return detect_contact_events(forces, lambda i: times[i - 1], cooldown=mode)

        self.assertEqual([t for t, _, _ in hits("channel")], times)
        self.assertEqual(len(hits("global")), 6)
        self.assertEqual(
            len(detect_contact_events(np.array([0, 100, 0, 120]), lambda i: i / 1000, min_gap_s=0)),
            2,
        )

    def test_force_peaks_and_hush(self):
        edges = contact_edges([0, 20, 21, 0, 88, 89, 0], sample_rate=1000, peak_s=0.01)
        self.assertEqual([e.peak for e in edges], [21, 89])
        mix = AudioMixer(1)
        mix.music[:] = 0.2
        mix.room[:] = 0.1
        mix.hush(0.5, duck_db=-12)
        self.assertAlmostEqual(float(mix.music[24000, 0]), 0.2 * 10 ** (-12 / 20), places=6)
        self.assertAlmostEqual(float(mix.music[40000, 1]), 0.2)
        np.testing.assert_allclose(mix.room, 0.1)

    def test_native_quad(self):
        tile = Image.new("RGB", (640, 360), "red")
        im = split_quad([tile] * 4, size=(1280, 720))
        self.assertEqual(im.size, (1280, 720))
        self.assertEqual(im.getpixel((1279, 719)), (255, 0, 0))

    def test_style_scopes(self):
        original = current_style()
        im = Image.new("RGB", (900, 500))
        draw_watermark(im)
        self.assertIsNone(im.getbbox())
        self.assertEqual(original.credit, "")
        config = self.d / "look.json"
        config.write_text('{"preset":"marine","credit":"Demo","accent":"#fca210"}')
        with load_style(config).use() as look:
            draw_watermark(im)
            self.assertIsNotNone(im.getbbox())
            page = build_storyboard_html({"video_src": "out.mp4"}, self.d / "index.html").read_text(
                encoding="utf8"
            )
            self.assertIn("Demo", page)
            self.assertIn(look.accent, page)
            self.assertEqual(load_style(config, credit="").credit, "")
            with load_style(preset="paper").use():
                self.assertEqual(current_style().preset, "paper")
            self.assertEqual(current_style(), look)
        self.assertEqual(current_style(), original)
        for bad in [{"accent": "red;"}, {"credit": "a\nb"}, {"typo": 5}, {"preset": "missing"}]:
            with self.assertRaises(ValueError):
                load_style(bad)

    def test_cli_for_automation(self):
        for args in [["styles"], ["resolve", "--style", "paper", "--credit", "Lab"]]:
            out = io.StringIO()
            with patch("sys.argv", ["sim-cinema", *args]), redirect_stdout(out):
                main()
            data = json.loads(out.getvalue())
            if args[0] == "styles":
                self.assertEqual([x["preset"] for x in data], ["graphite", "paper", "marine"])
                self.assertTrue(all(not x["credit"] for x in data))
            else:
                self.assertEqual(data["credit"], "Lab")

    def test_manual_chooser(self):
        log = io.StringIO()
        with (
            patch("sys.argv", ["sim-cinema", "resolve", "--interactive"]),
            patch("builtins.input", side_effect=["3", "My Lab"]),
            patch("sys.stderr", new=io.StringIO()),
            redirect_stdout(log),
        ):
            main()
        result = json.loads(log.getvalue())
        self.assertEqual((result["preset"], result["credit"]), ("marine", "My Lab"))

    def test_portable_manifest(self):
        f = self.d / "index.html"
        m = {
            "video_src": "clip.mp4",
            "title": "A & B <lab>",
            "author": 'X "Q"',
            "chapters": [{"label": "<title>", "time": 0, "tc": "0"}],
            "shots": [{"t0": 0, "name": "<heading>", "url": "./frames.csv"}],
        }
        html = build_storyboard_html(m, f).read_text(encoding="utf8")
        self.assertIn("A &amp; B &lt;lab&gt;", html)
        self.assertNotIn(".innerHTML", html)
        self.assertNotIn("Krist21a", html)
        self.assertNotIn("<heading>", html)
        for bad in ["file:///private", "//example.com/image", "data:text/plain,test"]:
            with self.assertRaises(ValueError):
                build_storyboard_html({**m, "video_src": bad}, f)
        with self.assertRaises(ValueError):
            build_storyboard_html({**m, "chapters": [{"time": -1}]}, f)

    def test_no_personal_overlay(self):
        for name in ("paper", "graphite", "marine"):
            with load_style(preset=name).use() as style:
                im = optical_title_card("Example", "", 2, size=(640, 360))
                self.assertEqual(
                    im.getpixel((0, 0)), Image.new("RGB", (1, 1), style.background).getpixel((0, 0))
                )
                self.assertNotIn("Krist21a", style.credit)


if __name__ == "__main__":
    unittest.main()
