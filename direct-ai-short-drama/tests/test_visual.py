"""Black-box picture review tests with tiny locally generated test signals. No network."""
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import anchors, board, cut, drama, performance, slate, source, takes, visual
from project import HOME, init, load, read, save, sha
from local_media import run


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.film = root/"raw.mp4"
        run("ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=24:duration=2",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=2",
            "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-n",cls.film)
        for i in range(3):
            run("ffmpeg","-v","error","-i",cls.film,"-vf",f"select=eq(n\\,{i*5})",
                "-frames:v","1","-n",root/f"f{i}.png")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.r = Path(temp.name)/"布料"
        init(self.r,"暗纹","16:9")
        for i,key in enumerate(["inputs/样本 #1.png","stills/a.png","stills/b.png"]):
            shutil.copyfile(self.film.parent/f"f{i}.png",self.r/key)
        p=load(HOME/"references/sample-plan.json")
        self.note="布料表面能看出交错的经纬，翻面时允许出现内衬。"
        p.update(model=takes.MODEL,route="wokey-direct",resolution="720p",title="暗纹",
                 look="明亮的窗边",continuity="保持铜扣方向",cast={},sound="布料窸窣声",
                 throughline="打开盒盖，查看布面。",visual_note=self.note,
                 references=[dict(role="样布 <tag>",image="inputs/样本 #1.png")])
        for s in p["shots"]:
            s.update(label="暗纹",people=[],lines=[],start="样布在木盒里",action="样布被翻起",
                     end="露出内衬",camera="固定近景",final_prompt="缓缓翻转样布。")
        p["shots"][1].update(after="P01",final_prompt="将样布放回木盒。")
        self.plan=self.r/"plan.json"
        save(self.plan,p,True)

    def sheet(self,v,**kwargs):
        opts=dict(version=v,shot=None,image=None,take=None,video=None,edit=None,join=None,frame=None,at=None)
        opts.update(kwargs)
        return visual.make(self.r,SimpleNamespace(**opts))

    def front(self,v="a",decision="keep"):
        self.sheet(v,shot="P01",image="stills/a.png")
        return visual.mark(self.r,v,decision,"测试信号首帧与输入版本相同")

    def approve(self,version="a"):
        return drama.approve(self.r,"P01","stills/a.png",sha(self.r/"stills/a.png"),"首帧测试","测试信号",None,version)

    def ready(self):
        self.front()
        self.approve()
        _,row,fields,_,req=takes.prepare(self.r,"P01")
        shutil.copyfile(self.film,self.r/"takes/T01.mp4")
        job=dict(attempt="T01",shot="P01",state="retrieved",file="takes/T01.mp4",sha256=sha(self.film),
                 has_audio=True,request=req,fingerprint=row["fingerprint"],image_sha256=row["image_sha256"],
                 visual_input=row["visual_input"],voice_plan=None,usd="0")
        takes.sync(self.r,job)
        return job

    def accept(self,use=None):
        self.ready()
        self.sheet("t",take="T01",at=[2,23,35])
        visual.mark(self.r,"t","keep","测试信号区间已核",use)
        return takes.review(self.r,"T01","accepted","测试回片",sha(self.film),look="t")

    def link(self,n=23):
        source.take_frame(self.film,n,self.r/"stills/link.png")
        return dict(shot="P02",frame=n,image="stills/link.png")

    def row(self,i=0):
        return slate.audit(self.plan)["shots"][i]

    def test_ref_binds_inputs_without_extra_review(self):
        self.approve(None)
        self.assertEqual(self.row()["result"],"candidate")
        self.assertNotIn("visual_review",load(self.plan)["shots"][0])
        self.front("bad","drift")
        with self.assertRaisesRegex(ValueError,"偏离"):
            self.approve(None)

    def test_previously_approved_cannot_override_drift(self):
        self.front()
        self.approve()
        self.front("new","drift")
        with self.assertRaisesRegex(ValueError,"偏离"):
            takes.prepare(self.r,"P01")
        with self.assertRaisesRegex(ValueError,"偏离"):
            self.approve("new")

    def test_note_reaches_scene_first_frame_and_final_request(self):
        board.build(self.r,"b")
        folder=self.r/"boards/b"
        for name in ("SCRIPT.md","SCENE_PLAN.md","tasks.json"):
            self.assertIn(self.note,read(folder/name))
        self.front()
        self.approve()
        _,row,fields,_,_=takes.prepare(self.r,"P01")
        self.assertEqual(fields["prompt"].count(self.note),1)
        self.assertEqual(row["send_prompt"],fields["prompt"])
        self.assertNotIn("样本 #1",fields["prompt"])
        self.assertIn("缓缓翻转",fields["prompt"])
        self.assertEqual(board.authorship(load(self.plan)),load(folder/"tasks.json")["author_sha256"])

    def test_local_note_changes_target_shot(self):
        p=load(self.plan)
        p["shots"][0]["visual_note"]="露出内衬时，允许亮度自然改变。"
        save(self.plan,p,True)
        self.assertIn("允许亮度",self.row()["send_prompt"])
        self.assertIn(self.note,self.row(1)["send_prompt"])
        p["shots"][0]["visual_note"]="https://example.invalid/image.png"
        with self.assertRaisesRegex(ValueError,"画面意图"):
            visual.direction(p,p["shots"][0])

    def test_reference_replacement_blocks_send(self):
        self.front()
        self.approve()
        shutil.copyfile(self.r/"stills/b.png",self.r/"inputs/样本 #1.png")
        with self.assertRaisesRegex(ValueError,"原始依据"):
            takes.prepare(self.r,"P01")

    def test_changed_context_blocks_old_decision(self):
        self.front()
        p=load(self.plan)
        p["shots"][0]["action"]="盒子滑落，铜扣弹开"
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"对象已改变"):
            self.approve()

    def test_review_page_files_and_escaping(self):
        self.sheet("a",shot="P01",image="stills/a.png")
        page=self.r/"reviews/a/index.html"
        self.assertIn("&lt;tag&gt;",read(page))
        self.assertIn("%231.png",read(page))
        page.write_text("changed",encoding="utf8")
        with self.assertRaisesRegex(ValueError,"已改变"):
            visual.mark(self.r,"a","keep","未检测到图像变化")

    def test_take_requires_matching_review(self):
        job=self.ready()
        with self.assertRaises(ValueError):
            takes.review(self.r,"T01","accepted","验收",job["sha256"],look="a")
        self.assertEqual(load(self.plan)["orders"][0]["state"],"retrieved")
        self.assertEqual(takes.review(self.r,"T01","rejected","画面有误",job["sha256"])["state"],"rejected")

    def test_incomplete_segment_review(self):
        self.ready()
        report=self.sheet("t",take="T01",at=[6])
        self.assertEqual(report["frames"],[0,6,24,47])
        with self.assertRaisesRegex(ValueError,"出帧不含"):
            visual.mark(self.r,"t","keep","仅前半段",[6,24])
        with self.assertRaisesRegex(ValueError,"出帧不含"):
            visual.mark(self.r,"t","drift","停用所有帧",[6,25])

    def test_cannot_widen_approved_span(self):
        self.accept([2,24])
        p=load(self.plan)
        p["orders"][0]["visual_review"]["use"]=[0,48]
        save(self.plan,p,True)
        self.assertEqual(self.row()["result"],"resolve")

    def test_handoff_limit_exclusive(self):
        self.accept([2,24])
        with self.assertRaisesRegex(ValueError,"超出看画"):
            self.sheet("join",**self.link(24))

    def test_real_handoff_and_scene_start(self):
        self.accept([2,24])
        self.sheet("join",**self.link())
        d=load(self.r/"reviews/join/visual.json")["data"]
        self.assertEqual([a["file"] for a in d["refs"]],["inputs/样本 #1.png","stills/a.png"])
        visual.mark(self.r,"join","keep","真实接点与原始信号同版")
        f="stills/link.png"
        with self.assertRaisesRegex(ValueError,"anchor"):
            drama.approve(self.r,"P02",f,sha(self.r/f),"真实抽帧","FFmpeg",23,"join")
        self.assertEqual(self.row(1)["result"],"resolve")

    def clean_join(self,guide=False):
        task=anchors.prepare(self.r,"P02",23,"fresh",join=self.link()["image"],guide=guide)
        shutil.copyfile(self.r/"stills/b.png",task["destination"])
        return task["verify"]

    def test_rebuilt_start_separates_action_from_new_image(self):
        self.accept()
        opts=self.clean_join()
        self.sheet("join",**opts)
        visual.mark(self.r,"join","keep","动作来源可追溯，首图另有来源")
        drama.approve(self.r,"P02",opts["image"],sha(self.r/opts["image"]),"换图测试","重建测试信号",23,"join")
        row=self.row(1)
        self.assertEqual(row["result"],"candidate",row["hold"])
        self.assertEqual(row["image_sha256"],sha(self.r/"stills/b.png"))
        shutil.copyfile(self.r/"stills/a.png",self.r/"stills/link.png")
        self.assertEqual(self.row(1)["result"],"resolve")

    def test_cannot_relabel_or_swap_real_frame(self):
        self.accept()
        opts=self.link()
        with self.assertRaisesRegex(ValueError,"上游实帧"):
            self.sheet("notreal",**dict(opts,frame=22))
        with self.assertRaisesRegex(ValueError,"重建图"):
            self.sheet("same",**dict(opts,join=opts["image"]))

    def edl(self,start,stop):
        data=dict(fps=24,width=320,height=180,clips=[{"id":"P01","in":start,"out":stop}])
        return save(self.r/"edl.json",data)

    def test_cut_enforces_interval(self):
        self.accept([2,36])
        with self.assertRaisesRegex(ValueError,"超出看画"):
            cut.build(self.r,"cut1",self.edl(2,37))

    def test_cut_to_final_with_real_decode(self):
        self.accept([2,36])
        res=cut.build(self.r,"m",self.edl(2,36))
        self.assertEqual(res["technical"],"pass")
        file="edits/m/film.mp4"
        cut.deliver(self.r,"m","plain",file,"本地测试")
        self.assertFalse((self.r/"delivery/plain/visual.json").exists())
        self.sheet("export",edit="m",video=file,at=[9])
        doc=load(self.r/"reviews/export/visual.json")
        pairs=visual.panels(doc["data"],[9])
        self.assertEqual([a["frame"] for a in pairs[0][2] if "frame" in a],[11,9])
        visual.mark(self.r,"export","keep","实际成片与测试信号接点对应")
        cut.deliver(self.r,"m","ok",file,"已核",look="export")
        self.assertEqual(sha(self.r/"delivery/ok/film.mp4"),sha(self.r/file))
        self.assertEqual(load(self.r/"delivery/ok/visual.json")["version"],"export")
        timeline=self.r/"edits/m/timeline.json"
        d=load(timeline)
        d["cuts"][0]["source_in"]=3
        save(timeline,d,True)
        with self.assertRaisesRegex(ValueError,"对象已改变"):
            cut.deliver(self.r,"m","stale",file,"换剪点",look="export")
        shutil.copyfile(self.film,self.r/file)
        with self.assertRaisesRegex(ValueError,"已改变"):
            visual.read_sheet(self.r,"export")

    def test_no_reference_no_chain_remains_lightweight(self):
        p=load(self.plan)
        p["references"]=[]
        del p["visual_note"]
        p["shots"]=p["shots"][:1]
        save(self.plan,p,True)
        self.approve(None)
        self.assertEqual(self.row()["result"],"candidate")

    def test_first_frame_alone_anchors_reference_free_chain(self):
        p=load(self.plan)
        p["references"]=[]
        del p["visual_note"]
        save(self.plan,p,True)
        self.accept()
        self.sheet("join",**self.link())
        self.assertEqual(load(self.r/"reviews/join/visual.json")["data"]["refs"][0]["file"],"stills/a.png")

    def test_stale_take_cannot_enter_film(self):
        self.accept()
        shutil.copyfile(self.r/"stills/b.png",self.r/"stills/a.png")
        self.assertEqual(self.row()["result"],"resolve")

    def test_incorrect_frame_range(self):
        self.ready()
        with self.assertRaisesRegex(ValueError,"抽帧范围"):
            self.sheet("outside",take="T01",at=[48])

    def test_rebuild_is_local_and_distinguishes_roles(self):
        self.accept()
        opts=self.link()
        self.sheet("bad",**opts)
        visual.mark(self.r,"bad","drift","翻转时布面纹理糊在一起")
        task=visual.rebuild(self.r,"bad","newStill")
        params=task["input"]
        self.assertIn(self.note,params["prompt"])
        self.assertIn("糊在一起",params["prompt"])
        self.assertNotIn("仅用于衔接",params["prompt"])
        self.assertEqual([Path(f).name for f in params["referenced_image_paths"]],["样本 #1.png","a.png"])
        self.assertFalse(Path(task["destination"]).exists())
        self.assertEqual(task["verify"]["join"],opts["image"])
        self.assertEqual(task["verify"]["frame"],23)
        self.assertFalse(task["pending_or_kept"])
        with self.assertRaisesRegex(ValueError,"文件名"):
            visual.rebuild(self.r,"bad","a")
        shutil.copyfile(self.r/"stills/b.png",task["destination"])
        self.sheet("new",**task["verify"])
        self.assertTrue(load(self.r/"reviews/new/visual.json")["data"]["rebuilt"])

    def test_rebuild_refuses_pass_or_stale_intent(self):
        self.front()
        with self.assertRaisesRegex(ValueError,"偏离"):
            visual.rebuild(self.r,"a","new")
        self.front("bad","drift")
        p=load(self.plan)
        p["visual_note"]="偏光镜下才出现的纹理"
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"依据已变"):
            visual.rebuild(self.r,"bad","new")

    def test_changed_handoff_review_stops_later_submission(self):
        self.accept()
        opts=self.clean_join()
        self.sheet("first",**opts)
        visual.mark(self.r,"first","keep","静帧取景正常")
        drama.approve(self.r,"P02",opts["image"],sha(self.r/opts["image"]),"手势清晰","抽帧",23,"first")
        self.assertEqual(self.row(1)["result"],"candidate")
        self.sheet("later",**opts)
        visual.mark(self.r,"later","drift","回放后发现物件在手中变形")
        with self.assertRaisesRegex(ValueError,"偏离"):
            takes.prepare(self.r,"P02")


    def test_continuation_uses_originals_without_a_review_or_motion_image(self):
        job=self.ready()
        takes.review(self.r,"T01","accepted","原声动作可用",job["sha256"])
        task=anchors.prepare(self.r,"P02",23,"fresh",layout="左手压住右下角。")
        self.assertEqual([Path(i).name for i in task["input"]["referenced_image_paths"]],["样本 #1.png","a.png"])
        self.assertIn("左手压住右下角",task["input"]["prompt"])
        self.assertNotIn(str(self.r),task["input"]["prompt"])
        shutil.copyfile(self.r/"stills/b.png",task["destination"])
        f=task["verify"]["image"]
        drama.approve(self.r,"P02",f,sha(self.r/f),"捏住衣角","测试信号",23)
        _,_,fields,image,_=takes.prepare(self.r,"P02")
        self.assertEqual(image,(self.r/f).read_bytes())
        self.assertIn("接触",fields["prompt"])
        self.assertIn(self.note,fields["prompt"])
        self.assertNotIn("visual_review",load(self.plan)["shots"][1])

    def test_input_binding_is_not_a_script_change(self):
        p=load(self.plan)
        first=p["shots"][0]
        before=board.authorship(p),performance.scope(self.r,p,first)
        self.approve(None)
        p=load(self.plan)
        self.assertIn("input_record",p["shots"][0])
        self.assertEqual(before,(board.authorship(p),performance.scope(self.r,p,p["shots"][0])))

    def test_new_shot_inherits_only_the_scene_start(self):
        self.accept()
        opts=self.clean_join()
        f=opts["image"]
        drama.approve(self.r,"P02",f,sha(self.r/f),"手势","测试",23)
        p=load(self.plan)
        p["shots"].append(dict(p["shots"][0],id="P03",after="P02"))
        refs=visual.context(self.r,p,p["shots"][2])["refs"]
        self.assertEqual([x["file"] for x in refs],["inputs/样本 #1.png","stills/a.png"])

    def test_precise_pose_is_opt_in_and_always_last(self):
        self.accept()
        task=anchors.prepare(self.r,"P02",23,"new",guide=True)
        self.assertEqual([Path(i).name for i in task["input"]["referenced_image_paths"]],["样本 #1.png","a.png","new-pose.png"])
        self.assertIn("仅用于衔接",task["input"]["prompt"])

    def test_refuse_same_pixels_with_different_compression(self):
        self.accept()
        task=anchors.prepare(self.r,"P02",23,"copy")
        pose=self.r/task["verify"]["join"]
        run("ffmpeg","-v","error","-i",pose,"-compression_level","0","-frames:v","1",task["destination"])
        self.assertNotEqual(sha(pose),sha(task["destination"]))
        with self.assertRaisesRegex(ValueError,"重新编码"):
            drama.approve(self.r,"P02",task["verify"]["image"],sha(task["destination"]),"抽帧","转码",23)

    def test_refuse_unchanged_scene_image(self):
        self.accept()
        task=anchors.prepare(self.r,"P02",23,"copy")
        shutil.copyfile(self.r/"stills/a.png",task["destination"])
        with self.assertRaisesRegex(ValueError,"外观参考"):
            self.sheet("dup",**task["verify"])

    def test_cannot_promote_pose_to_original(self):
        self.accept()
        link=self.link()
        plan=load(self.plan)
        plan["references"][0]["image"]=link["image"]
        save(self.plan,plan,True)
        with self.assertRaisesRegex(ValueError,"独立外观"):
            anchors.prepare(self.r,"P02",23,"new",join=link["image"])

    def test_old_approved_direct_frame_cannot_start_new_order(self):
        from unittest.mock import patch
        self.accept()
        opts=self.link()
        self.sheet("old",**opts)
        proof=visual.mark(self.r,"old","keep","旧版已核")
        p=load(self.plan)
        p["shots"][1].update(image=opts["image"],visual_review=proof,checked="已核",
            approved_sha256=sha(self.r/opts["image"]),from_take_sha256=sha(self.film),handoff="f23")
        save(self.plan,p,True)
        self.assertTrue(visual.input_id(self.r,p,p["shots"][1]))  # old receipts readable
        with patch.object(takes,"call",side_effect=AssertionError("contacted provider")) as net:
            with self.assertRaisesRegex(ValueError,"anchor"):
                takes.submit(self.r,"P02","T02","old","5")
            net.assert_not_called()
        self.assertEqual(len(load(self.plan)["orders"]),1)

    def test_revalidate_recipe_before_sending(self):
        self.accept()
        opts=self.clean_join()
        f=opts["image"]
        drama.approve(self.r,"P02",f,sha(self.r/f),"手势","测试",23)
        rec=anchors.manifest(self.r,f)
        a=load(rec)
        a["prompt"]="改为使用其他参考"
        save(rec,a,True)
        with self.assertRaisesRegex(ValueError,"生成要求"):
            takes.prepare(self.r,"P02")
        rec.unlink()
        with self.assertRaisesRegex(ValueError,"anchor"):
            takes.prepare(self.r,"P02")

    def test_prepare_obeys_approved_range_and_refuses_overwrite(self):
        self.accept([2,24])
        with self.assertRaisesRegex(ValueError,"区间"):
            anchors.prepare(self.r,"P02",24,"new")
        anchors.prepare(self.r,"P02",23,"new")
        with self.assertRaisesRegex(ValueError,"文件名"):
            anchors.prepare(self.r,"P02",23,"new")
        with self.assertRaisesRegex(ValueError,"只对"):
            anchors.prepare(self.r,"P01",23,"another")

    def test_unsettled_is_blocked_even_before_image_brief(self):
        self.accept()
        p=load(self.plan)
        p["orders"].append(dict(shot="P02",state="pending"))
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"未决"):
            anchors.prepare(self.r,"P02",23,"new")



    def test_view_intersection_uses_visible_part_of_actual_join(self):
        pose={"origin":{"file":"stills/a.png"}}
        result=anchors.compose(self.r,pose,"16:9",[80,0,160,90],[
            ["扣子",120,9,40,9],["盒沿",70,18,20,9],["台面",80,90,160,45]])
        self.assertEqual(result["size"],[320,180])
        self.assertIn("扣子横向25.0%至50.0%、纵向10.0%至20.0%",result["opening"])
        self.assertIn("盒沿仅露出部分横向0.0%至6.2%",result["opening"])
        self.assertIn("台面在画外",result["opening"])

    def test_view_allows_portrait_and_unchanged_frame(self):
        pose={"origin":{"file":"stills/a.png"}}
        t=anchors.compose(self.r,pose,"9:16",[80,0,90,160],[["瓶子",125,80,45,80]])
        self.assertIn("横向50.0%至100.0%、纵向50.0%至100.0%",t["opening"])
        self.assertEqual(anchors.compose(self.r,pose,"16:9",marks=[["物件","0","0","11","20"]])["window"],[0,0,320,180])
        self.assertEqual(anchors.compose(self.r,pose,"16:9"),{})

    def test_invalid_window_and_bad_marks_do_not_become_a_still_task(self):
        pose={"origin":{"file":"stills/a.png"}}
        for window in ([-1,0,160,90],[0,0,320,100],[0,0,320,0],[2,3,320,180],[0,0,20],[False,0,320,180]):
            with self.subTest(window=window),self.assertRaises(ValueError):
                anchors.compose(self.r,pose,"16:9",window)
        for marks in ([["a",0,0,0,30]],[["a",0,0,1,1]]*2,[["https://bad",1,1,1,1]],
                      [["a",0,0,400,12]],[["a",0,0,12.5,12]],[["x",0,0,12]]):
            with self.subTest(marks=marks),self.assertRaises(ValueError):
                anchors.compose(self.r,pose,"16:9",marks=marks)

    def test_local_setting_replaces_scene_in_still_board_and_custom_send(self):
        p=load(self.plan)
        p["shots"][0]["look"]="暗色工作台，散射光"
        save(self.plan,p,True)
        board.build(self.r,"b")
        task=load(self.r/"boards/b/tasks.json")["work"][0]["image_task"]
        for body in (read(self.r/"boards/b/SCRIPT.md"),read(self.r/"boards/b/SCENE_PLAN.md"),
                     task["prompt"],self.row()["send_prompt"]):
            self.assertNotIn(p["look"],body)
            self.assertIn("暗色工作台",body)
        self.assertIn("固定近景",self.row()["send_prompt"])
        self.approve(None)
        p=load(self.plan)
        p["shots"][0]["final_prompt"]+="\n"+p["look"]
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"统一取景"):
            takes.prepare(self.r,"P01")

    def test_old_setting_held_before_still_but_spoken_words_remain(self):
        self.accept()
        p=load(self.plan)
        shot=p["shots"][1]
        shot.update(look="室外摊前，傍晚",final_prompt=p["look"]+"\n切到室外。")
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"先统一取景"):
            anchors.prepare(self.r,"P02",23,"stale")
        self.assertFalse((self.r/"stills/stale-pose.png").exists())
        self.assertFalse(visual.superseded(p,shot,"她在想念「"+p["look"]+"」。"))
        shot["final_prompt"]="手放下。"
        p["shots"][0].update(look="窗外树下",still=p["look"])
        p["orders"]=[]
        for k in ("image","approved_sha256","visual_review","input_record"):
            p["shots"][0].pop(k,None)
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"统一取景"):
            board.build(self.r,"old")

    def test_no_guide_window_uses_new_scale_and_no_old_coordinate_origin(self):
        self.accept()
        task=anchors.prepare(self.r,"P02",23,"window",window=[16,9,160,90])
        self.assertIn("约放大2.00倍",task["input"]["prompt"])
        self.assertNotIn("取原画横向",task["input"]["prompt"])
        self.assertNotIn("window-pose.png"," ".join(task["input"]["referenced_image_paths"]))

    def test_local_view_binds_unlinked_still_even_without_visual_review(self):
        p=load(self.plan)
        p["shots"]=p["shots"][:1]
        p.update(references=[],visual_note="")
        p["shots"][0].update(look="自然光木台")
        save(self.plan,p,True)
        self.approve(None)
        self.assertEqual(self.row()["result"],"candidate")
        p=load(self.plan)
        p["shots"][0]["camera"]="从侧面接近"
        save(self.plan,p,True)
        self.assertEqual(self.row()["result"],"resolve")

    def test_projection_reaches_final_request_without_pose_and_binds_approval(self):
        self.accept()
        p=load(self.plan)
        p["shots"][1]["look"]="保留原木纹，平视"
        save(self.plan,p,True)
        task=anchors.prepare(self.r,"P02",23,"boxed",layout="左手刚要翻面",window=[80,0,160,90],
                             marks=[["盒子",0,120,40,50],["袖口",100,10,10,10]])
        body=task["input"]["prompt"]
        self.assertNotIn(p["look"],body)
        self.assertIn(self.note,body)
        self.assertIn("保留原木纹",body)
        self.assertNotIn("boxed-pose.png"," ".join(task["input"]["referenced_image_paths"]))
        self.assertIn("盒子在画外",body)
        self.assertIn("袖口横向12.5%",body)
        shutil.copyfile(self.r/"stills/b.png",task["destination"])
        f=task["verify"]["image"]
        drama.approve(self.r,"P02",f,sha(self.r/f),"用本地信号代替独立首图","测试信号",23)
        _,row,fields,_,_=takes.prepare(self.r,"P02")
        self.assertIn(row["opening"],body)
        self.assertEqual(fields["prompt"].count(row["opening"]),1)
        self.assertIn("固定近景",fields["prompt"])
        path=self.r/task["record"]
        info=load(path)
        info["framing"]["marks"][1][1]+=1
        save(path,info,True)
        with self.assertRaisesRegex(ValueError,"位置已变"):
            takes.prepare(self.r,"P02")

    def test_rebuild_preserves_local_layout_and_spatial_input(self):
        self.accept()
        t=anchors.prepare(self.r,"P02",23,"boxed",layout="左手停在袖边",guide=True,
                          window=[80,0,160,90],marks=[["扣子",90,30,20,20]])
        shutil.copyfile(self.r/"stills/b.png",t["destination"])
        self.sheet("bad",**t["verify"])
        visual.mark(self.r,"bad","drift","手指盖住了扣子")
        task=visual.rebuild(self.r,"bad","again")
        for k in ("framing","layout","guide"):
            self.assertEqual(load(self.r/t["record"])[k],load(self.r/task["record"])[k])
        self.assertIn("左手停在袖边",task["input"]["prompt"])
        self.assertIn("手指盖住了扣子",task["input"]["prompt"])

    def test_legacy_manifest_is_still_usable(self):
        self.accept()
        task=anchors.prepare(self.r,"P02",23,"past")
        path=self.r/task["record"]
        rec=load(path)
        p=load(self.plan)
        shot=p["shots"][1]
        pose=visual.candidate(self.r,p,shot,rec["pose"],23)
        rec.pop("framing")
        rec.update(schema=1,prompt=anchors._recipe(p,shot,pose,rec["layout"],False,None))
        save(path,rec,True)
        shutil.copyfile(self.r/"stills/b.png",task["destination"])
        f=task["verify"]["image"]
        drama.approve(self.r,"P02",f,sha(self.r/f),"历史任务未改图","本地样本",23)
        self.assertEqual(self.row(1)["result"],"candidate")


    def series_setup(self):
        import series
        f=self.r/"inputs/样本 #1.png"
        ref=self.r.parent/"profile.json"
        shape="织带的原始宽度和细密斜纹。"
        save(ref,dict(appearance_notes={"甲":shape,"乙":"手绘波纹"},
                      portraits={"甲":[dict(file=str(f),sha256=sha(f),crop=[10,12,80,100])],
                                 "乙":[dict(file=str(f),sha256=sha(f),crop=[100,12,80,100])]}))
        series.attach(self.r,series.prepare(ref,True))
        plan=load(self.plan)
        plan["cast"]={"甲":"织带","乙":"围巾"}
        for s in plan["shots"]:
            s.update(people=["甲","乙"],visible=["甲"])
        save(self.plan,plan,True)
        return shape,ref

    def test_views_and_shape_precede_style(self):
        import still
        shape,_=self.series_setup()
        board.build(self.r,"draft")
        result=still.task(self.r,"draft","P01")["input"]
        f,=result["referenced_image_paths"]
        self.assertEqual(Path(f).parent.name,"series")
        self.assertNotIn("手绘波纹",result["prompt"])
        self.assertNotIn("围巾",result["prompt"])
        self.assertLess(result["prompt"].index(shape),result["prompt"].index("明亮的窗边"))
        self.assertEqual(result["prompt"].count(shape),1)
        self.assertEqual(result["prompt"].count(self.note),1)
        self.approve(None)
        _,row,fields,_,_=takes.prepare(self.r,"P01")
        self.assertEqual(fields["prompt"].count(shape),1)
        self.assertNotIn("手绘波纹",fields["prompt"])
        self.assertNotIn("visual_review",load(self.plan)["shots"][0])

    def test_missing_or_changed_series_view_blocks_task(self):
        import still
        self.series_setup()
        board.build(self.r,"b")
        f=still.task(self.r,"b","P01")["input"]["referenced_image_paths"][0]
        Path(f).write_bytes(b"stale")
        with self.assertRaisesRegex(ValueError,"系列原件"):
            still.task(self.r,"b","P01")

    def test_legacy_render_cannot_become_implicit_reference(self):
        self.series_setup()
        p=load(self.plan)
        p["references"].append(dict(role="前景",image="stills/b.png"))
        save(self.plan,p,True)
        with self.assertRaisesRegex(ValueError,"额外"):
            board.build(self.r,"b")

    def test_edited_reference_list_cannot_drop_role(self):
        import still
        self.series_setup()
        board.build(self.r,"b")
        task=self.r/"boards/b/tasks.json"
        doc=load(task)
        doc["work"][0]["image_task"]["refs"]=[]
        save(task,doc,True)
        with self.assertRaisesRegex(ValueError,"用途"):
            still.task(self.r,"b","P01")

    def test_continuation_originals_only(self):
        note,_=self.series_setup()
        self.accept()
        result=anchors.prepare(self.r,"P02",23,"clean",join=self.link()["image"])["input"]
        self.assertEqual(len(result["referenced_image_paths"]),1)
        self.assertEqual(result["prompt"].count(note),1)
        self.assertNotIn("最初首帧",result["prompt"])
        self.assertNotIn("手绘波纹",result["prompt"])

    def test_explicit_scene_never_replaces_original(self):
        self.series_setup()
        self.accept()
        p=load(self.plan)
        p["shots"][1]["scene_anchor"]=True
        save(self.plan,p,True)
        result=anchors.prepare(self.r,"P02",23,"scene",join=self.link()["image"])["input"]
        self.assertEqual(len(result["referenced_image_paths"]),2)
        self.assertIn("图2仅供环境",result["prompt"])
        self.assertNotIn("图2是外观依据",result["prompt"])

    def test_invalid_crop_rejected_offline(self):
        import series
        _,ref=self.series_setup()
        data=load(ref)
        data["portraits"]["甲"][0]["crop"]=[310,40,80,120]
        save(ref,data,True)
        with self.assertRaisesRegex(ValueError,"越界"):
            series.prepare(ref,True)

    def test_scene_role_cannot_override_originals(self):
        self.series_setup()
        plan=load(self.plan)
        plan["references"].append(dict(role="甲",purpose="character",image="stills/b.png"))
        save(self.plan,plan,True)
        with self.assertRaisesRegex(ValueError,"外观由原图"):
            board.build(self.r,"b")

    def test_shot_setting_and_note_do_not_replace_identity(self):
        shape,_=self.series_setup()
        plan=load(self.plan)
        plan["shots"][0].update(visual_note="表面微湿",look="夜景")
        save(self.plan,plan,True)
        self.approve(None)
        sent=self.row()["send_prompt"]
        self.assertIn(shape,sent)
        self.assertIn("表面微湿",sent)
        self.assertIn("夜景",sent)
        self.assertNotIn(self.note,sent)

    def test_portrait_only_approval_rechecks_original(self):
        self.series_setup()
        p=load(self.plan)
        p.update(visual_note="",references=[],shots=p["shots"][:1])
        save(self.plan,p,True)
        meta=load(self.r/"project.json")
        meta.pop("appearance_notes")
        save(self.r/"project.json",meta,True)
        self.approve(None)
        self.assertEqual(self.row()["result"],"candidate")
        (self.r/meta["portraits"]["甲"][0]["image"]).write_bytes(b"changed")
        self.assertEqual(self.row()["result"],"resolve")


if __name__ == "__main__":
    unittest.main()
