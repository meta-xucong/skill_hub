"""Offline tests for reference-led openings, detail shots and legacy projects."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import board, drama, series, slate, still, takes, visual, voice_context
from local_media import run
from project import HOME, init, load, save, sha


class Material(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pool=tempfile.TemporaryDirectory()
        cls.addClassCleanup(pool.cleanup)
        cls.base=Path(pool.name)
        for name,color in (("face","red"),("scene","blue"),("new","yellow"),("prop","black")):
            run("ffmpeg","-v","error","-f","lavfi","-i","color="+color+":s=320x180:d=1",
                "-frames:v","1","-pix_fmt","rgb24","-n",cls.base/(name+".png"))

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=Path(tmp.name)/"episode"
        init(self.r,"回家","16:9")
        self.config=dict(appearance_notes={"甲":"圆形帽檐"},material_notes={"甲":"轮廓留出柔软的毛边。"},
                         portraits={"甲":[dict(file=str(self.base/"face.png"),sha256=sha(self.base/"face.png"))]})
        for name in ("prop","scene"):
            shutil.copyfile(self.base/(name+".png"),self.r/("inputs/"+name+".png"))
        self.p=load(HOME/"references/sample-plan.json")
        self.p.update(title="回家",model=takes.MODEL,route="wokey-direct",resolution="720p",
                      cast={"甲":"短发","乙":"长发"},look="夕阳下的院子",visual_note="眼睛有柔光。",
                      references=[dict(role="庭院",image="inputs/scene.png",purpose="scene"),
                                  dict(role="竹篮",image="inputs/prop.png",purpose="prop")])
        self.s,self.other=self.p["shots"][:2]
        self.p["shots"]=[self.s,self.other]
        for s in self.p["shots"]:
            s.pop("after",None)
            s.update(mode="first_frame",people=["甲","乙"],visible=["甲"],lines=[],start="坐着",
                     action="轻轻抬头",end="看向门口",camera="正面双眼高度",final_prompt="抬头望向门口。")
        self.other["detail_frame"]="帽檐完整，向上留出抬头的余量。"
        self.path=self.r/"plan.json"
        save(self.path,self.p,True)

    def bind(self,images=True):
        source=self.r.parent/"series.json"
        save(source,self.config)
        series.attach(self.r,series.prepare(source,images))
        return voice_context.resolved(self.r,self.p)

    def jobs(self):
        self.bind()
        board.build(self.r,"v1")
        return still.task(self.r,"v1","P01")

    def output(self,name="new",key="P01"):
        dest=self.r/("stills/"+key+"-v1.png")
        shutil.copyfile(self.base/(name+".png"),dest)
        return dest

    def approve(self,f,key="P01"):
        drama.approve(self.r,key,str(f),sha(f),"核对首帧","离线测试",None)

    def test_only_visible_originals_and_isolated_props(self):
        job=self.jobs()
        paths=job["input"]["referenced_image_paths"]
        self.assertEqual(len(paths),2)
        self.assertNotIn(str(self.r/"inputs/scene.png"),paths)
        self.assertEqual(Path(paths[-1]).name,"prop.png")
        self.assertIn("夕阳下的院子",job["input"]["prompt"])
        self.assertIn("柔软的毛边",job["input"]["prompt"])
        self.assertEqual(still.task(self.r,"v1","P01"),job)

    def test_hidden_actor_not_forced(self):
        p=self.bind()
        shot=dict(self.s,visible=["乙"])
        self.assertFalse(visual.fresh(p,shot))
        job=board.opening(self.r,p,shot,"v1")
        self.assertNotIn("毛边",job["prompt"])
        self.assertEqual([x["purpose"] for x in job["refs"]],["scene","prop"])

    def test_no_material_without_original(self):
        self.config["material_notes"]["乙"]="长绒"
        with self.assertRaisesRegex(ValueError,"同一角色"):self.bind()

    def test_no_private_note(self):
        self.config["material_notes"]["甲"]="C:/private/r.png"
        with self.assertRaisesRegex(ValueError,"material_notes"):self.bind()

    def test_audio_only_unchanged(self):
        self.config["voice_notes"]={"甲":"轻声"}
        self.bind(False)
        self.assertNotIn("material_notes",load(self.r/"project.json"))

    def test_bound_identity_and_board_track_material(self):
        p=self.bind()
        meta=load(self.r/"project.json")
        meta["fixed_roles"]={"甲":series.identity(meta,"甲")}
        meta["material_notes"]["甲"]="变化"
        with self.assertRaisesRegex(ValueError,"快照"):series.check_fixed(meta)
        changed=dict(p,material_notes=meta["material_notes"])
        self.assertNotEqual(board.authorship(p),board.authorship(changed))
        self.assertNotEqual(board.task_digest(p,"P01"),board.task_digest(changed,"P01"))

    def test_missing_job_blocked_before_approval(self):
        self.bind()
        with self.assertRaisesRegex(ValueError,"board"):self.approve(self.output())

    def test_renamed_scene_not_an_opening(self):
        self.jobs()
        with self.assertRaisesRegex(ValueError,"旧场景"):self.approve(self.output("scene"))

    def test_reencoded_old_scene_blocked(self):
        job=self.jobs()
        f=Path(job["destination"])
        run("ffmpeg","-v","error","-i",self.base/"scene.png","-compression_level","0","-n",f)
        self.assertNotEqual(sha(f),sha(self.base/"scene.png"))
        with self.assertRaisesRegex(ValueError,"旧场景"):self.approve(f)

    def test_contact_sheet_is_not_the_opening(self):
        self.jobs()
        with self.assertRaisesRegex(ValueError,"角色和道具"):self.approve(self.output("face"))

    def test_duplicate_openings_blocked(self):
        self.jobs()
        still.task(self.r,"v1","P02")
        self.approve(self.output())
        with self.assertRaisesRegex(ValueError,"相同"):self.approve(self.output(key="P02"),"P02")

    def test_changed_camera_after_recipe(self):
        self.jobs()
        self.s["camera"]="后脑勺朝镜头"
        save(self.path,self.p,True)
        with self.assertRaisesRegex(ValueError,"构图"):self.approve(self.output())

    def test_no_lost_receipt_on_new_submission(self):
        self.jobs()
        f=self.output()
        self.approve(f)
        f.with_suffix(".opening.json").unlink()
        row=slate.audit(self.path)["shots"][0]
        self.assertTrue(any("board" in h for h in row["hold"]))
        p=load(self.path)
        visual.checked_input(self.r,p,p["shots"][0])  # historical inspection remains possible

    def test_native_detail_keeps_local_note_and_custom_prompt(self):
        self.jobs()
        job=still.task(self.r,"v1","P02")
        self.approve(self.output(key="P02"),"P02")
        row=slate.audit(self.path)["shots"][1]
        self.assertFalse(row["hold"])
        for key in ("原生近景","柔软的毛边","正面双眼高度","眼睛有柔光","抬头的余量"):
            self.assertIn(key,job["input"]["prompt"])
            self.assertIn(key,row["send_prompt"])

    def test_detail_also_works_without_series(self):
        self.assertIn("原生近景",visual.local_direction({},self.other))
        self.assertRaises(ValueError,visual.local_direction,{},dict(self.other,detail_frame=" "))

    def test_scene_anchor_cannot_override_material(self):
        self.p["shots"][0].update(image="inputs/scene.png",approved_sha256=sha(self.r/"inputs/scene.png"))
        self.other.update(after="P01",scene_anchor=True)
        self.bind()
        refs=visual.context(self.r,self.p,self.other)["refs"]
        self.assertEqual([r["purpose"] for r in refs],["character","prop"])

    def test_existing_plan_unaffected(self):
        self.config.pop("material_notes")
        job=self.jobs()
        self.assertEqual(len(job["input"]["referenced_image_paths"]),3)
        self.assertFalse(Path(job["destination"]).with_suffix(".opening.json").exists())
        self.approve(self.output())

    def test_shot_can_select_one_specific_original(self):
        self.config["portraits"]["甲"].append(dict(file=str(self.base/"new.png"),sha256=sha(self.base/"new.png"),view="侧面"))
        p=self.bind()
        self.s.update(portrait_views={"甲":"侧面"})
        refs=visual.inputs(self.r,p,self.s)
        self.assertEqual(len(refs),2)
        self.assertEqual(refs[0]["sha256"],sha(self.base/"new.png"))
        self.assertIn("侧面",refs[0]["label"])
        self.s["portrait_views"]={"甲":"未知"}
        with self.assertRaises(ValueError):visual.inputs(self.r,p,self.s)

    def test_scene_cannot_reenter_as_prop(self):
        self.p["references"].append(dict(role="假道具",image="inputs/scene.png",purpose="prop"))
        with self.assertRaisesRegex(ValueError,"独立角色"):visual.inputs(self.r,self.bind(),self.s)

    def test_text_only_cannot_discard_portraits(self):
        self.bind()
        self.s["mode"]="text"
        save(self.path,self.p,True)
        self.assertTrue(any("first_frame" in h for h in slate.audit(self.path)["shots"][0]["hold"]))
