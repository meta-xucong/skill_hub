"""Behaviour tests, independent of any production, quote or provider credentials."""
from pathlib import Path
import sys,unittest,tempfile,wave,math,array
from unittest.mock import patch
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/'scripts'))
from project import load,save,init,sha
from dialogue_timing import estimate
import dialogue,dialogue_qa as qa,slate,board,drama,compare_takes

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'sample'
        init(self.root,'车票','16:9')
        self.s=load(HOME/'references/dialogue-example.json')
        self.s.update(id='S1',mode='text',start='望向站台',action='抬手',end='点头',people=['修表师','乘客'],
                      camera='平视',panel_id='SH-01',scene_id='SC-01',label='重逢')
        self.l=self.s['lines'][0]
        self.p=dict(title='车票',look='车站日光',ratio='16:9',model='demo',route='local',resolution='720p',
                  cast={'修表师':'低音','乘客':'中音'},throughline='还表',scenes={'SC-01':dict(check='望向表盘',purpose='修好表',label='重逢',why='还表',transition='黑场',medium='generated')},
                  continuity='同一块表',risk='道具交接',shots=[self.s])
        self.path=self.root/'plan.json'
    def check(self):
        save(self.path,self.p,True)
        return slate.audit(self.path)['shots'][0]
    def split(self):
        self.l['beats']=[dict(text='您听，',cue='轻声提醒'),dict(text='它又走了。',cue='声音稍高，手停住',pitch='up')]
        return self.l['beats']
    def test_voice_directions_travel_to_delivery(self):
        self.p['voice_notes']={'修表师':'温厚的中年声，笑意很轻'}
        self.split()[1]['reading']='走指走时，读 zǒu'
        row=self.check()
        self.assertEqual(row['result'],'candidate')
        self.assertEqual(row['send_prompt'].count(self.p['voice_notes']['修表师']),1)
        self.assertIn('走指走时',row['send_prompt'])
        self.assertEqual(row['send_prompt'].count(self.l['say']),1)
        board.build(self.root,'v')
        script=(self.root/'boards/v/SCRIPT.md').read_text('utf8')
        self.assertEqual(script.count(self.l['say']),1)
        self.assertIn('走指走时',script)
        self.assertIn('温厚的中年声',script)
        self.p['voice_notes']['修表师']='轻哑的老年声'
        self.check()
        with self.assertRaises(ValueError):
            drama.studio(self.root,'v',None,True)

    def test_custom_prompt_cannot_drop_voice(self):
        self.l.pop('cue')
        self.s['final_prompt']=self.l['say']
        self.p['voice_notes']={'修表师':'低沉的中年声'}
        self.assertEqual(self.check()['result'],'resolve')
        del self.p['voice_notes']
        self.l['reading']='听，读 tīng'
        self.assertEqual(self.check()['result'],'resolve')
        self.s['final_prompt']='取出怀表。{{dialogue}}'
        self.assertEqual(self.check()['result'],'candidate')

    def test_series_scope_applies_to_both_routes(self):
        settings=load(self.root/'project.json')
        settings['voice_defaults']={'修表师':'老人的声音很轻','旁白':'只属于画外'}
        save(self.root/'project.json',settings,True)
        shot=self.check()
        self.assertIn('老人的声音很轻',shot['send_prompt'])
        self.assertNotIn('只属于画外',shot['send_prompt'])
        board.build(self.root,'s')
        script=(self.root/'boards/s/SCRIPT.md').read_text('utf8')
        self.assertIn('老人的声音很轻',script)
        self.assertNotIn('只属于画外',script)
        drama.studio(self.root,'s',None,True)
        settings['voice_defaults']['修表师']='重新确认的音色'
        save(self.root/'project.json',settings,True)
        self.assertNotEqual(self.check()['prompt_sha256'],shot['prompt_sha256'])
        with self.assertRaises(ValueError):drama.studio(self.root,'s',None,True)
        self.p['voice_notes']={'修表师':'用户改为青年声'}
        result=self.check()
        self.assertIn('用户改为青年声',result['send_prompt'])
        self.assertNotIn('重新确认的音色',result['send_prompt'])

    def test_no_implicit_emotion(self):
        self.l.pop('cue')
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertEqual(r['dialogue']['beats'][0]['delivery'],'')
        self.assertEqual(r['send_prompt'].count(self.l['say']),1)
    def test_keep_timing_and_last_reaction(self):
        b=self.split()
        b[0].update(timing='钟响以后')
        b[-1].update(reaction='乘客笑了。')
        r=self.check()
        for x in ('钟响以后','乘客笑了。'):
            self.assertEqual(r['send_prompt'].count(x),1)
    def test_unembellished_split(self):
        self.l['beats']=[dict(text='您听，'),dict(text='它又走了。')]
        self.l.pop("cue")
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertNotIn("第1段",r['send_prompt'])
    def test_small_natural_cue(self):
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertEqual(r['send_prompt'].count(self.l['say']),1)
        self.assertIn(self.l['cue'],r['send_prompt'])
    def test_key_cue_not_checklist(self):
        self.l['key']=True
        self.assertEqual(self.check()['result'],'candidate')
    def test_more_than_two_turns(self):
        self.s['lines']=[dict(who=w,say=t,cue='斟酌着说') for w,t in [('乘客','好了？'),('修表师','听听。'),('乘客','真好。')]]
        self.assertEqual(self.check()['result'],'candidate')
    def test_offscreen_line(self):
        self.l['off']=True
        self.s['people']=['乘客']
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertIn('画外',r['send_prompt'])
    def test_legitimate_long_continuous_read(self):
        self.l.update(say='车票放在你右手边的口袋里，下车的时候记得带走。',cue='在候车厅从容提醒')
        self.s.update(seconds=9)
        self.assertEqual(self.check()['result'],'candidate')
    def test_pitch_does_not_add_shout(self):
        self.split()
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertIn('稍高',r['send_prompt'])
        self.assertFalse(any(x in r['send_prompt'] for x in ('喊','吼','张大嘴')))
    def test_legacy_energy_independent(self):
        self.split()[1]['energy']='burst'
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertFalse(any(x in r['send_prompt'] for x in ('喊','吼')))
    def test_explicit_shout_is_preserved(self):
        self.l['cue']='隔着车门大喊，招呼站台上的人'
        self.assertIn(self.l['cue'],self.check()['send_prompt'])
    def test_no_fake_slot(self):
        self.split()
        self.s['edit_seconds']=3
        r=self.check()
        self.assertNotIn('开口区间',r['send_prompt'])
        self.assertNotIn('0.00',r['send_prompt'])
    def test_original(self):
        b=self.split()
        b[-1]['text']='改了词'
        with self.assertRaises(ValueError):self.check()
    def test_wrong_stress(self):
        self.l['stress']='回家'
        self.assertEqual(self.check()['result'],'resolve')
    def test_no_same_actor_before(self):
        self.l['pitch']='up'
        self.assertEqual(self.check()['result'],'resolve')
    def test_custom_prompt_missing_words(self):
        self.s['final_prompt']='车站，等人。'
        self.assertEqual(self.check()['result'],'resolve')
    def test_missing_cue(self):
        self.s['final_prompt']=self.l['say']
        self.assertEqual(self.check()['result'],'resolve')
    def test_silent_conflict(self):
        self.s['final_prompt']='全程无对白 {{dialogue}}'
        self.assertEqual(self.check()['result'],'resolve')
    def test_double_block(self):
        self.s['final_prompt']='{{dialogue}} {{dialogue}}'
        with self.assertRaises(ValueError): self.check()
    def test_double_text(self):
        self.s['final_prompt']='{{dialogue}}'+self.l['say']
        self.assertEqual(self.check()['result'],'resolve')
    def test_actual_hash(self):
        self.s['final_prompt']='列车进站。{{dialogue}}'
        a=self.check()
        self.l['cue']='刚想挽留，又改口'
        b=self.check()
        self.assertNotEqual(a['prompt_sha256'],b['prompt_sha256'])
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
    def test_no_speech(self):
        self.s.pop('lines')
        a=self.check()
        self.assertEqual(a['result'],'candidate')
        self.assertNotIn('dialogue',a)
    def test_tight_cut_edit(self):
        self.s['seconds']=15
        self.s['edit_seconds']=.9
        self.l['cps']=100
        r=self.check()
        self.assertEqual(r['result'],'resolve')
        self.assertAlmostEqual(r['dialogue']['timing']['required_s'],1.2)
    def test_faster_real_take(self):
        self.s['edit_seconds']=.9
        self.l['spoken_s']=.85
        self.assertEqual(self.check()['result'],'candidate')
    def test_punctuation_with_real_time(self):
        self.l.update(say='……',spoken_s=1.3)
        self.assertEqual(self.check()['dialogue']['timing']['required_s'],1.3)
    def test_short_rehearsal(self):
        self.s.update(rehearsal_s=.85,edit_seconds=.91)
        r=self.check()
        self.assertEqual(r['result'],'candidate')
        self.assertAlmostEqual(r['dialogue']['beats'][0]['end'],.85)
    def test_actual_no_double_count(self):
        b=self.split()
        b[0]['spoken_s']=1.
        b[1]['pause_before_s']=.5
        self.s.update(rehearsal_s=3.,lead_s=.15,tail_s=.25)
        r=self.check()['dialogue']
        self.assertEqual(r['timing']['required_s'],3.)
        self.assertEqual(r['beats'][0]['end'],1.15)
        self.assertEqual(r['beats'][1]['end'],2.75)
    def test_invalid_mixed_read(self):
        b=self.split()
        b[0]['spoken_s']=1
        self.s['rehearsal_s']=.8
        self.assertEqual(self.check()['result'],'resolve')
    def test_append_pause(self):
        self.split()[1]['pause_before_s']=.4
        self.s['edit_seconds']=1.3
        self.assertEqual(self.check()['result'],'resolve')
    def test_fast_read_with_panel(self):
        self.s['panels']=[dict(id='SH-01',seconds=1,line_ids=[0])]
        self.s['rehearsal_s']=.9
        self.assertEqual(self.check()['result'],'candidate')
    def test_overrun_panel(self):
        self.s['panels']=[dict(id='SH-01',seconds=1,line_ids=[0]),dict(id='SH-02',seconds=3,line_ids=[])]
        self.assertTrue(any('SH-01' in x for x in self.check()['hold']))
    def test_invalid_number(self):
        for x in ['inf','nan',True,-1,0]:
            with self.subTest(value=x),self.assertRaises(ValueError):estimate([dict(id='1',line='风',cps=x)],5)
    def test_cross_language(self):
        r=estimate([dict(id='1',line='Call me at 8, 好吗？')],20)
        self.assertGreater(r['units'],2)
        self.assertTrue(r['alerts'])
    def test_split_no_clock_hack(self):
        a=estimate([dict(id='1',line='还有一班车吗',cps=30)],.5)
        b=estimate([dict(id=str(i),line=t,cps=30) for i,t in enumerate('还有一班车吗')],.5)
        self.assertEqual(a['required_s'],b['required_s'])
        self.assertTrue(a['holds'] and b['holds'])
    def test_no_auto_accept(self):
        x=qa.template(self.check()['dialogue'],'0'*64,'T01')
        self.assertFalse(x['picture_checked'] or x['audio_only_checked'])
        self.assertTrue(all(b['start'] is None and b['audio_ok'] is None for b in x['beats']))
    def test_studio(self):
        self.split()
        self.check()
        r=board.build(self.root,'b')
        self.assertIn('S1',r['dialogue_timing'])
        d=self.root/'boards/b'
        src=(d/'SCRIPT.md').read_text('utf8')
        self.assertIn('Delivery: ',src)
        self.assertEqual(src.count(self.l['say']),1)
        drama.studio(self.root,'b',None,True)
        drama.studio(self.root,'b',None)
        self.assertEqual(load(d/'script-write-source.json')['operation']['text'],src)
        self.assertEqual(load(d/'write-source.json')['operation']['reference'],'project:scenes/SCENE_PLAN.md')
    def test_stale_plan(self):
        self.check()
        board.build(self.root,'b')
        self.l['cue']='欲言又止'
        self.check()
        with self.assertRaises(ValueError):drama.studio(self.root,'b',None,True)
    def test_stale_script(self):
        self.check()
        board.build(self.root,'b')
        (self.root/'boards/b/SCRIPT.md').write_text('changed',encoding='utf8')
        with self.assertRaises(ValueError):drama.studio(self.root,'b',None,True)
    def test_does_not_publish_overrun(self):
        self.s['edit_seconds']=1
        self.check()
        board.build(self.root,'b')
        with self.assertRaises(ValueError):drama.studio(self.root,'b',None,True)
    def test_outside_project(self):
        with self.assertRaises(ValueError):compare_takes.describe(self.root,['../outside.wav',0,1])
    def test_input_order(self):
        with self.assertRaises(ValueError):compare_takes.describe(self.root,['plan.json',0,1,2])
    def test_audio_only_unvoiced(self):
        a=self.root/'inputs/声音.wav'
        with wave.open(str(a),'wb') as w:
            w.setparams((1,2,48000,0,'NONE',''))
            w.writeframes(array.array('h',[int((3000 if t<20000 else 6000)*math.sin(t*2*math.pi*173/48000)) for t in range(48000)]).tobytes())
        before=sha(a)
        # Only mask Praat. Restoring the entire module cache after a first
        # NumPy import can unload its native extension and break later tests.
        missing=object()
        previous=sys.modules.get('parselmouth',missing)
        sys.modules['parselmouth']=None
        try:
            result=compare_takes.make(self.root,'B',[['inputs/声音.wav',0,.3,.6,1]])
        finally:
            if previous is missing:
                sys.modules.pop('parselmouth',None)
            else:
                sys.modules['parselmouth']=previous
        spans=load(result['measurements'])[0]['spans']
        self.assertAlmostEqual(spans[1]['delta_db'],6.02,delta=.05)
        self.assertAlmostEqual(spans[1]['gap_s'],.3)
        self.assertIsNone(spans[1]['median_hz'])
        self.assertEqual(before,sha(a))
        with self.assertRaises(FileExistsError):compare_takes.make(self.root,'B',[['inputs/声音.wav',0,.9]])
        with self.assertRaises(ValueError):compare_takes.describe(self.root,['inputs/声音.wav',0,2])
        with self.assertRaises(ValueError):compare_takes.describe(self.root,['inputs/声音.wav',0,.5,.4,.7])
