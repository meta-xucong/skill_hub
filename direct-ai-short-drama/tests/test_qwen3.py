"""Offline as-shipped model and WAV checks."""
import io, sys, unittest, wave, base64, json
from pathlib import Path
from decimal import Decimal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import tts_bailian as b
class Voices(unittest.TestCase):
    def test_chinese(self):
        p=b.build("天气真好！","Nini","不作为台词发送",model=b.QWEN3)
        self.assertEqual(p["input"],dict(voice="Nini",text="天气真好！",language_type="Chinese"))
        self.assertEqual(b.estimate(p),Decimal("0.00072"))
        self.assertEqual(b.amount(dict(model=b.QWEN3,characters=9)),Decimal("0.00072"))
    def test_route(self):
        self.assertTrue(b.endpoint(b.QWEN3).endswith("/aigc/multimodal-generation/generation"))
        self.assertTrue(b.endpoint().endswith("/audio/tts/SpeechSynthesizer"))
    def test_options(self):
        for d in [dict(readings={"天":"tian1"}),dict(seed=6),dict(duration=2)]:
            with self.assertRaises(ValueError):b.build("天气","Nini","",model=b.QWEN3,**d)
    def stream(self,hz=24000):
        buf=io.BytesIO()
        with wave.open(buf,'wb') as f:
            f.setparams((1,2,hz,0,'NONE',''))
            f.writeframes(b'\x10\x00'*1072)
        a=buf.getvalue()
        return [b'data:'+json.dumps({'output':{'audio':{'data':base64.b64encode(v).decode()},'finish_reason':status}}).encode()
                for v,status in [(a[:91],None),(a[91:],'stop')]]
    def test_audio(self):
        self.assertEqual(b.decode(self.stream(),qwen3=True)[0],b'\x10\x00'*1072)
        with self.assertRaises(ValueError):b.decode(self.stream())
        with self.assertRaises(ValueError):b.decode(self.stream(16000),qwen3=True)
    def test_streaming_header(self):
        data=bytearray()
        for evt in self.stream():
            data.extend(base64.b64decode(json.loads(evt[5:])["output"]["audio"]["data"]))
        data[4:8]=bytes.fromhex("bfffff7f")
        data[40:44]=bytes.fromhex("9bffff7f")
        packet=b'data:'+json.dumps(dict(output=dict(audio=dict(data=base64.b64encode(data).decode()),finish_reason="stop"))).encode()
        self.assertEqual(b.decode([packet],qwen3=True)[0],b'\x10\x00'*1072)
    def test_incomplete(self):
        with self.assertRaises(ValueError):b.decode(self.stream()[:1],qwen3=True)
