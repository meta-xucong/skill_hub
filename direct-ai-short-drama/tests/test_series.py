"""Episode handoff, final mix and package verification on a synthetic local movie."""
import json
from pathlib import Path
import tempfile
import sys
import unittest
import zipfile
from unittest.mock import patch

HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'scripts'))
from project import load, save, init, sha
from local_media import run
import voice_context as vc
import final_listen as fl
import voice_reel as reel
import cut
import drama


def sample():
    p=dict(voice_notes={'店员':'声音轻，句尾略沙','客人':'温厚的中年声'},
           shots=[dict(id='B',mode='reuse',lines=[dict(who='店员',say='您慢走。')]),
                  dict(id='A',mode='text',lines=[dict(who='客人',say='这把伞还给你。',beats=[
                      dict(text='这把伞'),dict(text='还给你。',reading='归还的还，huán')])])])
    t=dict(rate=24,frames=48,cuts=[dict(id='A',start=0,stop=24),dict(id='B',start=24,stop=48)],
           dialogue=[[0,9,'这把伞'],[9,24,'还给你'],[24,48,'您慢走。','店员']])
    return p,t


class Roles(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp=Path(temp.name)
        self.r=self.tmp/'project'
        self.file=self.tmp/'series.json'

    def test_only_import_voice_notes(self):
        save(self.file,dict(voice_notes={'甲':'轻声'},cast={'甲':'旧的人物'},orders=[{'internal':'private'}]))
        self.assertEqual(vc.inherit(self.file),{'甲':'轻声'})

    def test_no_implicit_cast_or_sample(self):
        save(self.file,dict(cast={'甲':'演员'},anchor='audio.wav'))
        with self.assertRaises(ValueError):vc.inherit(self.file)

    def test_local_defaults_survive_rewritten_plan(self):
        save(self.file,dict(voice_notes={'甲':'温和的青年','乙':'沙哑'}))
        with patch.object(sys,'argv',['drama.py',str(self.r),'init','新片','--voices-from',str(self.file)]),patch('drama.report'):
            drama.main()
        self.file.write_text('{}','utf8')
        p=load(self.r/'plan.json')
        p.update(voice_notes={'乙':'新导演说明'},shots=[{'lines':[{'who':'甲'},{'who':'丙'}]}])
        save(self.r/'plan.json',p,True)
        self.assertEqual(vc.inherit(self.r),{'甲':'温和的青年','乙':'新导演说明'})
        info=vc.summary(self.r,p)
        self.assertEqual(info['unassigned'],['丙'])
        self.assertEqual(info['unused'],['乙'])
        self.assertNotIn(str(self.file), (self.r/'project.json').read_text('utf8'))

    def test_invalid_profile_does_not_create_project(self):
        save(self.file,dict(voice_notes={'甲':'file:///sample.flac'}))
        with patch.object(sys,'argv',['drama.py',str(self.r),'init','新片','--voices-from',str(self.file)]):
            with self.assertRaises(ValueError):drama.main()
        self.assertFalse(self.r.exists())

    def test_reject_bad_text(self):
        for value in ({'甲 ': '温和'}, {'甲': '旧样.ogg'}, {'甲':'声线\n提示'}, {'甲':'a\x00b'},['人']):
            with self.assertRaises(ValueError):vc.validate(value)

    def test_no_mutation_on_old_project(self):
        init(self.r,'之前','9:16')
        p=load(self.r/'plan.json')
        self.assertEqual(vc.resolved(self.r,p),p)
        self.assertNotIn('voice_notes',p)


class Guide(unittest.TestCase):
    def test_spans_and_reuse(self):
        p,t=sample()
        g=fl.guide(p,t)
        self.assertTrue(g['text_aligned'])
        self.assertEqual([r['speaker'] for r in g['cues']],['客人','客人','店员'])
        self.assertEqual(g['cues'][1]['readings'],['归还的还，huán'])
        self.assertEqual(g['cues'][0]['readings'],[])
        self.assertEqual(g['cues'][-1]['voice'],'声音轻，句尾略沙')
        self.assertEqual(g['cues'][1]['audio_s'],[.375,1.0])

    def test_no_conflicting_reading_scope(self):
        p,t=sample()
        p['shots'][1]['lines'][0]['reading']='整句另有提示'
        with self.assertRaises(ValueError):fl.guide(p,t)

    def test_actual_offset(self):
        p,t=sample()
        g=fl.guide(p,t,.05)
        self.assertEqual(g['cues'][-1]['audio_s'],[.95,1.95])
        self.assertTrue(g['review'])

    def test_changed_words_never_guess(self):
        p,t=sample()
        t['dialogue'][0][2]='另一句'
        g=fl.guide(p,t)
        self.assertFalse(g['text_aligned'])
        self.assertTrue(g['review'])
        self.assertEqual(g['cues'][0]['speaker'],'')
        self.assertTrue(g['script'][1]['readings'])

    def test_conflict_is_visible(self):
        p,t=sample()
        t['dialogue'][0].append('店员')
        g=fl.guide(p,t)
        self.assertTrue(g['review'])
        self.assertEqual(g['cues'][0]['script_speakers'],['客人'])

    def test_combined_speakers(self):
        p,t=sample()
        t['dialogue']=[[0,48,'这把伞还给你。您慢走。']]
        g=fl.guide(p,t)
        self.assertTrue(g['review'])
        self.assertEqual(g['cues'][0]['speaker'],'')
        self.assertEqual(g['cues'][0]['script_speakers'],['客人','店员'])

    def test_out_of_range(self):
        p,t=sample()
        t['dialogue'][1][0]=6
        with self.assertRaises(ValueError):fl.guide(p,t)

    def test_same_duration_different_speaker_or_timing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            video=save(root/'edits'/'alt'/'film.mp4','fixture')
            p,t=sample()
            other=json.loads(json.dumps(t))
            path=save(video.parent/'timeline.json',other)
            self.assertIsNotNone(reel.check_sibling(root,video,t))
            for key,value in [(3,'客人'),(0,25)]:
                other=json.loads(json.dumps(t))
                other['dialogue'][-1][key]=value
                save(path,other,True)
                with self.assertRaisesRegex(ValueError,'--part'):reel.check_sibling(root,video,t)


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.r=Path(tmp.name)/'本地 工程'
        init(cls.r,'复听','16:9')
        cls.folder=cls.r/'edits/v1'
        cls.folder.mkdir()
        cls.video=cls.folder/'film.mp4'
        run('ffmpeg','-v','error','-nostdin','-f','lavfi','-i','color=c=red:size=160x90:rate=24:duration=2',
            '-f','lavfi','-i','sine=frequency=480:sample_rate=48000:duration=2','-map','0:v:0','-map','1:a:0',
            '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-n',cls.video)
        p,t=sample()
        p.update(title='复听',ratio='16:9',orders=[])
        for shot in p['shots']:
            shot.update(mode='reuse',file='edits/v1/film.mp4',sha256=sha(cls.video))
        save(cls.r/'plan.json',p,True)
        t.update(width=160,height=90)
        for n,row in enumerate(t['cuts']):row['src']=f'c{n:03}.mp4'
        save(cls.folder/'timeline.json',t)
        save(cls.folder/'motion/edit.json',t)
        for name in ['index.jsx','package.json','package-lock.json','public/master.wav','public/c000.mp4','public/c001.mp4']:
            save(cls.folder/'motion'/name,'test fixture')
        save(cls.folder/'film.srt','1\n00:00:00,000 --> 00:00:00,375\n这把伞\n\n2\n00:00:00,375 --> 00:00:01,000\n还给你\n\n3\n00:00:01,000 --> 00:00:02,000\n您慢走。\n')
        cls.checked=cut.verify(cls.r,'v1',cls.video,listen='ears')
        cls.mix=cls.r/'reviews/ears'
        cls.note='自动化测试夹具，非真实听审'

    def test_review_is_not_acceptance(self):
        self.assertEqual(self.checked['technical'],'pass')
        self.assertTrue(self.checked['listening']['review_only'])
        self.assertEqual(self.checked['listening']['lines'],3)
        preview=self.checked['listening']['preview_input']
        self.assertEqual(preview['sha256'],sha(self.mix/'mix.wav'))
        self.assertEqual(preview['source'],'reviews/ears/mix.wav')
        self.assertFalse((self.mix/'listened.json').exists())

    def test_issue_receipt_without_copying_local_voice_files(self):
        result=cut.deliver(self.r,'v1','end',self.video,self.note,'ears')
        out=Path(result['delivery'])
        self.assertEqual(load(out/'listened.json')['video_sha256'],sha(out/'film.mp4'))
        self.assertIn('listened.json',load(out/'sha256.json'))
        self.assertFalse((out/'mix.wav').exists())
        with zipfile.ZipFile(out/'edit.zip') as z:
            self.assertFalse(any('mix.json' in entry or 'mix.wav' in entry or 'project.json' in entry for entry in z.namelist()))

    def test_cannot_overwrite(self):
        with self.assertRaises(FileExistsError):fl.make(self.r,'v1',self.video,'ears')

    def test_reject_changed_content(self):
        for path in [self.folder/'film.srt',self.folder/'timeline.json',self.mix/'mix.wav',self.video]:
            data=path.read_bytes()
            try:
                path.write_bytes(data+b' ')
                with self.assertRaises(ValueError):fl.confirm(self.r,'v1',self.video,'ears')
            finally:
                path.write_bytes(data)

    def test_reject_stale_targets_and_sheet(self):
        for path in [self.r/'plan.json',self.mix/'mix.json']:
            data=path.read_bytes()
            try:
                obj=load(path)
                if path.name=='plan.json':obj['voice_notes']['店员']='更新声线'
                else:obj['cues'][0]['speaker']='换人'
                save(path,obj,True)
                with self.assertRaises(ValueError):cut.deliver(self.r,'v1','bad',self.video,self.note,'ears')
                self.assertFalse((self.r/'delivery/bad').exists())
            finally:
                path.write_bytes(data)

    def test_foreign_path(self):
        with self.assertRaises(ValueError):fl.confirm(self.r,'v1',self.video,'../bad')
