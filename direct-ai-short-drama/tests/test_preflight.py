"""Offline contract tests. Only standard library, dummy data, no external orders."""
import argparse
from decimal import Decimal
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import drama
import preflight as pf
import probe_media as media
import probe_services as svc
import project
import still
import takes


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"示例"
        project.init(self.root, "test", "16:9")
        self.id = project.state(self.root)["localId"]
        self.facts = dict(schema=1,localId=self.id,projectId=None,observed=time.time(),
            image=True,studio=dict(rules=True,signedIn=True,fullAccess=True,folder=True,
                                   connected=True,listed=True,provider=False))
        for mock in [patch.dict(os.environ, {"USERPROFILE":tmp.name, "HOME":tmp.name}, clear=True),
                     patch("http.client.HTTPSConnection",side_effect=AssertionError("offline"))]:
            mock.start()
            self.addCleanup(mock.stop)

    def opts(self,*argv):
        parser = argparse.ArgumentParser()
        pf.options(parser)
        return parser.parse_args(argv)

    def check(self,scope,*args):
        return pf.run(self.root,self.opts("--scope",scope,*args),io.StringIO(json.dumps(self.facts)))

    def link(self):
        self.facts["projectId"]="active"
        self.facts["studio"]["read"]=True
        project.save(self.root/"private/studio.json",{"projectId":"active"})

    def bound(self):
        project.save(self.root/"project.json",dict(project.state(self.root),full=True),True)

    def proof(self):
        self.link()
        self.bound()
        def local(log,root,args):
            for k in ("python","storage","node","npm","ffmpeg","ffprobe","codecs",
                      "remotion.packages","remotion.browser","remotion.render"):
                log.ok(k,"tested")
        os.environ["WOKEY_API_KEY"]="fictional"
        with patch.object(pf,"dependencies",local), patch.object(svc,"estimate",return_value=("test",Decimal(1))), \
             patch.object(takes,"call",side_effect=[{"availableUsd":1},{"limit_remaining":2},[]]):
            result = self.check("full","--record","--live")
        self.assertEqual(result["status"],"review")
        self.assertNotIn("fictional",(self.root/pf.RECORD).read_text(encoding="utf8"))

    def test_plan_needs_no_media_or_network(self):
        with patch.object(media,"version",side_effect=AssertionError):
            self.assertEqual(self.check("plan")["status"],"pass")
        self.assertFalse((self.root/pf.RECORD).exists())

    def test_low_disk(self):
        self.assertEqual(self.check("plan","--min-free-gib","1e12")["blocked"],["storage"])

    def test_bad_minimum(self):
        self.assertIn("storage",self.check("plan","--min-free-gib","nan")["blocked"])

    def test_missing_ffmpeg_does_not_call_renderer(self):
        with patch.object(media,"version",side_effect=FileNotFoundError),patch.object(media,"render") as render:
            self.assertEqual(self.check("analyse")["blocked"],["ffmpeg","ffprobe"])
            render.assert_not_called()

    def test_missing_runtime(self):
        with patch.object(media,"version",return_value="ok"), patch.object(media,"codec_check",return_value="ok"), \
             patch.object(media,"render") as render:
            r=self.check("render","--motion",str(self.root))
            self.assertIn("remotion.packages",r["blocked"])
            self.assertIn("remotion.render",r["blocked"])
            render.assert_not_called()

    def test_voice_timeout_no_logs(self):
        with patch.object(media,"version",return_value="ok"), patch.object(media,"codec_check",return_value="ok"), \
             patch.object(media,"speech",side_effect=subprocess.TimeoutExpired("redacted_path",12)):
            r=self.check("voice")
            self.assertEqual(r["blocked"],["voice"])
            self.assertNotIn("redacted_path",json.dumps(r))

    def test_optional_asr(self):
        with patch.object(media,"version",return_value="ok"), patch.object(media,"codec_check",return_value="ok"), \
             patch.object(media,"speech",side_effect=StopIteration):
            self.assertFalse(self.check("analyse")["blocked"])
            self.assertEqual(self.check("analyse","--asr")["blocked"],["asr"])

    def test_host_missing(self):
        r=pf.run(self.root,self.opts("--scope","studio"))
        self.assertEqual(r["blocked"],["host"])

    def test_host_not_json(self):
        result=pf.run(self.root,self.opts("--scope","studio"),io.StringIO("sensitive text"))
        self.assertEqual(result["blocked"],["host"])
        self.assertNotIn("sensitive text",str(result))

    def test_stale_future_and_wrong_project(self):
        for facts in (dict(observed=1),dict(observed=time.time()+3600),dict(localId="unrelated"),
                      dict(projectId="not-linked"),dict(observed=True)):
            with self.subTest(facts=facts),patch.dict(self.facts,facts):
                self.assertEqual(self.check("studio","--new-studio")["blocked"],["host"])

    def test_studio_permissions_and_login(self):
        for key in ("rules","fullAccess","connected","signedIn","folder"):
            with self.subTest(key=key),patch.dict(self.facts["studio"],{key:"false"}):
                self.assertIn("studio."+key,self.check("studio","--new-studio")["blocked"])

    def test_new_requires_explicit_selection(self):
        self.assertIn("studio.list",self.check("studio")["blocked"])
        self.assertEqual(self.check("studio","--new-studio")["status"],"review")

    def test_read_exact_production(self):
        self.link()
        self.assertEqual(self.check("studio")["status"],"review")
        self.facts["studio"]["read"]=False
        self.assertIn("studio.read",self.check("studio")["blocked"])

    def test_builtin_has_no_version_claim(self):
        with patch.object(pf,"dependencies"):
            self.assertEqual(self.check("image")["status"],"review")
            self.assertIn("image.version",self.check("image","--exact-image")["blocked"])
            self.facts["image"]=False
            self.assertIn("image.builtin",self.check("image")["blocked"])

    def test_api_missing_binding(self):
        with patch.object(pf,"dependencies"),patch.object(svc,"image_dry",return_value="tested"):
            self.assertIn("image.binding",self.check("image","--image-route","api","--live")["blocked"])

    def test_refuse_cross_origin(self):
        os.environ.update(OPENAI_API_KEY="fictional",OPENAI_BASE_URL="https://example.invalid")
        with self.assertRaises(ValueError):
            svc.image_access()

    def test_model_discovery_is_get_only(self):
        os.environ["OPENAI_API_KEY"]="fictional"
        with patch("http.client.HTTPSConnection") as http:
            conn=http.return_value
            resp=conn.getresponse.return_value
            resp.status=200
            resp.read.return_value=b'{"id":"gpt-image-2","object":"model"}'
            self.assertIn("gpt-image-2",svc.image_access())
            self.assertEqual(conn.request.call_args.args,("GET","/v1/models/gpt-image-2"))
            resp.status=403
            with self.assertRaisesRegex(ValueError,"HTTP_403"):
                svc.image_access()

    def test_offline_providers_never_called(self):
        with patch.object(pf,"dependencies"),patch.object(takes,"call") as req:
            r=self.check("video")
            self.assertIn("video.live",r["blocked"])
            req.assert_not_called()

    def test_pending_estimate_excludes_accepted_and_reuse(self):
        p=dict(shots=[dict(id="A",mode="first_frame",seconds=7),dict(id="B",mode="reuse"),
                      dict(id="C",mode="first_frame",seconds=6)],
               orders=[dict(shot="A",state="accepted")],route="wokey-direct",model=takes.MODEL,
               resolution="720p",ratio="9:16")
        project.save(self.root/"plan.json",p,True)
        with patch.object(takes,"call",return_value={}) as req, \
             patch.object(takes,"price",return_value={"usd":"0.06"}) as price:
            self.assertEqual(svc.estimate(self.root)[1],Decimal("0.06"))
            req.assert_called_once_with("/v1/videos/models")
            price.assert_called_once_with("9:16",6,"720p",{})
            p["orders"].append(dict(shot="C",state="accepted"))
            project.save(self.root/"plan.json",p,True)
            self.assertIsNone(svc.estimate(self.root))
            self.assertEqual(req.call_count,1)

    def test_low_funds_stop_at_get(self):
        with patch.object(takes,"call",return_value={"availableUsd":0}) as req:
            with self.assertRaisesRegex(ValueError,"BALANCE_INSUFFICIENT"):
                takes.funds(Decimal("0.01"))
            req.assert_called_once_with("/v1/dashboard/balance")

    def test_no_missing_wallet_passes(self):
        for value in ({},None,{"availableUsd":None},ValueError("HTTP_404"),{"error":True}):
            with self.subTest(value=value),patch.object(takes,"call",side_effect=[value]):
                with self.assertRaises(ValueError):
                    takes.funds(Decimal(1))

    def test_key_limit_low(self):
        with patch.object(takes,"call",side_effect=[{"availableUsd":2},{"limit_remaining":0}]):
            with self.assertRaisesRegex(ValueError,"BALANCE_INSUFFICIENT"):
                takes.funds(Decimal(1))

    def test_unreported_limit_is_not_verified(self):
        with patch.object(takes,"call",side_effect=[{"availableUsd":2},ValueError("HTTP_405")]):
            self.assertEqual(takes.funds(Decimal(1)),"limit_unreported")

    def test_network_failure_redacted(self):
        os.environ["WOKEY_API_KEY"]="fictional"
        with patch.object(pf,"dependencies"),patch.object(svc,"estimate",return_value=("test",Decimal(1))), \
             patch.object(takes,"call",side_effect=TimeoutError("fictional")):
            r=self.check("video","--live")
            self.assertIn("video.account",r["blocked"])
            self.assertNotIn("fictional",str(r))

    def test_full_submission_requires_check(self):
        self.bound()
        with patch.object(takes,"call") as req:
            with self.assertRaisesRegex(ValueError,"preflight"):
                takes.submit(self.root,"A","T","unused","1")
            req.assert_not_called()
            self.assertFalse(list((self.root/"private").glob("*.job.json")))

    def test_full_image_guard_before_any_call(self):
        self.bound()
        os.environ["OPENAI_API_KEY"]="fictional"
        row=dict(input=dict(prompt="test"),ratio="16:9",destination="unused",approval_needed_for_cli="test")
        with patch.object(still,"task",return_value=row),patch.object(svc,"image_access") as api, \
             patch.object(still.subprocess,"run") as child:
            with self.assertRaisesRegex(ValueError,"preflight"):
                still.api(self.root,"v","A",Path(__file__),"test")
            child.assert_not_called()
            api.assert_not_called()

    def test_fresh_route_bound_and_relinked(self):
        self.proof()
        pf.before_charge(self.root,"wokey")
        with self.assertRaises(ValueError):
            pf.before_charge(self.root,"api")
        project.save(self.root/"private/studio.json",dict(projectId="changed"),True)
        with self.assertRaises(ValueError):
            pf.before_charge(self.root,"wokey")

    def test_stale_proof(self):
        self.proof()
        with patch.object(time,"time",return_value=time.time()+svc.TTL+30):
            self.assertEqual(pf.summary(self.root)["status"],"expired")
            with self.assertRaises(ValueError):
                pf.before_charge(self.root,"wokey")

    def test_interrupted_recheck(self):
        self.proof()
        with patch.object(pf,"dependencies",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.check("full","--record")
        with self.assertRaises(ValueError):
            pf.before_charge(self.root,"wokey")

    def test_partial_result_cannot_install_record(self):
        with self.assertRaises(ValueError):
            self.check("plan","--record")
        self.assertFalse((self.root/pf.RECORD).exists())

    def test_concurrent_recheck_cannot_overwrite_newer_result(self):
        def later(log,root,args):
            project.save(root/pf.RECORD,dict(status="later"),True)
        with patch.object(pf,"dependencies",later):
            with self.assertRaisesRegex(ValueError,"已有后续"):
                self.check("full","--record")
        self.assertEqual(project.load(self.root/pf.RECORD),{"status":"later"})

    def test_account_fault_blocks_paid_route(self):
        self.proof()
        f=self.root/pf.RECORD
        data=project.load(f)
        data["checks"].append(dict(id="video.account",status="blocked",detail="HTTP_403"))
        data.update(status="blocked",blocked=["video.account"])
        project.save(f,data,True)
        with self.assertRaises(ValueError):
            pf.before_charge(self.root,"wokey")

    def test_dry_run_inherits_neither_provider_key(self):
        os.environ.update(OPENAI_API_KEY="fictional",WOKEY_API_KEY="fictional")
        row=dict(input=dict(prompt="test"),ratio="16:9",destination="unused",approval_needed_for_cli="test")
        with patch.object(still,"task",return_value=row), \
             patch.object(still.subprocess,"run",return_value=MagicMock(returncode=0)) as child:
            result=still.api(self.root,"v","A",Path(__file__))
            self.assertTrue(result["dry_run"])
            self.assertFalse({"OPENAI_API_KEY","WOKEY_API_KEY"} & child.call_args.kwargs["env"].keys())

    def test_new_production_cannot_submit_by_list_only(self):
        self.proof()
        f=self.root/pf.RECORD
        data=project.load(f)
        for item in data["checks"]:
            if item["id"]=="studio.read":
                item["id"]="studio.list"
        project.save(f,data,True)
        with self.assertRaises(ValueError):
            pf.before_charge(self.root,"wokey")

    def test_poll_unaffected(self):
        self.bound()
        with patch.object(sys,"argv",["drama",str(self.root),"poll","T1"]), \
             patch.object(takes,"poll",return_value={"state":"retrieved"}) as poll,patch.object(drama,"report"):
            drama.main()
            poll.assert_called_once_with(self.root,"T1")

    def test_child_does_not_inherit_keys(self):
        os.environ["OPENAI_API_KEY"]="fictional"
        os.environ["WOKEY_API_KEY"]="fictional"
        with patch.object(subprocess,"run",return_value=MagicMock(returncode=0,stdout=b"ready")) as run:
            media.execute("placeholder")
            self.assertFalse({"OPENAI_API_KEY","WOKEY_API_KEY"} & run.call_args.kwargs["env"].keys())


if __name__ == "__main__":
    unittest.main()
