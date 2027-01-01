"""No external API calls. Offline speech provider, real ffmpeg and an isolated project."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import project as p
import tts
import tts_bailian as api
import tts_mix as mix
import numpy as np
import cut


class Speech(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"episode"
        p.init(self.root,"example","16:9")
        self.ed=self.root/"edits/ref"
        self.tl=dict(cuts=[dict(id="B01",start=0,stop=48,src="c000.mp4",source_in=0,source_out=48,
                                 source_rate="24",freeze_frames=0)],
                     rate=24,frames=48,width=320,height=180,events=[],
                     dialogue=[[4,12,"你好","甲"],[12,22,"银行","甲"],[30,40,"谢谢","乙"]])
        self.plan=dict(voice_notes={"甲":"轻柔","乙":"另一人的说明"},shots=[dict(id="B01",lines=[
            dict(who="甲",say="你好，银行？",reading="按机构读",cue="意外"),dict(who="乙",say="谢谢")])])
        self.cfg=dict(voices={"甲":{"voice":"a_v4"}},turns={"1":{"pronunciation":{"银行":"yin2 hang2"}}},
                      bed_tracks=["inputs/bed.wav"])
        self.args=argparse.Namespace(version="new",edit="ref",config="tts.json",video=None,
                    first=False,synthesize=False,max_cny=None,cached_only=False)
        self.body=api.build("你好","a_v4","")
        self.commit()
        self.sample=(np.sin(np.arange(12000)*.15)*9000).astype("<i2").tobytes()
        self.reply=(self.sample,dict(request_id="aaabbbccc",words={},characters=10))

    def commit(self):
        p.save(self.root/"plan.json",self.plan,True)
        p.save(self.root/"tts.json",self.cfg,True)
        p.save(self.ed/"timeline.json",self.tl,True)

    def turns(self):
        return tts.script(self.root,self.plan,self.tl,self.cfg)

    def test_turns(self):
        part,=self.turns()
        self.assertEqual(part["rows"],[1,2])
        self.assertEqual(part["role"],"甲")
        data=part["body"]["input"]
        self.assertEqual(data["text"],"你好，银行？")
        self.assertEqual(data["instruction"],"轻柔 意外 按机构读")
        self.assertEqual(data["hot_fix"]["pronunciation"],[{"银行":"yin2 hang2"}])
        self.assertNotIn("另一人",str(data))

    def test_offline_no_keys_or_spend(self):
        with patch.object(api,"setting",side_effect=AssertionError),patch.object(api,"fetch",side_effect=AssertionError):
            result=tts.make(self.root,self.args)
            self.assertEqual(result["mode"],"offline")
            self.assertEqual(result["estimate_cny"],"0.00140")
            self.assertFalse((self.root/"edits/new").exists())

    def test_identity_and_out_of_range(self):
        for key,value in [("through",3),("window",[0,1.8]),("sync",[.31,1.7]),("rate",2.1),
                          ("text","换一个词"),("pronunciation",{"行":"hang"}),("pronunciation",{"好":"hǎo"}),
                          ("use",[.2,.1]),("pauses",[[.1,-.1]]),("duration",-1),("gain_db",float('inf'))]:
            self.cfg["turns"]["1"]={key:value}
            with self.subTest(field=key),self.assertRaises(ValueError):
                self.turns()

    def test_no_speaker(self):
        del self.tl["dialogue"][0][-1]
        with self.assertRaises(ValueError): self.turns()

    def test_no_voice_guess(self):
        self.cfg["voices"]={"丙":{"voice":"a_v4"}}
        with self.assertRaises(ValueError): self.turns()

    def test_no_credential_prompt(self):
        self.cfg["turns"]["1"]["direction"]="Bearer abcdefghijkl"
        with self.assertRaises(ValueError): self.turns()

    def test_budget_before_submission(self):
        self.args.first=self.args.synthesize=True
        with patch.object(api,"fetch",side_effect=AssertionError):
            for v in [None,"0","NaN","inf","-1","0.00139"]:
                self.args.max_cny=v
                with self.assertRaises(ValueError):tts.make(self.root,self.args)

    def test_cached_only_never_charges(self):
        self.args.cached_only=True
        with patch.object(api,"fetch",side_effect=AssertionError),self.assertRaises(ValueError):
            tts.make(self.root,self.args)

    def test_replay_once(self):
        self.args.first=self.args.synthesize=True
        self.args.max_cny="0.002"
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",return_value=self.reply) as send:
            a=tts.make(self.root,self.args)
            self.cfg["turns"]["1"]["gain_db"]=2
            self.commit()
            b=tts.make(self.root,self.args)
            self.assertEqual(send.call_count,1)
            self.assertEqual(a["preview_input"],b["preview_input"])
            self.assertEqual(b["new_requests"],0)
            self.assertEqual(tts.summary(self.root)["received"],1)
            self.assertNotIn("test",str(a))

    def test_tamper_detected(self):
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",return_value=self.reply) as send:
            path,_=api.fetch(self.root,self.body)
            path.write_bytes(b"stale")
            with self.assertRaises(ValueError): api.fetch(self.root,self.body)
            self.assertEqual(send.call_count,1)

    def test_outcome_unknown_no_resubmit(self):
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",side_effect=TimeoutError("private")) as send:
            for _ in range(2):
                with self.assertRaises(ValueError):api.fetch(self.root,self.body)
            self.assertEqual(send.call_count,1)
            self.assertEqual(tts.summary(self.root)["unsettled"][0][1],"unknown")
            self.assertNotIn("private",next((self.root/"private/tts").glob("*/receipt.json")).read_text())

    def test_region(self):
        with patch.object(api,"setting",return_value="ws-123"):
            self.assertTrue(api.endpoint().startswith("https://ws-123.cn-beijing.maas.aliyuncs.com/"))
        with patch.object(api,"setting",return_value="bad/path"):
            with self.assertRaises(ValueError):api.endpoint()

    def test_stream_usage_is_cumulative(self):
        lines=[b"event:result",b"",b'data:{"usage":{"characters":5},"output":{"audio":{"data":"'+
               base64.b64encode(self.sample)+b'"}}}',b'data:{"usage":{"characters":8},"output":{"finish_reason":"stop"}}']
        out,meta=api.decode(lines)
        self.assertEqual(out,self.sample)
        self.assertEqual(meta["characters"],8)
        for broken in [lines[:-1],lines[-1:],[b'data:{"code":"Rejected"}']]:
            with self.assertRaises(ValueError): api.decode(broken)

    def test_tighten(self):
        a=np.ones((48000,2))*.1
        a[7000:33000]=0
        self.assertLess(len(mix.tighten(a,[[.2,.6]])),len(a))
        with self.assertRaises(ValueError): mix.tighten(a,[[.1,.55]])

    def setup_media(self):
        d=self.ed/"motion/public"
        d.mkdir(parents=True)
        wav=d/"master.wav"
        x=np.arange(96000)/48000
        tone=lambda hz: np.repeat(np.sin(x*hz*6.283)[:,None],2,axis=1)
        bed=tone(90)*.01
        mix.write(wav,bed+tone(660)*.08)
        mix.write(self.root/"inputs/bed.wav",bed)
        cut.ff(self.ed/"film.mp4","-f","lavfi","-i","color=red:s=320x180:r=24:d=2",
               *cut.input_args(wav),"-c:v","libx264","-c:a","aac","-movflags","+faststart")
        import shutil
        shutil.copyfile(self.ed/"film.mp4",d/"c000.mp4")
        self.tl["cuts"][0]["source_sha256"]=p.sha(d/"c000.mp4")
        self.commit()
        p.save(self.ed/"motion/edit.json",dict(self.tl,fx=[]))
        for file in ["package.json","package-lock.json","index.jsx"]:
            shutil.copyfile(ROOT/"assets"/file,self.ed/"motion"/file)
        p.save(self.ed/"film.srt","\n".join(f"{i}\n{cut.stamp(round(a*1000/24))} --> {cut.stamp(round(b*1000/24))}\n{word}\n" for i,(a,b,word,_) in enumerate(self.tl["dialogue"],1)))

    def test_film_keeps_packets_and_other_speaker(self):
        self.setup_media()
        original=p.sha(self.ed/"film.mp4")
        self.args.max_cny="0.01"
        self.args.synthesize=True
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",return_value=self.reply) as send:
            out=tts.make(self.root,self.args)
            self.assertEqual(out["technical"],"pass")
            self.assertEqual(send.call_count,1)
            self.assertEqual(original,p.sha(self.ed/"film.mp4"))
            d=self.root/"edits/new"
            self.assertEqual(p.load(d/"dub.qa.json")["same_picture"]["matching_packets"],48)
            master=mix.pcm(d/"motion/public/master.wav")
            old=mix.pcm(self.ed/"motion/public/master.wav")
            self.assertTrue(np.array_equal(master[44000:],old[44000:]))
            self.assertTrue(np.array_equal(master[:8000],old[:8000]))
            self.assertGreater(np.max(abs(master-old)),.05)
            self.assertTrue((self.root/"reviews/listen-new/mix.wav").exists())
            with self.assertRaises(ValueError): tts.make(self.root,self.args)

    def test_finish_requires_cache(self):
        self.cfg["finish"]={"file":"inputs/f.wav"}
        self.commit()
        self.args.synthesize=True
        self.args.max_cny="2"
        with patch.object(api,"fetch",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"母带"):
            tts.make(self.root,self.args)

    def test_cached_master_binding(self):
        self.setup_media()
        self.args.synthesize=True
        self.args.max_cny="2"
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",return_value=self.reply):
            tts.make(self.root,self.args)
        self.args.synthesize=False
        self.args.cached_only=True
        self.args.version="web"
        master=self.root/"edits/new/motion/public/master.wav"
        self.cfg["finish"]=dict(file=master.relative_to(self.root).as_posix(),input_sha256=p.sha(master),sha256=p.sha(master))
        self.commit()
        self.assertEqual(tts.make(self.root,self.args)["technical"],"pass")
        self.args.version="changed"
        self.cfg["finish"]["input_sha256"]="0"*64
        self.commit()
        with self.assertRaisesRegex(ValueError,"不一致"):tts.make(self.root,self.args)
        self.assertFalse((self.root/"edits/changed/dub.mp4").exists())

    def test_no_clean_bed(self):
        self.setup_media()
        self.cfg["bed_tracks"]=[]
        self.commit()
        self.args.synthesize=True
        self.args.max_cny="1"
        with patch.object(api,"fetch",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"底轨"):
            tts.make(self.root,self.args)

    def locked(self,attach=True):
        import series
        self.receipt=self.root.parent/"source.json"
        self.identity=api.COSY+"-vd-testfixture"
        p.save(self.receipt,dict(state="ready",sha256="d"*64,target_model=api.COSY,voice_id=self.identity))
        ref=self.root.parent/"series.json"
        p.save(ref,dict(voice_notes={"甲":"沉着","乙":"迟疑"},tts_sources={
              "甲":dict(provider="bailian",model=api.FLASH,voice="public_v3.1"),
              "乙":dict(provider="bailian",model=api.COSY,voice_from=dict(file=self.receipt.name,preview_sha256="d"*64),seed=123)}))
        if attach:
            series.attach(self.root,series.prepare(ref))
        self.cfg["voices"]={"甲":{},"乙":{}}
        self.commit()
        return ref

    def test_models_follow_speaker_without_forcing_duration(self):
        self.locked()
        a,b=self.turns()
        self.assertEqual([a["body"]["model"],b["body"]["model"]],[api.FLASH,api.COSY])
        self.assertEqual(a["body"]["input"]["voice"],"public_v3.1")
        self.assertEqual(b["body"]["input"]["voice"],self.identity)
        self.assertEqual(b["body"]["input"]["seed"],123)
        for row in (a,b):
            self.assertNotIn("duration",row["body"]["input"])
            self.assertNotIn("rate",row["body"]["input"])
        public=tts.make(self.root,self.args)
        self.assertEqual(public["new_requests"],2)
        self.assertNotIn(self.identity,str(public))
        self.assertNotIn(str(self.receipt),str(public))
        for f in self.root.rglob("*.json"):
            self.assertNotIn(self.identity,f.read_text("utf8"))

    def test_private_source_redacted_independent_of_model_prefix(self):
        import series
        path=self.locked(False)
        doc=p.load(path)
        doc["tts_sources"]["乙"]["model"]=api.FLASH
        custom=api.FLASH+"-vd-anonymous-fixture"
        p.save(self.receipt,dict(p.load(self.receipt),voice_id=custom,target_model=api.FLASH),True)
        p.save(path,doc,True)
        series.attach(self.root,series.prepare(path))
        self.args.line=3
        self.assertEqual(self.turns()[1]["body"]["input"]["voice"],custom)
        self.assertNotIn(custom,str(tts.make(self.root,self.args)))

    def test_old_episode_voice_override_is_temporary(self):
        self.args.voices_from=self.locked(False)
        before=[p.sha(self.root/f) for f in ("project.json","plan.json")]
        out=tts.make(self.root,self.args)
        self.assertEqual(out["model"],"mixed")
        self.assertIn("沉着",out["turns"][0]["body"]["input"]["instruction"])
        self.assertNotIn(self.identity,str(out))
        self.assertEqual(before,[p.sha(self.root/f) for f in ("project.json","plan.json")])
        self.assertFalse((self.root/"private/series.json").exists())

    def test_only_bound_authorized_roles(self):
        self.locked()
        self.receipt.unlink()
        del self.cfg["voices"]["乙"]
        self.assertEqual([p["role"] for p in self.turns()],["甲"])

    def test_unknown_binding_cannot_silently_switch(self):
        self.locked()
        self.cfg["voices"]["甲"]["voice"]="different"
        with self.assertRaisesRegex(ValueError,"已定声"):
            self.turns()
        self.cfg["voices"]["甲"].update(model=api.MODEL,recast=True)
        self.assertEqual(self.turns()[0]["body"]["model"],api.MODEL)

    def test_modified_local_voice_defeats_cached_pin(self):
        self.locked()
        p.save(self.receipt,dict(p.load(self.receipt),voice_id=self.identity+"2"),True)
        self.args.synthesize=True
        self.args.max_cny="1"
        with patch.object(api,"fetch",side_effect=AssertionError), self.assertRaisesRegex(ValueError,"定声"):
            tts.make(self.root,self.args)

    def test_changed_sample_fails_before_dispatch(self):
        import series
        profile=self.locked(False)
        audio=self.root.parent/"ref.wav"
        audio.write_bytes(b"original recording")
        doc=p.load(profile)
        doc["tts_sources"]["甲"].update(reference=audio.name,reference_sha256=p.sha(audio))
        p.save(profile,doc,True)
        series.attach(self.root,series.prepare(profile))
        audio.write_bytes(b"altered recording")
        with self.assertRaisesRegex(ValueError,"定声"):
            self.turns()

    def test_whole_line_preview_and_out_of_range(self):
        self.locked()
        self.args.line=2
        no=tts.make(self.root,self.args)
        self.assertEqual([x["rows"] for x in no["turns"]],[[1,2]])
        self.assertEqual(no["models"],{"甲":api.FLASH})
        self.args.line=4
        with self.assertRaises(ValueError):
            tts.make(self.root,self.args)

    def test_old_duration_target_pending_blocks_duplicate(self):
        body=self.turns()[0]["body"]
        body["input"]["duration"]=.75
        p.save(self.root/"private/tts"/p.fingerprint(body)/"receipt.json",dict(state="unknown"))
        with patch.object(api,"fetch",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"原单"):
            tts.make(self.root,self.args)

    def test_seed_and_duration_by_model(self):
        for model in (api.FLASH,api.COSY):
            with self.assertRaisesRegex(ValueError,"duration"):
                api.build("正文","a","",1,model=model)
        self.assertEqual(api.build("正文","a","",1)["input"]["duration"],1)
        for value in (-1,True,65536,"23"):
            with self.assertRaises(ValueError):
                api.build("正文","a","",seed=value)
        with self.assertRaises(ValueError):
            api.build("正文","a","",model="other")

    def test_token_meter_and_price(self):
        lines=[b'data:{"usage":{"input_tokens":9},"output":{"audio":{"data":"'+base64.b64encode(self.sample)+b'"}}}',
               b'data:{"usage":{"output_tokens":30,"characters":12},"output":{"finish_reason":"stop"}}']
        _,info=api.decode(lines)
        self.assertEqual(api.amount(dict(info,model=api.FLASH)),tts.Decimal("0.0003735"))
        self.assertEqual(api.amount(dict(info,model=api.COSY)),tts.Decimal("0.00180"))
        self.assertIsNone(api.amount(dict(model=api.FLASH,characters=12)))
        self.assertIsNone(api.amount(dict(model="unpriced",characters=1)))

    def test_unmeasured_first_request_halts_batch(self):
        self.locked()
        self.args.synthesize=True
        self.args.max_cny="1"
        with patch("tts_mix.prepare",return_value={}),patch.object(api,"setting",return_value="test"),\
             patch.object(api,"synthesize",return_value=self.reply) as sends,self.assertRaisesRegex(ValueError,"计量"):
            tts.make(self.root,self.args)
        self.assertEqual(sends.call_count,1)
        self.assertEqual(tts.summary(self.root)["unpriced"],1)

    def test_both_models_cached_mux_and_report(self):
        self.locked()
        self.setup_media()
        self.args.max_cny="1"
        self.args.synthesize=True
        replies=[(self.sample[:10000],self.reply[1]),(self.sample,dict(self.reply[1],meter=dict(input_tokens=10,output_tokens=12)))]
        with patch.object(api,"setting",return_value="test"),patch.object(api,"synthesize",side_effect=replies) as sends:
            self.args.line=3
            trial=tts.make(self.root,self.args)
            self.assertNotIn(self.identity,str(trial))
            self.args.line=None
            report=tts.make(self.root,self.args)
        self.assertEqual(sends.call_count,2)
        self.assertEqual(report["technical"],"pass")
        self.assertEqual(report["new_requests"],1)
        self.assertEqual([r["tempo"] for r in report["alignment"]],[1,1])
        self.assertIn("gap_from_previous_dub_s",report["alignment"][1])
        self.assertNotIn(self.identity,(self.root/"edits/new/tts.json").read_text("utf8"))
        self.assertEqual(tts.summary(self.root)["unpriced"],0)
        self.assertEqual(tts.Decimal(tts.summary(self.root)["known_list_cny"]),tts.Decimal("0.001659"))

    def test_natural_never_timescales_overflow(self):
        with patch.object(mix,"pcm",return_value=np.ones((38000,2))*.1),patch.object(mix,"write",side_effect=AssertionError):
            tracks=[np.zeros((96000,2)) for _ in range(3)]
            with self.assertRaisesRegex(ValueError,"不自动变速"):
                mix.place(*tracks,self.turns()[0],None,None)

    def test_joined_utterances_never_restore_original_at_seam(self):
        old=np.ones((96000,2))*.1
        bed=np.ones_like(old)*.005
        voice=np.zeros_like(old)
        with patch.object(mix,"pcm",return_value=np.ones((12000,2))*.1):
            mix.place(old,bed,voice,self.turns()[0],None,None,joined_right=True)
            self.assertTrue(np.array_equal(old[43800:44000],bed[43800:44000]))


if __name__ == "__main__":
    unittest.main()
