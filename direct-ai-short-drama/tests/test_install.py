"""Offline installation and handoff checks. No network, credentials or existing skills required."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import install_codex as installer
import probe_media
import project
import setup_drama as setup
import source


class SetupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)/"临时 环境"
        self.base.mkdir()
        settings = patch.dict(os.environ, {"CODEX_HOME": str(self.base), "DRAMA_COMPILER": ""})
        settings.start()
        self.addCleanup(settings.stop)
        self.skills = self.base/"skills"

    def test_install_files_and_frontmatter(self):
        target = installer.install(self.skills)
        text = (target/"SKILL.md").read_text(encoding="utf-8")
        self.assertIn("metadata:\n", text)
        for p in ("references/install.md", "scripts/setup_drama.py", "scripts/host_probe.js",
                  "scripts/review_audio.py", "scripts/emit_review.js",
                  "assets/index.jsx", "assets/package-lock.json"):
            self.assertTrue((target/p).is_file(), p)
        for p in ("scripts/install_codex.py", "tests", "node_modules"):
            self.assertFalse((target/p).exists())

    def test_copy_does_not_install_or_claim_ready(self):
        r = subprocess.run([sys.executable, "-B", ROOT/"scripts/install_codex.py"], check=True,
                           capture_output=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertIn("仅复制文件", r.stdout.decode())
        self.assertTrue((self.skills/installer.NAME/"SKILL.md").is_file())
        self.assertEqual(len(list(self.skills.iterdir())), 1)

    def test_unchanged_reuse_and_conflict(self):
        target = installer.install(self.skills)
        with self.assertRaises(ValueError):
            installer.install(self.skills)
        self.assertEqual(installer.install(self.skills, reuse=True), target)
        f = target/"scripts/drama.py"
        f.write_text("custom", encoding="utf-8")
        with self.assertRaises(ValueError):
            installer.install(self.skills, reuse=True)
        self.assertEqual(f.read_text(), "custom")

    def test_failed_copy_has_no_partial_installation(self):
        with patch.object(installer.shutil, "copyfile", side_effect=OSError()):
            with self.assertRaises(OSError):
                installer.install(self.skills)
        self.assertFalse((self.skills/installer.NAME).exists())

    def test_default_and_override(self):
        self.assertEqual(project.codex_skills(), self.skills)
        sibling = self.base/"other"/"grok-video-prompt-compiler"
        (sibling/"scripts").mkdir(parents=True)
        (sibling/"scripts/compile_prompt.py").touch()
        self.assertEqual(project.compiler_dir(sibling.parent), sibling)
        os.environ["DRAMA_COMPILER"] = str(self.base/"chosen")
        self.assertEqual(project.compiler_dir(sibling.parent), self.base/"chosen")
        self.assertEqual(installer.companion(sibling.parent, self.base/"override"), self.base/"override")

    def test_targeted_full_delegates_the_right_paths(self):
        args = ["install_codex.py", "--full", "--skills-dir", str(self.skills), "--asr",
                "--motion", str(self.base/"motion"), "--compiler", str(self.base/"compiler")]
        with patch.object(sys, "argv", args), patch.object(installer.subprocess, "run") as run:
            run.return_value.returncode = 2
            self.assertEqual(installer.main(), 2)
        cmd = run.call_args.args[0]
        self.assertEqual(Path(cmd[2]), self.skills/installer.NAME/"scripts/setup_drama.py")
        self.assertIn("--apply", cmd)
        self.assertIn("--asr", cmd)
        self.assertEqual(cmd[cmd.index("--motion")+1], str(self.base/"motion"))

    @unittest.skipUnless((ROOT.parent/"grok-video-prompt-compiler/scripts/install_codex.py").is_file(),
                         "Companion not in this checkout")
    def test_sibling_is_executable_after_install(self):
        parent = self.base/"separate skills"
        compiler = installer.companion(parent, None)
        self.assertEqual(compiler.parent, parent)
        self.assertTrue(setup.compiler_check(compiler))
        self.assertEqual(project.compiler_dir(parent), compiler)

    @unittest.skipUnless((ROOT.parent/"grok-video-prompt-compiler/scripts/install_codex.py").is_file(),
                         "Companion not in this checkout")
    def test_captured_chinese_output_on_non_chinese_windows(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        script = ROOT.parent/"grok-video-prompt-compiler/scripts/install_codex.py"
        first = subprocess.run([sys.executable, "-B", script, "--skills-dir", self.skills],
                               env=env, capture_output=True, check=True)
        self.assertIn("临时 环境", first.stdout.decode("utf-8"))
        compiler = self.skills/"grok-video-prompt-compiler/scripts/compile_prompt.py"
        result = subprocess.run([sys.executable, "-B", compiler, "--example", "complex-outfit"],
                                env=env, capture_output=True, check=True)
        self.assertIn("source_spec", json.loads(result.stdout.decode("utf-8")))
        help_text = subprocess.run([sys.executable, "-B", ROOT/"scripts/setup_drama.py", "--help"],
                                   env=env, capture_output=True, check=True)
        self.assertIn("本地", help_text.stdout.decode("utf-8"))

    def test_installed_library_paths(self):
        packages, speech, base = project.library_dirs(self.base)
        packages.mkdir()
        speech.mkdir()
        paths = json.loads(probe_media.import_paths(self.base))
        self.assertEqual(list(map(Path, paths)), [packages, speech, base])

    def test_incompatible_motion_tree_never_runs_ci(self):
        (self.base/"my-project.txt").touch()
        with patch.object(probe_media, "execute") as tool:
            with self.assertRaises((ValueError, OSError)):
                setup.motion_packages(self.base)
            tool.assert_not_called()
        self.assertTrue((self.base/"my-project.txt").exists())

    def test_download_failure_never_publishes_directory(self):
        with patch.object(probe_media, "npm_command", return_value=("npm",)), \
             patch.object(probe_media, "execute", side_effect=ValueError("offline")) as call:
            with self.assertRaises(ValueError):
                setup.motion_packages(self.base/"motion")
            self.assertIn("--ignore-scripts", call.call_args.args)
            self.assertNotEqual(call.call_args.kwargs["cwd"], self.base/"motion")
        self.assertEqual(list(self.base.iterdir()), [])

    def test_reject_bad_model_before_publication(self):
        class Response(io.BytesIO):
            def geturl(self):
                return "https://example.org/model"
        with patch.object(setup, "urlopen", side_effect=lambda *a, **k: Response(b"bad")):
            with self.assertRaises(ValueError):
                setup.model_files(self.base/"asr")
        self.assertFalse((self.base/"asr").exists())

    def test_dry_probe_never_installs_or_fetches(self):
        args = argparse.Namespace(motion=self.base, compiler=self.base, asr=True, model=None, apply=False)
        with patch.object(setup, "prepare", side_effect=AssertionError()), \
             patch.object(setup, "urlopen", side_effect=AssertionError()), \
             patch.object(probe_media, "module_check", return_value="ok"), \
             patch.object(setup.preflight, "dependencies"):
            result = setup.configure(args)
        self.assertEqual(result["blocked"], ["compiler"])
        self.assertEqual(result["host"], "pending")
        self.assertEqual(result["generation"], "not-tested")

    def test_complete_environment_skips_pip(self):
        with patch.object(probe_media, "module_check", return_value="ok"), \
             patch.object(probe_media, "execute") as tool:
            setup.python_group(self.base, setup.BASE)
            tool.assert_not_called()

    def test_cli_does_not_leak_subprocess_exception(self):
        args = argparse.Namespace(motion=self.base, compiler=self.base, asr=False, model=None, apply=True)
        with patch.object(setup, "python_group", side_effect=ValueError("PRIVATE-MARKER")), \
             patch.object(probe_media, "module_check", return_value="ok"), \
             patch.object(setup.preflight, "dependencies"):
            result = setup.configure(args)
        self.assertIn("install.python", result["blocked"])
        self.assertNotIn("PRIVATE-MARKER", str(result))


class FrameTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.vid = root/"in.mp4"
        self.vid.write_bytes(b"motion")
        self.out = root/"out.png"
        self.stream = {"codec_type": "video", "width": 720, "height": 1264, "sample_aspect_ratio": "1:1"}

    def run_frame(self, fit):
        with patch.object(source, "probe", return_value={"streams":[self.stream]}), \
             patch.object(source, "run", side_effect=lambda *c: self.out.write_bytes(b"frame")) as proc:
            result = source.take_frame(self.vid, 6, self.out, fit, "9:16")
            return result, proc.call_args.args

    def test_fit_is_opt_in(self):
        result, cmd = self.run_frame(None)
        self.assertNotIn("fit", result)
        self.assertNotIn("crop", str(cmd))
        self.assertEqual(result["frame"], 6)

    def test_fit_preserves_provenance(self):
        result, cmd = self.run_frame("720x1280")
        self.assertIn("force_original_aspect_ratio=increase", result["video_filter"])
        self.assertIn("crop=720:1280", result["video_filter"])
        self.assertIn(result["video_filter"], cmd)
        self.assertEqual(project.load(self.out.with_suffix(".origin.json")), result)
        self.assertEqual(result["original_size"], [720, 1264])
        self.assertEqual(result["image_sha256"], project.sha(self.out))
        self.assertEqual(result["from_take_sha256"], project.sha(self.vid))

    def test_reject_wrong_ratio_odd_size_and_filter_text(self):
        for value in ("1280x720", "9x16", "9000x16000", "0x0", "720x1280,flip"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_frame(value)
            self.assertFalse(self.out.exists())

    def test_non_square_pixels_not_silently_stretched(self):
        self.stream["sample_aspect_ratio"] = "4:3"
        with self.assertRaises(ValueError):
            self.run_frame("720x1280")

    def test_existing_evidence_is_preserved(self):
        self.out.with_suffix(".origin.json").write_bytes(b"old")
        with self.assertRaises(ValueError):
            self.run_frame(None)
        self.assertFalse(self.out.exists())
