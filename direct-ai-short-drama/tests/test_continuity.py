"""Exercise series continuity, offline carrier conversion and picture-preserving dubs."""
from pathlib import Path
from unittest.mock import patch
import copy, os, sys, tempfile, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import board, series, voice_context, transport, takes, cut, tts_bailian
from project import load,save,init,sha
from local_media import run,streams


class Continuity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.space=tempfile.TemporaryDirectory()
        cls.ref=Path(cls.space.name)/"cloth.png"
        run("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=320x180:duration=1",
            "-frames:v","1","-pix_fmt","rgb24","-n",cls.ref)
    @classmethod
    def tearDownClass(cls):cls.space.cleanup()

    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r=Path(d.name)/"show"
        init(self.r,"样片","16:9")
        self.f=self.r.parent/"people.json"
        self.config=dict(fixed_roles=["甲"],motion_notes={"甲":"转身时保留帽檐的编织纹理"},
                 appearance_notes={"甲":"草编帽"},voice_notes={"甲":"自然的青年声"},
                 tts_sources={"甲":dict(provider="bailian",model=tts_bailian.FLASH,voice="role_a")},
                 portraits={"甲":[dict(file=str(self.ref),sha256=sha(self.ref))]})
    def bind(self,images=True):
        save(self.f,self.config)
        cfg=series.prepare(self.f,images)
        series.attach(self.r,cfg)
        return cfg
    def test_visible_only(self):
        self.bind()
        p=voice_context.resolved(self.r,dict(cast={"甲":"主角"}))
        s=dict(id="X",people=["甲"],camera="平视",start="站在门口")
        p.update(ratio="16:9")
        job=board.opening(self.r,p,s,"one")
        self.assertIn("帽檐",job["prompt"])
        self.assertEqual(len(job["refs"]),1)
        job=board.opening(self.r,p,dict(s,visible=[]),"two")
        self.assertNotIn("帽檐",job["prompt"])
        self.assertEqual(job["refs"],[])
    def test_old_direction_cannot_replace_voice(self):
        self.bind(False)
        p=dict(voice_notes={"甲":"旧配音","乙":"客串"})
        self.assertEqual(voice_context.effective(self.r,p),{"甲":"自然的青年声","乙":"客串"})
        self.assertEqual(voice_context.summary(self.r,p)["ignored_voice_overrides"],["甲"])
    def test_missing_appearance_rejected(self):
        self.config.pop("portraits")
        with self.assertRaises(ValueError): self.bind()
    def test_missing_actor_rejected(self):
        self.config['fixed_roles'].append("乙")
        with self.assertRaises(ValueError): self.bind()
    def test_voice_only_import(self):
        self.config.pop("portraits")
        self.bind(False)
        self.assertEqual(series.casting(self.r,{"甲":{}})["甲"]["voice"],"role_a")
    def test_changed_locked_appearance(self):
        self.bind()
        p=load(self.r/"project.json")
        p["appearance_notes"].pop("甲")
        save(self.r/"project.json",p,True)
        with self.assertRaises(ValueError):series.visual_plan(self.r,{})
    def test_character_override(self):
        self.bind(False)
        with self.assertRaises(ValueError):series.casting(self.r,{"甲":{"character":"旧人物"}})
    def test_wrong_profile_rejected(self):
        cfg=self.bind(False)
        other=copy.deepcopy(cfg)
        other[0]["tts_bindings"]["甲"]["binding"]="test"
        other[0]["fixed_roles"]["甲"]=series.identity(other[0],"甲")
        with self.assertRaises(ValueError):series.casting(self.r,{"甲":{}},other)
    def test_explicit_recast_separate(self):
        self.bind(False)
        new=series.casting(self.r,{"甲":{"recast":True,"voice":"role_b","model":tts_bailian.FLASH}})
        self.assertEqual(new["甲"]["voice"],"role_b")
        self.assertEqual(series.casting(self.r,{"甲":{}})["甲"]["voice"],"role_a")
    def test_jpeg_deterministic(self):
        f=self.r/"stills/art.png"
        f.write_bytes(self.ref.read_bytes()+b'\0'*1048576)
        def wire():return transport.wire(self.r,f,f.read_bytes(),sha(f),'16:9','720p')
        data,item=wire()
        self.assertTrue(item['converted'])
        self.assertEqual(item["source_sha256"],sha(f))
        self.assertEqual(item["sha256"],sha(self.r/item['file']))
        self.assertIn(b"image/jpeg",takes.part({},data,"id")[0])
        self.assertEqual(data,wire()[0])
        (self.r/item['file']).write_bytes(b'different')
        with self.assertRaises(ValueError):wire()
    def test_png_preserved(self):
        f=self.r/"stills/art.png"
        f.write_bytes(self.ref.read_bytes())
        data,info=transport.wire(self.r,f,f.read_bytes(),sha(f),"16:9","720p")
        self.assertEqual(data,f.read_bytes())
        self.assertFalse(info["converted"])
        self.assertIn(b"image/png",takes.part({},data,"test")[0])
    def test_wrong_digest(self):
        with self.assertRaises(ValueError):transport.wire(self.r,self.ref,b'x','wrong','16:9','720p')
    def test_transparency_guard(self):
        f=self.r/"stills/art.png"
        run("ffmpeg","-v","error","-f","lavfi","-i","color=white@0.25:s=320x180,format=rgba","-frames:v","1","-n",f)
        f.write_bytes(f.read_bytes()+b'\0'*1048576)
        with self.assertRaisesRegex(ValueError,"透明"):transport.wire(self.r,f,f.read_bytes(),sha(f),"16:9","720p")
    def test_uncharged_failure_only(self):
        for status,flag,expected in [('failed',False,'0'),('failed',None,'0.12'),('failed','false','0.12'),('completed',False,'0.12')]:
            j=dict(quote=dict(seconds=5,ratio='16:9'))
            takes.check_response(j,dict(id="local",price_usd="0.12",error=dict(charged=flag),status=status))
            self.assertEqual(j['usd'],expected)
    def test_mix_reject_bad_hash_and_old_output(self):
        folder=self.r/"edits/mix"
        save(folder/"motion/public/master.wav","invalid")
        save(folder/"silent.mp4","invalid")
        with self.assertRaisesRegex(ValueError,"母带"):
            cut.use_master(self.r,"mix","edits/mix/silent.mp4","bad","sealed","check")
        save(folder/"sealed.mp4","keep")
        with self.assertRaisesRegex(ValueError,"保留"):
            cut.use_master(self.r,"mix","edits/mix/silent.mp4","bad","sealed","check")
        self.assertEqual((folder/"sealed.mp4").read_bytes(),b"keep")
    def test_mix_reject_slowdown(self):
        folder=self.r/"edits/mix"
        save(folder/"timeline.json",dict(rate=24,frames=24,cuts=[],dialogue=[]))
        save(folder/"motion/edit.json",load(folder/"timeline.json"))
        save(folder/"motion/public/master.wav","fake")
        save(folder/"silent.mp4","fake")
        vid=[dict(codec_type="video",nb_frames=24,avg_frame_rate="24/1",duration=1)]
        snd=[dict(codec_type="audio",channels=2,codec_name="pcm_s24le",sample_rate=48000,duration=1.3)]
        with patch("cut.streams",side_effect=[vid,snd]),patch("cut.ff",side_effect=AssertionError("unexpected render")):
            with self.assertRaisesRegex(ValueError,"未变速"):
                cut.use_master(self.r,"mix","edits/mix/silent.mp4",sha(folder/"motion/public/master.wav"),"sealed","check")
