"""Real offline audio and role-aware review. No production assets or service calls."""
import argparse
import array
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME/'scripts'))
from project import init, load, save, sha
import dialogue
import dialogue_qa as qa
import voice_reel as vr
import compare_takes as ct


def tone(path, gain, hz):
    with wave.open(str(path), 'wb') as fp:
        fp.setparams((1, 2, 48000, 0, 'NONE', ''))
        data = array.array('h', (round(gain*(1 if i < 24000 else .5)*math.sin(i*2*math.pi*hz/48000))
                                 for i in range(48000)))
        if sys.byteorder != 'little':
            data.byteswap()
        fp.writeframes(data.tobytes())


class LocalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)/'sample'
        init(self.r,'想起了','9:16')
        self.timeline = dict(rate=100, frames=100, dialogue=[
            [2,12,'啊','甲'], [14,25,'想起了','甲'], [29,65,'什么','乙'], [67,85,'车票','甲']])
        save(self.r/'edits/t1/timeline.json', self.timeline)
        tone(self.r/'inputs/one.wav', 20000, 210)
        tone(self.r/'inputs/two.wav', 5000, 320)
        self.cli = argparse.ArgumentParser()
        self.cli.add_argument('version')
        vr.options(self.cli)

    def render(self, *argv):
        return vr.make(self.r, self.cli.parse_args(argv))

    def test_interruption_and_context(self):
        runs,_,_=vr.spans(self.timeline,'甲',.2)
        self.assertEqual(runs,[(0,.29),(.65,1)])
        self.assertEqual(len(vr.spans(self.timeline,'乙',.01)[0]),1)

    def test_caption_without_name(self):
        self.timeline['dialogue']=[[1,15,'嗯'],[15,18,'好']]
        self.assertEqual(len(vr.spans(self.timeline,None,.2)[0]),2)
        with self.assertRaises(ValueError):
            vr.spans(self.timeline,'甲',.2)

    def test_overlapping_and_out_of_bounds(self):
        for pair in ([21,27],[15,102],[34,32],[1,float('nan')]):
            self.timeline['dialogue'] = [[1,23,'话','甲'], [*pair,'说','乙']]
            with self.assertRaises(ValueError):
                vr.spans(self.timeline,'乙',.2)

    def test_blind_and_gain(self):
        with patch.object(vr.random.SystemRandom,'shuffle',side_effect=lambda seq:seq.reverse()) as shuffle:
            out=self.render('m','--edit','t1','--speaker','甲','--source','inputs/one.wav',
                            '--source','inputs/two.wav','--anchor','inputs/one.wav','0.1','0.2')
        self.assertEqual(shuffle.call_count,2)
        marks=Path(out['marks'])
        for word in ('one.wav','two.wav','甲','inputs','t1','gain','window'):
            self.assertNotIn(word,marks.read_text('utf8'))
        a=load(marks)
        b=load(marks.with_name('reveal.json'))
        self.assertEqual(a['audio_sha256'],sha(Path(out['audio'])))
        self.assertEqual(out['preview_input']['sha256'], a['audio_sha256'])
        self.assertEqual(out['preview_input']['source'], 'reviews/m/blind.wav')
        self.assertEqual(a['audio_sha256'],b['audio_sha256'])
        self.assertEqual([c['group'] for c in a['clips']],[0,1,1,2,2])
        self.assertEqual(b['clips'][1]['file'],'inputs/two.wav')
        self.assertEqual(b['clips'][2]['gain'],b['clips'][4]['gain'])
        self.assertAlmostEqual(b['clips'][2]['gain'],.25,places=3)
        self.assertTrue(all(0<c['gain']<=1 for c in b['clips']))
        with wave.open(out['audio'],'rb') as wav:
            self.assertEqual(wav.getnframes(),a['clips'][-1]['end_sample'])
            self.assertEqual(wav.getframerate(),48000)
            for clip,answer in zip(a['clips'],b['clips']):
                x,y=answer['window']
                self.assertEqual(clip['end_sample']-clip['start_sample'], round((y-x)*48000))
                self.assertEqual(answer['sha256'],sha(self.r/answer['file']))

    def test_distinct_edits_and_no_overwrite(self):
        args=['ab','--part','inputs/one.wav','.1','.2','--part','inputs/one.wav','.35','.51']
        out=self.render(*args)
        self.assertEqual(out['per_group'],2)
        with self.assertRaises(FileExistsError):
            self.render(*args)

    def test_local_only_and_empty_audio(self):
        tone(self.r.parent/'out.wav',3200,110)
        tone(self.r/'inputs/empty.wav',0,140)
        for name in ('../out.wav','inputs/empty.wav'):
            with self.assertRaises(ValueError):
                self.render('bad','--part',name,'0','.3')
        self.assertFalse((self.r/'reviews/bad').exists())

    def test_manual_duplicates_and_bad_range(self):
        for more in (['--part','inputs/one.wav','.1','.4'],['--speaker','甲'],
                     ['--anchor','inputs/two.wav','0','3'],['--context','-.2']):
            with self.assertRaises(ValueError):
                self.render('bad','--part','inputs/one.wav','.1','.4',*more)

    def test_wrong_duration(self):
        self.timeline['frames']=200
        save(self.r/'edits/t2/timeline.json',self.timeline)
        with self.assertRaises(ValueError):
            self.render('bad','--edit','t2','--source','inputs/one.wav')

    def test_changed_source(self):
        with patch.object(vr,'sha',side_effect=['x','y']):
            with self.assertRaisesRegex(ValueError,'变动'):
                self.render('bad','--part','inputs/one.wav','.1','.4')

    def test_unavailable_contour(self):
        self.assertIsNone(ct.contour(None,0,1))

    def test_word_contour(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('optional NumPy')
        t=(np.arange(60)+.5)/60
        f=np.repeat([525,545,0,499,440,430],10)
        self.assertEqual(ct.contour((t,f),0,1),[525,545,None,499,440,430])


class ListeningTests(unittest.TestCase):
    def setUp(self):
        self.f=Path(__file__)
        self.shot=dict(seconds=5,lines=[dict(who='旅人',say='还伞。',reading='还读 huán，归还的意思'),
                                          dict(who='店主',say='好。'),dict(who='旅人',say='再见。')])
        self.plan=dialogue.plan(self.shot,{'旅人':'轻而有颗粒感'})
        self.sheet=qa.template(self.plan,sha(self.f),'T01')
        self.sheet.update(audio_only_checked=True,picture_checked=True)
        self.rows=self.sheet['beats']
        for i,row in enumerate(self.rows):
            row.update(start=i*.3,end=i*.3+.25,heard=row['target'],acting='一直在忍笑',sync='转头时闭唇',
                       audio_ok=True,av_ok=True)
        self.rows[0].update(heard_reading='huán',reading_ok=True,voice_ok=True)
        self.rows[-1].update(voice_ok=True)

    def report(self):
        with patch.object(qa,'samples',return_value=([.1]*48000,None)):
            return qa.evidence(self.f,self.plan,self.sheet,'T01')

    def test_voice_scope_and_no_script_bloat(self):
        self.assertEqual([b.get('voice_note') for b in self.plan['beats']],['轻而有颗粒感',None,None])
        self.assertEqual([b.get('voice_note') for b in self.rows],['轻而有颗粒感',None,'轻而有颗粒感'])
        self.assertTrue(self.report()['ready_for_review'])
        self.rows[-1].pop('voice_ok')
        self.assertFalse(self.report()['ready_for_review'])

    def test_same_transcript_can_fail(self):
        for k,v in [('reading_ok',False),('heard_reading',''),('voice_ok',None),('voice_note','另一个人'),
                    ('reading','huán'),('reading_ok',1)]:
            with patch.dict(self.rows[0],{k:v}):
                self.assertFalse(self.report()['ready_for_review'])

    def test_optional_passthrough(self):
        del self.shot['lines'][0]['reading']
        old=dialogue.plan(self.shot)
        self.assertEqual(old['timing'],self.plan['timing'])
        self.assertEqual(old,dialogue.plan(self.shot,{}))
        for b in qa.template(old,'x','T01')['beats']:
            self.assertNotIn('reading_ok',b)
            self.assertNotIn('voice_ok',b)

    def test_invalid_notes(self):
        for bad in (['bad'],None,'','  ','a\nb','{{dialogue}}','file:///tmp/1','音样.wav',
                    'D:\\private\\a.ogg','https://invalid.local'):
            with self.assertRaises(ValueError):
                dialogue.plan(self.shot,{'旅人':bad})

    def test_conflicting_readings(self):
        self.shot['lines'][0]['beats']=[dict(text='还伞。',reading='词内提示')]
        with self.assertRaises(ValueError):
            dialogue.plan(self.shot)
