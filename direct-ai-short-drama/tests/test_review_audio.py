"""Local fixtures only. Exercise the actual demuxer, WAV muxer and decoder."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL/"scripts"))
import compare_takes
import dialogue_qa
import drama
from local_media import run, streams
import project
import review_audio as audio


class ReviewAudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()/"two voices"
        project.init(cls.root, "离线试听", "9:16")
        cls.src = cls.root/"inputs"/"双轨 带封面.mp4"
        # Two pitches and different durations distinguish the default dub from track zero.
        run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1",
            "-f", "lavfi", "-i", "sine=f=300:d=1:r=48000",
            "-f", "lavfi", "-i", "sine=f=900:d=0.5:r=48000",
            "-f", "lavfi", "-i", "testsrc=s=128x128:d=0.04",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:v",
            "-c:v:0", "mpeg4", "-c:v:1", "mjpeg",
            "-c:a", "aac", "-disposition:a:0", "0", "-disposition:a:1", "default",
            "-disposition:v:1", "attached_pic", cls.src)
        cls.original = project.sha(cls.src)

    def preview(self):
        return audio.prepare(self.root, self._testMethodName, self.src, self.original)

    def test_cover_and_default_dub(self):
        tracks = streams(self.src)
        self.assertTrue(any(t["disposition"]["attached_pic"] for t in tracks))
        result = self.preview()
        self.assertEqual(result["stream"], 2)
        self.assertAlmostEqual(result["seconds"], .5, delta=.03)
        self.assertEqual(project.sha(self.src), self.original)
        dest = Path(result["path"])
        self.assertEqual(project.load(dest.parent/"preview.json"), result)
        self.assertEqual(project.sha(dest), result["sha256"])
        self.assertEqual([t["codec_name"] for t in streams(dest)], ["pcm_s16le"])
        with wave.open(str(dest)) as f:
            self.assertEqual(f.getparams()[:4], (1, 2, 24000, result["frames"]))
            self.assertEqual(len(f.readframes(result["frames"])), result["bytes"]-44)
        with self.assertRaises(FileExistsError):
            self.preview()

    def test_invalid_header_and_short_payload(self):
        data = Path(self.preview()["path"]).read_bytes()
        p = self.root/"inputs"/"broken.wav"
        for invalid in (b"", b"ID3"+data[3:], data[:4]+bytes(4)+data[8:],
                        data[:24]+bytes(4)+data[28:], data[:-2], data+bytes(2)):
            p.write_bytes(invalid)
            with self.assertRaises(ValueError):
                audio.validate(p)
        p.write_bytes(data)
        with self.assertRaises(ValueError):
            audio.validate(p, 2.0)
        # Even an exit code of zero cannot waive the full decoder check.
        with patch.object(audio, "run", return_value=(b"SHA256=wrong", "")):
            with self.assertRaises(ValueError):
                audio.validate(p)

    def test_rebuild_once_from_original(self):
        render = audio._render
        seen = []
        def damage(src, index, dest, raw):
            seen.append((src, index, raw))
            if raw:
                return render(src, index, dest, raw)
            dest.write_bytes(b"ID3"+bytes(100))
        with patch.object(audio, "_render", side_effect=damage):
            result = self.preview()
        self.assertTrue(result["fallback"])
        self.assertEqual(seen, [(self.src, 2, False), (self.src, 2, True)])
        self.assertTrue(result["ready"])
        audio.validate(Path(result["path"]), .5)

    def test_failure_has_no_ready_artifact(self):
        with patch.object(audio, "_render", side_effect=ValueError("damaged")) as render:
            with self.assertRaises(ValueError):
                self.preview()
            self.assertEqual(render.call_count, 2)
        self.assertEqual(list((self.root/"reviews"/self._testMethodName).iterdir()), [])

    def test_changed_source_before_and_during(self):
        with self.assertRaises(ValueError):
            audio.prepare(self.root, "stale", self.src, "0"*64)
        render = audio._render
        def changed(src, *args):
            render(src, *args)
            src.write_bytes(b"changed")
        with patch.object(audio, "_render", side_effect=changed):
            copy = self.root/"inputs"/"copy.mp4"
            copy.write_bytes(self.src.read_bytes())
            with self.assertRaisesRegex(ValueError, "来源改变"):
                audio.prepare(self.root, self._testMethodName, copy, self.original)
        self.assertFalse((self.root/"reviews"/self._testMethodName/"preview.json").exists())

    def test_reject_silent_video_and_external_paths(self):
        silent = self.root/"inputs"/"mute.mp4"
        run("ffmpeg", "-v", "error", "-i", self.src, "-map", "0:v:0", "-c", "copy", silent)
        for src in [silent, Path(__file__)]:
            with self.assertRaises(ValueError):
                audio.prepare(self.root, "silent", src)
        self.assertFalse((self.root/"reviews/silent").exists())

    def test_cli_and_comparison(self):
        out = compare_takes.make(self.root, "compare", [[self.src, "0", "0.35"]])
        source, = out["preview_inputs"]
        cmd = [sys.executable, "-B", str(SKILL/"scripts/drama.py"), str(self.root),
               "audio-preview", "fromCompare", source["source"], "--sha256", source["sha256"]]
        report = json.loads(subprocess.check_output(cmd))
        self.assertEqual(report["input"], source)
        self.assertTrue(report["ready"])
        self.assertAlmostEqual(report["seconds"], .35, delta=.04)

    def test_node_bridge_to_real_preview(self):
        code = """
