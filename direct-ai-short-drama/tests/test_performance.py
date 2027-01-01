"""Local auditions, no network; fixtures are not acting judgements."""
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/"scripts"))
from project import init,load,save,sha
import performance as perf
import board,cut,dialogue,dialogue_qa,drama,slate,takes,compare_takes

A="等他低头，才敢偷偷笑出来。"
B="眼神先躲开，听见对方吸气才抬头。"


class Rehearsal(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r=Path(d.name)/"scene"
        init(self.r,"试镜","16:9")
        self.f=self.r/"plan.json"
        self.p=load(HOME/"references/sample-plan.json")
        self.p.update(route="wokey-direct",model=takes.MODEL,resolution="720p")
        self.p["shots"]=self.p["shots"][:1]
        self.s=self.p["shots"][0]
        save(self.f,self.p,True)
        offline=patch("http.client.HTTPSConnection",side_effect=AssertionError("offline"))
        offline.start()
        self.addCleanup(offline.stop)

    def test_alternatives_have_exact_prompts_and_no_orders(self):
        before=sha(self.f)
        out=perf.rehearse(self.r,"a","P01",[A,B])
        self.assertEqual(before,sha(self.f))
        self.assertFalse(takes.receipts(self.r))
        self.assertEqual(len(out["choices"]),2)
        for i,choice in enumerate(out["choices"],1):
            self.assertEqual(choice["sha256"],sha(Path(out["folder"])/f"play-{i:02d}.txt"))
            for line in self.s["lines"]:
                self.assertEqual(choice["text"].count(line["say"]),1)
        self.assertNotEqual(*[c["sha256"] for c in out["choices"]])
        chosen=perf.use_play(self.r,"a",2)
        self.assertEqual(chosen["direction"],B)
        self.assertEqual(chosen["prompt_sha256"],slate.audit(self.f)["shots"][0]["prompt_sha256"])
        board.build(self.r,"b")
        self.assertIn(B,(self.r/"boards/b/SCRIPT.md").read_text(encoding="utf8"))
        self.assertEqual(load(self.f)["shots"][0]["lines"],self.s["lines"])

    def test_authored_prompt_and_silent_response(self):
        self.s.update(final_prompt="不说话，看窗外。",lines=[])
        save(self.f,self.p,True)
        trial=perf.rehearse(self.r,"a","P01",[B])
        text=trial["choices"][0]["text"]
        self.assertEqual(text.count(B),1)
        self.assertTrue(text.endswith("不说话，看窗外。"))
        perf.use_play(self.r,"a",1)
        board.build(self.r,"b")
        self.assertIn(B,(self.r/"boards/b/SCRIPT.md").read_text(encoding="utf8"))
        self.assertNotIn("dialogue",slate.audit(self.f)["shots"][0])

    def test_identical_directions_blocked(self):
        with self.assertRaises(ValueError):
            perf.rehearse(self.r,"a","P01",[A," "+A])
        self.assertFalse((self.r/"reviews/a").exists())

    def test_no_placeholders_files_or_empty_directions(self):
        for bad in ["",None,"{{dialogue}}","./take.wav","file:///example","https://example.org","a\nb"]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                perf.rehearse(self.r,"a","P01",[bad])

    def test_stale_rehearsal_on_new_actor_or_words(self):
        perf.rehearse(self.r,"a","P01",[A,B])
        self.p["voice_notes"]={"狗":"少年声"}
        save(self.f,self.p,True)
        with self.assertRaises(ValueError):
            perf.use_play(self.r,"a",1)
        del self.p["voice_notes"]
        self.s["lines"][0]["say"]="改了。"
        save(self.f,self.p,True)
        with self.assertRaises(ValueError):
            perf.use_play(self.r,"a",1)

    def test_prompt_cannot_change_after_review(self):
        perf.rehearse(self.r,"a","P01",[A])
        save(self.r/"reviews/a/play-01.txt","改过了",True)
        with self.assertRaises(ValueError):
            perf.use_play(self.r,"a",1)
        self.assertNotIn("performance_note",load(self.f)["shots"][0])

    def test_busy_project_keeps_order(self):
        for stage in ["pending","unknown","retrieved","accepted"]:
            self.p["orders"]=[dict(shot="P01",state=stage,attempt="T01")]
            save(self.f,self.p,True)
            with self.assertRaises(ValueError):
                perf.rehearse(self.r,"a","P01",[A])

    def test_overlap_needs_different_voices_and_an_observation(self):
        plan=dialogue.plan(dict(self.s,performance_note=A))
        sheet=dialogue_qa.template(plan,sha(self.f),"T1")
        self.assertEqual(sheet["performance_note"],A)
        sheet.update(audio_only_checked=True,picture_checked=True)
        for i,b in enumerate(sheet["beats"]):
            b.update(start=i*.6,end=i*.6+1,heard=b["target"],acting="用停顿等对方",sync="张口与声音同步",
                     audio_ok=True,av_ok=True)
        def check():
            return dialogue_qa.evidence(self.f,plan,sheet,"T1")
        with patch.object(dialogue_qa,"samples",return_value=([.01]*96000,None)):
            with self.assertRaisesRegex(ValueError,"重叠"):check()
            sheet["beats"][1]["overlap"]="对方还在拖尾音，他已接话。"
            report=check()
            self.assertTrue(report["ready_for_review"])
            self.assertEqual(report["beats"][1]["gap_s"],-.4)
            self.assertTrue(all(b.get("mixed_voices") and "delta_st" not in b for b in report["beats"]))
            plan["beats"][1]["speaker"]=plan["beats"][0]["speaker"]
            sheet["beats"][1]["speaker"]=plan["beats"][0]["speaker"]
            sheet["plan_sha256"]=dialogue_qa.fingerprint(plan)
            with self.assertRaisesRegex(ValueError,"重叠"):check()

    def test_old_project_has_no_new_requirements(self):
        self.assertIsNone(perf.contract(self.r,self.p,self.s))
        self.assertNotIn("performance_note",dialogue.plan(self.s))
        self.assertNotIn("表演提示，不念出",slate.audit(self.f)["shots"][0]["send_prompt"])

    @staticmethod
    def generate(*args):
        from local_media import binary
        subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-n",*args],check=True,timeout=40)

    def fixture(self):
        self.generate("-f","lavfi","-i","color=c=green:s=320x180","-frames:v","1",self.r/"stills/a.png")
        drama.approve(self.r,"P01","stills/a.png",sha(self.r/"stills/a.png"),"测试图","测试夹具",None)
        perf.rehearse(self.r,"read","P01",[A,B])
        perf.use_play(self.r,"read",1)

    def fake_take(self,n,budget="0.04"):
        r=self.r
        req=takes.prepare(r,"P01")[-1]
        num="T"+str(n)
        price=dict(seconds=6,ratio="16:9",usd="0.02")
        with patch("preflight.before_charge"),patch.object(takes,"price",return_value=price),\
             patch.object(takes,"funds"),patch.object(takes,"call",side_effect=[[],{"id":"offline"+num}]):
            takes.submit(r,"P01",num,req,budget)
        private,_,movie=takes.paths(r,num)
        self.generate("-f","lavfi","-i","testsrc2=size=320x180:rate=24:duration=2","-f","lavfi","-i",
                      f"sine=frequency={n*220}:sample_rate=48000:duration=2",
                      "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",movie)
        j=load(private)
        j.update(sha256=sha(movie),state="retrieved",file="takes/"+movie.name,usd="0.02",has_audio=True)
        takes.sync(r,j)
        sheet=dialogue_qa.template(j["voice_plan"],j["sha256"],num)
        sheet.update(audio_only_checked=True,picture_checked=True)
        for i,b in enumerate(sheet["beats"]):
            b.update(start=i+.05,end=i+.75,heard=b["target"],acting="离线测试观察",sync="测试夹具",
                     audio_ok=True,av_ok=True)
        return j,save(r/(num+".json"),sheet)

    def test_preserve_and_choose_first_then_check_final_cut(self):
        r=self.r
        self.fixture()
        first,f1=self.fake_take(1)
        with self.assertRaises(ValueError):
            takes.review(r,"T1","accepted","未经试映",first["sha256"],f1)
        with self.assertRaises(ValueError):
            takes.review(r,"T1","shortlisted","漏听审",first["sha256"])
        takes.review(r,"T1","shortlisted","保留眼神",first["sha256"],f1)
        self.assertNotEqual(slate.audit(self.f)["shots"][0]["result"],"reuse")
        with self.assertRaises(ValueError):
            takes.prepare(r,"P01")
        perf.use_play(r,"read",2)
        with self.assertRaisesRegex(ValueError,"总上限"):
            self.fake_take(2,"0.03")
        second,f2=self.fake_take(2)
        takes.review(r,"T2","shortlisted","保留反应",second["sha256"],f2)
        self.assertEqual(slate.audit(self.f)["settled_known"],"0.04")
        perf.screen(r,"pair",attempts=["T1","T2"])
        for item in load(r/"reviews/pair/measurements.json"):
            self.assertEqual(len(item["cues"]),2)
            self.assertIn(item["direction"],(A,B))
        self.assertEqual(drama.summarize(r)["shortlisted"],{"T1":"P01","T2":"P01"})
        with self.assertRaises(ValueError):
            perf.mark(r,"pair","keep","多条未选")
        perf.mark(r,"pair","keep","先看他放松才移开目光","T1")
        with self.assertRaises(ValueError):
            takes.review(r,"T2","accepted","选择不符",second["sha256"],screen="pair")
        takes.review(r,"T1","accepted","选第一种",first["sha256"],screen="pair")
        self.assertEqual(load(self.f)["shots"][0]["performance_note"],A)
        self.assertEqual(slate.audit(self.f)["shots"][0]["result"],"reuse")
        with self.assertRaises(ValueError):
            takes.review(r,"T2","accepted","不能重复选择",second["sha256"],screen="pair")
        edl=save(r/"edit.json",dict(width=320,height=180,fps=24,clips=[
            {"id":"P01","in":0,"out":20},{"id":"P01","in":24,"out":47}]))
        cut.build(r,"v",edl)
        movie="edits/v/film.mp4"
        with self.assertRaises(ValueError):
            cut.deliver(r,"v","send",movie,"未试映")
        with self.assertRaises(ValueError):
            cut.deliver(r,"v","send",movie,"试映不是成片",screen="pair")
        perf.screen(r,"final",edit="v",video=movie)
        export=load(r/"reviews/final/measurements.json")[0]
        self.assertAlmostEqual(export["cues"][0]["at"],20/24)
        perf.mark(r,"final","keep","测试夹具的两段衔接经过复核")
        cut.deliver(r,"v","send",movie,"测试交付",screen="final")
        self.assertEqual(sha(r/movie),sha(r/"delivery/send/film.mp4"))
        self.assertIn("performance.json",load(r/"delivery/send/sha256.json"))
        self.assertNotIn("target",load(r/"delivery/send/performance.json"))
        with (r/movie).open("ab") as f:f.write(b"x")
        with self.assertRaises(ValueError):
            perf.read_decision(r,"final")

    def test_whole_playback_reads_to_eof_but_explicit_windows_stay_strict(self):
        movie=self.r/"inputs/cut.mp4"
        self.generate("-f","lavfi","-i","testsrc2=size=320x180:rate=24:duration=2",
                      "-f","lavfi","-i","sine=sample_rate=48000:duration=2",
                      "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",movie)
        short=[.02]*(96000-16)
        with patch.object(compare_takes,"samples",return_value=(short,None)) as get:
            perf.screen(self.r,"all",parts=[[str(movie)]])
            get.assert_called_once_with(movie,analyze=False)
            info=load(self.r/"reviews/all/measurements.json")[0]
            self.assertEqual(len(short),round(info["decoded_audio_s"]*48000))
            with self.assertRaisesRegex(ValueError,"音轨短于选段"):
                perf.screen(self.r,"explicit",parts=[[str(movie),0,2]])
        with self.assertRaisesRegex(ValueError,"超过"):
            perf.screen(self.r,"outside",parts=[[str(movie),0,3]])

    def test_reference_only_never_approves_and_stays_private(self):
        movie=self.r/"inputs/local-name.mp4"
        self.generate("-f","lavfi","-i","testsrc2=size=320x180:rate=24:duration=1","-c:v","libx264",movie)
        perf.screen(self.r,"source",parts=[[str(movie),0,.8]])
        with self.assertRaises(ValueError):
            perf.mark(self.r,"source","keep","参考不是新片")
        with self.assertRaises(ValueError):
            perf.mark(self.r,"source","study","OK")
        perf.mark(self.r,"source","study","私有档案仅供本地参考")
        out=perf.rehearse(self.r,"a","P01",[B],"source")
        self.assertNotIn("local-name",out["choices"][0]["text"])
        self.assertNotIn("私有档案",out["choices"][0]["text"])
        save(self.r/"reviews/source/01.mp4","错误版本",True)
        with self.assertRaises(ValueError):perf.use_play(self.r,"a",1)

    def test_later_rejection_blocks_earlier_selection(self):
        self.fixture()
        r=self.r
        a,f=self.fake_take(1)
        perf.screen(r,"take",attempts=["T1"])
        perf.mark(r,"take","keep","这句在犹豫之后才说出口")
        takes.review(r,"T1","accepted","采用",a["sha256"],f,screen="take")
        perf.screen(r,"recheck",attempts=["T1"])
        perf.mark(r,"recheck","revise","重听发现开口太早了")
        self.assertEqual(slate.audit(self.f)["shots"][0]["result"],"resolve")
        with self.assertRaises(ValueError):
            takes.review(r,"T1","shortlisted","重选",a["sha256"],screen="take")
        takes.review(r,"T1","shortlisted","保留旧稿另试",a["sha256"],screen="recheck")
        self.assertNotIn("use_attempt",load(self.f)["shots"][0])
        perf.use_play(r,"read",2)
        self.assertEqual(slate.audit(self.f)["settled_known"],"0.02")
        self.assertEqual(slate.audit(self.f)["shots"][0]["result"],"candidate")

    def test_stale_script_or_image_blocks_candidate(self):
        self.fixture()
        a,f=self.fake_take(1)
        p=load(self.f)
        p["shots"][0]["action"]="换动作"
        save(self.f,p,True)
        with self.assertRaises(ValueError):
            takes.review(self.r,"T1","shortlisted","人物动作不符",a["sha256"],f)

if __name__=="__main__":
    unittest.main()
