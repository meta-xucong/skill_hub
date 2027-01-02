import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/"scripts"))
from project import init,load,save
import readthrough as r, series, voice_context, slate, takes

class Story(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'story'
        init(self.root,'测试','16:9')
        self.p=load(HOME/'references/sample-plan.json')
        self.p["shots"]=self.p["shots"][:2]
        self.p['story_links']=[dict(source="旧物", via=[s['id'] for s in self.p['shots']],purpose="重逢时认出来"),dict(source="片尾",omit="省去片尾")]
        self.path=self.root/'plan.json'
        self.write()

    def write(self):
        save(self.path,self.p,True)
    def done(self):
        r.read(self.root,r.read(self.root)['digest'],'看过整场，旧物在重逢时已认出。')
    def test_map(self):
        doc=r.read(self.root)
        self.assertEqual(doc["omissions"],[['片尾','省去片尾']])
        self.assertEqual(doc['sequence'][0]['reference'],[['旧物','重逢时认出来']])
    def test_miss(self):
        self.p['story_links'][0]['via']=['missing']
        self.assertTrue(r.pending(self.root,self.p))
    def test_conflict(self):
        self.p['story_links'][1]['via']=[self.p['shots'][0]['id']]
        with self.assertRaises(ValueError):r.outline(self.p)
    def test_duplicates(self):
        self.p['story_links'][0]['via']*=2
        with self.assertRaises(ValueError):r.outline(self.p)
    def test_blank(self):
        self.p['story_links']=[]
        self.assertTrue(r.pending(self.root,self.p))
    def test_legacy(self):
        self.p.pop('story_links')
        self.assertEqual([],r.pending(self.root,self.p))
    def test_no_fake(self):
        with self.assertRaises(ValueError):r.read(self.root,'fake','复查')
    def test_no_empty_proof(self):
        with self.assertRaises(ValueError):r.read(self.root,r.read(self.root)['digest'],' ')
    def test_new_shot(self):
        self.done()
        self.p['shots'][0]['action']='转身离开'
        self.assertTrue(r.pending(self.root,self.p))
    def test_new_dialogue(self):
        self.done()
        self.p['shots'][0]['lines']=[dict(who='她',say='又见面了。')]
        self.assertTrue(r.pending(self.root,self.p))
    def test_order(self):
        self.done()
        self.p['shots'].reverse()
        self.assertTrue(r.pending(self.root,self.p))
    def test_strip(self):
        self.done()
        del self.p['story_links']
        self.assertTrue(r.pending(self.root,self.p))
    def test_metadata(self):
        self.done()
        self.p['orders']=[{'attempt':'T01'}]
        self.p['shots'][0]['approved_sha256']='1'*64
        self.assertFalse(r.pending(self.root,self.p))
    def test_slate(self):
        def held():return any('readthrough' in x for row in slate.audit(self.path)['shots'] for x in row['hold'])
        self.assertTrue(held())
        self.done()
        self.assertFalse(held())
    def test_prepare(self):
        with self.assertRaisesRegex(ValueError,'readthrough'):takes.prepare(self.root,self.p['shots'][0]['id'])
    def test_private(self):
        self.done()
        self.assertFalse(any('重逢时认出来' in s.get('send_prompt','') for s in slate.audit(self.path)['shots']))
    def test_clean_voice(self):
        path=self.root/'series.json'
        save(path,dict(voice_notes={'甲':'向来犹豫'},timbre_notes={'甲':'浑厚低声'}))
        series.attach(self.root,series.prepare(path))
        self.assertEqual(voice_context.effective(self.root,self.p)['甲'],'浑厚低声')
    def test_unknown_timbre(self):
        path=self.root/'series.json'
        save(path,dict(voice_notes={'甲':'温暖'},timbre_notes={'乙':'轻声'}))
        with self.assertRaises(ValueError):series.prepare(path)
    def test_timbre_pinned(self):
        data=dict(voice_defaults={'丁':'温和'},timbre_notes={'丁':'男中音'})
        data['fixed_roles']={'丁':series.identity(data,'丁')}
        series.check_fixed(data)
        data['timbre_notes']['丁']='男高音'
        with self.assertRaises(ValueError):series.check_fixed(data)
