"""Portable structural regression tests. No presentation data, network, or persistent outputs."""
import contextlib, io, json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from build import compile_talk, build as export

def sample(n=1, m=1):
    return dict(title="T", chapters=[
        dict(id=f"c{i}",title=str(i),branches=[
            dict(id=f"b{i}_{j}",title=str(j),pages=[
                dict(id=f"p{i}_{j}",title=f"{i}-{j}")]) for j in range(m)])
        for i in range(n)])

def branches(d):
    return d["chapters"][0]["branches"]

def page(d):
    return branches(d)[0]["pages"][0]

class Tests(unittest.TestCase):
    def test_sizes(self):
        for n,m in [(1,1),(2,6),(4,3),(8,5)]:
            d,_,stats=compile_talk(sample(n,m),{})
            self.assertEqual((len(d["chapters"]),stats["steps"],stats["branches"]),(n,n*m,n*m))
    def test_optional_opening(self):
        d=sample(2,2)
        d['chapters'][0]['opener']=dict(id='late',title='A',after='b0_0')
        d['chapters'][1]['opener']=dict(id='early',title='B')
        deck,_,_=compile_talk(d,dict(path=['p0_0','late','p0_1','early','p1_0','p1_1']))
        self.assertEqual([c["to"] for c in deck["chapters"]],[0,3])
    def test_nested(self):
        d=sample()
        seq=['tab','detail','popup','detail','tab','beat','tab','detail','tab','detail','tab']
        page(d)['views']=[dict(id=f"v{i}",label=str(i),mode=m) for i,m in enumerate(seq)]
        r,_,s=compile_talk(d,dict(path=[f"v{i}" for i in range(len(seq))]))
        self.assertEqual([x["owner"] for x in r["steps"]],[0,0,0,0,4,4,6,6,8,8,10])
        self.assertEqual([s["branches"],s["pages"],s["steps"]],[1,1,11])
    def test_reorder(self):
        d=sample(1,2)
        branches(d).reverse()
        self.assertRaises(ValueError,compile_talk,d,dict(path=['p0_0','p0_1']))
        compile_talk(d,dict(path=['p0_1','p0_0'],expect={'p0_0':{'title':'0-0'}}))
    def test_author(self):
        d=sample()
        page(d)['cue']='x y'
        for lock in [dict(ban=['xy']),dict(must=['notthere']),dict(expect={'p0_0':dict(title='Y')}),
                     dict(gates=[dict(at='p0_0',task='T',takeaway='X',wrong='X',evidence='W')])]:
            self.assertRaises(ValueError,compile_talk,d,lock)
    def test_owner(self):
        d=sample(1,2)
        branches(d)[0]['cases']=['a']
        for lock in [dict(cases={}),dict(cases={'a':'b0_1'})]:
            self.assertRaises(ValueError,compile_talk,d,lock)
        branches(d)[1]['cases']=['a']
        self.assertRaises(ValueError,compile_talk,d,{})
    def test_reveal(self):
        d=sample(1,2)
        rule=dict(reveal=[dict(term="42",at="p0_1")])
        page(d)["text"]="1942"
        branches(d)[1]['pages'][0]['text']='42%'
        compile_talk(d,rule)
        page(d)["text"]="42"
        self.assertRaises(ValueError,compile_talk,d,rule)
        del page(d)["text"]
        d["title"]="42"
        self.assertRaises(ValueError,compile_talk,d,rule)
    def test_invalid(self):
        for bad in [dict(id='home'),dict(id='c0'),dict(art='absent'),dict(background=dict(light='x')),
                    dict(views=[]),dict(kind='compare',values=[]),dict(time=-1),
                    dict(views=[dict(id='x',mode='detail')]),dict(accent='absent'),
                    dict(link='a',target='file:///a'),dict(unknown=True)]:
            d=sample()
            page(d).update(bad)
            self.assertRaises(ValueError,compile_talk,d,{})
    def test_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            src=base/"talk.json"
            out=base/"public"
            args=SimpleNamespace(talk=src,out=out,lock=None,verify=False)
            def run(d):
                src.write_text(json.dumps(d),encoding='utf8')
                with contextlib.redirect_stdout(io.StringIO()):
                    export(args)
            d=sample(1,2)
            page(d).update(cue="PRIVATE_ONLY",title="</script>",art="a")
            d["assets"]={"a":"a.png","b":"b.png"}
            for x in "ab":
                (base/(x+".png")).write_bytes(b"same fixture")
            branches(d)[1]["pages"][0]["art"]="b"
            self.assertRaises(ValueError,run,d)
            del branches(d)[1]["pages"][0]["art"]
            run(d)
            web=out/"site"/"index.html"
            self.assertNotIn("PRIVATE_ONLY",web.read_text("utf8"))
            self.assertIn("PRIVATE_ONLY",(out/"演讲.html").read_text("utf8"))
            self.assertIn(r"\u003c/script\u003e",web.read_text("utf8"))
            self.assertEqual(len(list((out/"site"/"media").glob("*"))),1)
            del page(d)["art"]
            run(d)
            self.assertFalse(list((out/"site"/"media").glob("*")))
            web.write_text("HUMAN",encoding="utf8")
            self.assertRaises(ValueError,run,d)
            self.assertEqual(web.read_text("utf8"),"HUMAN")
    def test_local_media_only(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            src=base/"work"/"talk.json"
            src.parent.mkdir()
            (base/"outside.png").write_bytes(b"outside")
            d=sample()
            page(d)["art"]="a"
            d["assets"]={"a":"../outside.png"}
            src.write_text(json.dumps(d),encoding="utf8")
            with self.assertRaises(ValueError):
                export(SimpleNamespace(talk=src,out=None,lock=None,verify=False))
    def design_case(self,temp):
        base=Path(temp)
        src=base/'talk.json'
        src.write_text(json.dumps(sample()),encoding='utf8')
        (base/'scene.css').write_text('.graph{padding:1vw}',encoding='utf8')
        plan=dict(name='private note',style='scene.css',home='custom',lettering='line',
                  dark=dict(paper='#292013',ink='#fff2de',accent='#bf3927',secondary='#deb359'),
                  light=dict(paper='#f5f4e7',ink='#2b2825',accent='#882210',secondary='#604f3f'),
                  variants={'p0_0':'test'})
        def run(data):
            if data is not None:src.with_suffix('.design.json').write_text(json.dumps(data),encoding='utf8')
            with contextlib.redirect_stdout(io.StringIO()):
                export(SimpleNamespace(talk=src,out=None,lock=None,verify=False,designed=True))
            return base/'成品'
        return plan,run
    def test_studio(self):
        with tempfile.TemporaryDirectory() as temp:
            plan,run=self.design_case(temp)
            self.assertRaises(ValueError,run,None)
            out=run(plan)
            report=json.loads((out/'build.json').read_text('utf8'))
            self.assertEqual(report['design']['home'],'custom')
            for f in (out/'演讲.html',out/'site/index.html'):
                s=f.read_text('utf8')
                for token in ('--paper:#292013','--paper:#f5f4e7','.graph{padding:1vw}','const stageFX=null'):
                    self.assertIn(token,s)
                self.assertNotIn('private note',s)
    def test_studio_invalid(self):
        with tempfile.TemporaryDirectory() as temp:
            p,run=self.design_case(temp)
            for key,v in [('style','../missing.css'),('home','unknown'),('variants',{'deleted':'x'}),
                          ('backdrop','missing'),('light',p['dark']),('lettering','unknown'),
                          ('dark',dict(p['dark'],ink='red')),('dark',dict(p['dark'],ink=p['dark']['paper']))]:
                with self.subTest(field=key):self.assertRaises(ValueError,run,dict(p,**{key:v}))
            for css in ('@import "outside";h1{}','body{background:url(https://example.org)}','html{}</style>'):
                (Path(temp)/'scene.css').write_text(css,encoding='utf8')
                self.assertRaises(ValueError,run,p)
    def test_review_requires_matching_output(self):
        from review import evidence
        with tempfile.TemporaryDirectory() as temp:
            p,run=self.design_case(temp)
            out=run(p)
            manifest=json.loads((out/'build.json').read_text('utf8'))
            (out/'qa').mkdir(exist_ok=True)
            (out/'qa/checks.json').write_text(json.dumps({'ok':True,'version':manifest['files']['index.html']}),encoding='utf8')
            (out/'site/index.html').write_text('hand edit',encoding='utf8')
            self.assertRaises(ValueError,evidence,out)

if __name__=='__main__':
    unittest.main(verbosity=2)
