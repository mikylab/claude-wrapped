"""settings.py tests on the fictional fixtures: quick `set` and `show` without a conversation."""
from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "wrapped" / "scripts"))
sys.path.insert(0, str(ROOT / "examples"))

import autoconfig  # noqa: E402
import config  # noqa: E402
import make_fixtures  # noqa: E402


class SettingsCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="wrapped-settings-"))
        cls.fx = make_fixtures.build(cls.tmp / "fx")
        cls.home = cls.tmp / "fake claude home"      # no wrapped/config.toml inside, so no user defaults
        cls.home.mkdir()
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        import settings
        self.settings = settings

    def folder(self, text: str | None = None, newline: str = "\n") -> Path:
        """A fresh output folder whose name has a space and an e-acute, with wrapped.toml holding `text`."""
        type(self).n += 1
        out = self.tmp / f"my wrapped é {self.n}"
        out.mkdir()
        if text is not None:
            (out / "wrapped.toml").write_text(text, encoding="utf-8", newline=newline)
        return out

    def rendered(self) -> str:
        return autoconfig.render_toml({"name": "Alex Taylor", "names": ["Alex Taylor"], "emails": ["alex@example.com"],
                                       "repos": [self.fx["transit"].as_posix(), self.fx["dashboards"].as_posix()],
                                       "start": "2026-01-01", "end": "2026-12-31"})

    def run_cli(self, out: Path, *args: str) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = self.settings.main(["--out-dir", str(out), "--claude-home", str(self.home), *args])
        return code, buf.getvalue()

    def load(self, out: Path) -> dict:
        return config.load(out / "wrapped.toml", user_config=None)

    def test_open_is_no_longer_a_preset_but_old_files_still_load(self):
        original = self.rendered()
        legacy = original.replace('# preset = "standard"', 'preset = "open"', 1)
        self.assertNotEqual(legacy, original)
        out = self.folder(legacy)
        self.assertEqual(self.load(out)["privacy"]["preset"], "standard")
        code, text = self.run_cli(out, "set", "preset", "open")
        self.assertEqual(code, 2, text)
        self.assertIn("preset must be strict | standard, got 'open'", text)
        code, text = self.run_cli(out, "set", "open")
        self.assertEqual(code, 2, text)
        self.assertIn("set open on", text)
        self.assertEqual((out / "wrapped.toml").read_text(encoding="utf-8"), legacy)
        code, text = self.run_cli(out, "set", "strict")
        self.assertEqual(code, 0, text)
        self.assertIn("privacy.preset: standard -> strict", text)

    def test_preset_round_trip_changes_one_line_and_keeps_comments(self):
        original = self.rendered()
        out = self.folder(original)
        code, text = self.run_cli(out, "set", "preset", "strict")
        self.assertEqual(code, 0, text)
        self.assertIn("privacy.preset: standard -> strict", text)
        self.assertIn("/wrapped", text.splitlines()[-1])
        after = (out / "wrapped.toml").read_text(encoding="utf-8")
        changed = [(a, b) for a, b in zip(original.splitlines(), after.splitlines()) if a != b]
        self.assertEqual(len(original.splitlines()), len(after.splitlines()))
        self.assertEqual(len(changed), 1, changed)
        self.assertTrue(changed[0][1].startswith('preset = "strict"'))
        self.assertIn("# strict | standard", changed[0][1])
        self.assertTrue(changed[0][0].startswith('# preset = "standard"'))      # the commented line is used
        self.assertEqual(changed[0][0].index("# strict"), changed[0][1].index("# strict"))   # comment keeps column
        self.assertEqual(self.load(out)["privacy"]["preset"], "strict")
        self.assertEqual(self.run_cli(out, "set", "preset", "standard")[0], 0)
        self.assertEqual((out / "wrapped.toml").read_text(encoding="utf-8"),
                         after.replace('preset = "strict"  ', 'preset = "standard"', 1))
        self.assertEqual(self.run_cli(out, "set", "preset", "strict")[0], 0)
        self.assertEqual((out / "wrapped.toml").read_text(encoding="utf-8"), after)

    def test_written_settings_leave_the_preset_to_the_audience(self):
        original = self.rendered()
        self.assertIn('# preset = "standard"', original)
        self.assertEqual(self.load(self.folder(original))["privacy"]["preset"], "standard")
        social = original.replace('audience = "team"', 'audience = "social"', 1)
        out = self.folder(social)
        self.assertEqual(self.load(out)["privacy"]["preset"], "strict")
        code, text = self.run_cli(out, "show")
        self.assertIn("strict (repo names as aliases", text)
        # once a preset is set, it wins over the audience
        self.assertEqual(self.run_cli(out, "set", "preset", "standard")[0], 0)
        self.assertEqual(self.load(out)["privacy"]["preset"], "standard")

    def test_same_value_again_does_not_rewrite(self):
        out = self.folder(self.rendered())
        before = (out / "wrapped.toml").read_bytes()
        code, text = self.run_cli(out, "set", "theme", "editor")
        self.assertEqual(code, 0, text)
        self.assertIn("already editor", text)
        self.assertEqual((out / "wrapped.toml").read_bytes(), before)

    def test_unknown_name_is_one_line_and_exit_2(self):
        out = self.folder(self.rendered())
        code, text = self.run_cli(out, "set", "colour", "red")
        self.assertEqual(code, 2)
        self.assertEqual(len(text.strip().splitlines()), 1, text)
        for name in ("preset", "theme", "video-seconds", "music"):
            self.assertIn(name, text)
        self.assertNotIn("Traceback", text)

    def test_bad_values_leave_the_file_alone(self):
        out = self.folder(self.rendered())
        before = (out / "wrapped.toml").read_bytes()
        for name, value in (("preset", "loud"), ("theme", "pink"), ("video-seconds", "0"),
                            ("video-seconds", "nan"), ("open", "maybe"), ("paper", "B5")):
            with self.subTest(name=name, value=value):
                code, text = self.run_cli(out, "set", name, value)
                self.assertNotEqual(code, 0)
                self.assertEqual(len(text.strip().splitlines()), 1, text)
                self.assertNotIn("Traceback", text)
                self.assertEqual((out / "wrapped.toml").read_bytes(), before)

    def test_a_file_that_fails_to_load_after_the_edit_is_restored(self):
        broken = self.rendered().replace('theme = "editor"', 'theme = "pink"')
        out = self.folder(broken)
        before = (out / "wrapped.toml").read_bytes()
        code, text = self.run_cli(out, "set", "preset", "strict")
        self.assertNotEqual(code, 0)
        self.assertEqual(len(text.strip().splitlines()), 1, text)
        self.assertIn("brand.theme", text)
        self.assertEqual((out / "wrapped.toml").read_bytes(), before)

    def test_missing_key_and_missing_section_are_added(self):
        original = self.fx["config"].read_text(encoding="utf-8")
        self.assertNotIn("preset", original)
        self.assertNotIn("[review]", original)
        out = self.folder(original)
        self.assertEqual(self.run_cli(out, "set", "preset", "strict")[0], 0)
        lines = (out / "wrapped.toml").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[lines.index("[privacy]") + 1], 'preset = "strict"')
        code, text = self.run_cli(out, "set", "paper", "a4")
        self.assertEqual(code, 0, text)
        self.assertIn("review.paper: Letter -> A4", text)
        after = (out / "wrapped.toml").read_text(encoding="utf-8")
        self.assertTrue(after.startswith(original.split("[privacy]")[0]))   # everything before is untouched
        self.assertTrue(after.endswith('\n[review]\npaper = "A4"\n'), after[-60:])
        cfg = self.load(out)
        self.assertEqual((cfg["privacy"]["preset"], cfg["review"]["paper"]), ("strict", "A4"))
        for name, value, want in (("open", "off", ("outputs", "open", False)),
                                  ("card-images", "false", ("outputs", "card_images", False)),
                                  ("video-seconds", "45", ("video", "seconds", 45)),
                                  ("music", "off", ("video", "music", False)),
                                  ("theme", "neon", ("brand", "theme", "editor")),
                                  ("theme", "blueprint", ("brand", "theme", "blueprint"))):
            with self.subTest(name=name):
                code, text = self.run_cli(out, "set", name, value)
                self.assertEqual(code, 0, text)
                section, key, val = want
                self.assertEqual(self.load(out)[section][key], val)

    def test_crlf_line_endings_are_kept(self):
        out = self.folder(self.rendered(), newline="\r\n")
        for name, value in (("preset", "strict"), ("video-seconds", "12.5"), ("music", "off")):
            self.assertEqual(self.run_cli(out, "set", name, value)[0], 0)
        raw = (out / "wrapped.toml").read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertIn(b'preset = "strict"', raw)
        self.assertTrue(raw.endswith(b"\r\n[video]\r\nmusic = false\r\nseconds = 12.5\r\n"), raw[-60:])
        self.assertEqual(self.load(out)["video"]["seconds"], 12.5)

    def test_shorthand_preset(self):
        out = self.folder(self.rendered())
        code, text = self.run_cli(out, "set", "strict")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.load(out)["privacy"]["preset"], "strict")

    def test_show_lists_settings_and_commands_without_repo_names(self):
        out = self.folder(self.rendered())
        self.run_cli(out, "set", "preset", "strict")
        code, text = self.run_cli(out, "show")
        self.assertEqual(code, 0, text)
        self.assertIn((out / "wrapped.toml").as_posix(), text)
        for needle in ("2026-01-01", "strict", "repo names as aliases", "teammates hidden", "Claude usage off",
                       "editor", "Letter", "30", "Commands", "/wrapped configure <name> <value>", "/wrapped check",
                       "/wrapped video", "/wrapped help", "video-seconds"):
            self.assertIn(needle, text)
        self.assertIn("editor | foil | blueprint | graphite", text)
        self.assertNotIn("ember", text)
        self.assertEqual(self.run_cli(out, "set", "theme", "ember")[0], 0)
        self.assertNotIn("experimental", text)
        for name in ("transit-pipeline", "dashboards"):
            self.assertNotIn(name, text)
        self.assertTrue(text.replace(out.as_posix(), "").isascii())

    def test_show_counts_an_excluded_repo_however_it_is_spelled(self):
        import os
        transit = self.fx["transit"]
        variants = [str(transit).upper(), str(transit).replace("/", "\\").lower()] if os.name == "nt" else []
        link = self.tmp / "link-to-transit"
        try:
            link.symlink_to(transit, target_is_directory=True)
            variants.append(link.as_posix())
        except OSError:
            pass
        for variant in variants:
            with self.subTest(variant=variant):
                text = self.rendered().replace("exclude = []", f"exclude = [{variant!r}]".replace("'", '"')
                                               .replace("\\", "\\\\"), 1)
                code, shown = self.run_cli(self.folder(text), "show")
                self.assertEqual(code, 0, shown)
                self.assertIn("repos:         1\n", shown)

    def test_missing_file_is_created_with_detected_defaults(self):
        home = self.tmp / "auto home"
        for repo in (self.fx["transit"], self.fx["dashboards"]):
            (home / "projects" / autoconfig.encode_project_folder(repo.resolve())).mkdir(parents=True)
        out = self.folder(None)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.settings.main(["--out-dir", str(out), "--claude-home", str(home), "show"])
        text = buf.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("detected defaults", text.splitlines()[0])
        cfg = self.load(out)
        self.assertEqual(sorted(Path(r).name for r in cfg["repos"]["include"]), ["dashboards", "transit-pipeline"])
        self.assertIn("repos:", text)
        self.assertIn("2", text)


if __name__ == "__main__":
    unittest.main()