const {playReview} = require(process.argv[1]);
const [python, project, source] = process.argv.slice(2);
const payloads = [];
const host = {emitAudio: s => payloads.push(s)};
(async () => {
  const input = JSON.parse(source);
  await playReview(host, python, project, input);
  await require('node:assert/strict').rejects(
    playReview(host, python, project, {...input, sha256:'0'.repeat(64)}));
  const [mime, body] = payloads[0].split(',');
  const data = Buffer.from(body,'base64');
  console.log(JSON.stringify([payloads.length, mime, data.subarray(0,4).toString(), data.length]));
})().catch(e => {console.error(e); process.exitCode = 1;});
"""
        data = json.dumps(audio.source_info(self.root, self.src))
        cmd = ["node", "-e", code, str(SKILL/"scripts/emit_review.js"),
               sys.executable, str(self.root), data]
        count, mime, header, length = json.loads(subprocess.check_output(cmd))
        self.assertEqual((count, mime, header), (1, "data:audio/wav;base64", "RIFF"))
        self.assertAlmostEqual((length-44)/48000, .5, delta=.03)

    def test_resume_preserves_order_and_sheet(self):
        plan = {"beats":[dict(id="A", speaker="甲", line="啊", delivery="小声", avoid="抢话", stress="啊")]}
        job = dict(state="retrieved", attempt="T1", voice_plan=plan, file=str(self.src),
                   sha256=self.original, has_audio=True)
        path = project.save(self.root/"private/T1.job.json", job)
        self.addCleanup(path.unlink)
        with patch("takes.call", side_effect=AssertionError("network")):
            def resume():
                return drama.summarize(self.root)["resume"]["T1"]
            self.assertEqual(resume()["action"], "audition")
            a = dialogue_qa.audition(self.root, "T1", "review")
            sheet = project.load(a["sheet"])
            self.assertFalse(sheet["audio_only_checked"])
            sheet["beats"][0]["heard"] = "啊"
            project.save(a["sheet"], sheet, True)
            before = project.sha(a["sheet"])
            self.assertEqual(resume()["reviews"][0]["preview_input"], a["preview_input"])
            self.assertEqual(project.sha(a["sheet"]), before)
            Path(a["wav"]).write_bytes(b"broken")
            self.assertEqual(resume()["action"], "audition")
            self.assertEqual(project.load(path), job)
            for state in ("pending", "unknown"):
                self.assertEqual(dialogue_qa.resume(self.root, dict(job, state=state))["action"], "poll")
            self.assertEqual(dialogue_qa.resume(self.root, dict(job, sha256="changed"))["action"],
                             "verify-original")

    def test_plan_without_private_receipt_holds_order(self):
        path = self.root/"plan.json"
        plan = project.load(path)
        self.addCleanup(project.save, path, plan, True)
        project.save(path, dict(plan, orders=[dict(attempt="Old", state="pending")]), True)
        with patch("takes.call", side_effect=AssertionError("network")):
            info = drama.summarize(self.root)
        self.assertEqual(info["resume"]["Old"]["action"], "verify-original")
