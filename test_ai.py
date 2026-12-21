from unittest import TestCase
from pathlib import Path
import httpx, tempfile,json
from analiz import analyze,parse
t1="Önceki sürümde örnek hüküm bulunuyor."
t2="Sonraki sürümde güncel hüküm bulunuyor."
def answer():
    return dict(ozet="Örnek",etki="Deneme",kontrol="Karşılaştır",eski_kanit=t1,yeni_kanit=t2)

class TestAI(TestCase):
    def test_quotes(self):
        self.assertRaises(ValueError,parse,json.dumps(answer()),t2,t1)
    def test_fenced(self):
        self.assertEqual(parse(chr(96)*3+"json\n"+json.dumps(answer())+"\n"+chr(96)*3,t1,t2),answer())
    def test_bad(self):
        self.assertRaises(ValueError,parse,"olmadı",t1,t2)
    def test_sdk(self):
        for status in [401,200]:
            def fake(req):
                self.assertEqual(req.url.path,"/v1/chat/completions")
                return httpx.Response(status,json=dict(id="test",model="test",object="chat.completion",created=123,choices=[dict(index=0,message=dict(role="assistant",content=json.dumps(answer())),finish_reason="stop")]))
            with tempfile.TemporaryDirectory() as tmp:
                code=analyze(b"a",b"b",[("4.3",("1",t1),("1",t2))],["https://spk.gov.tr/"]*2,Path(tmp),"demo",("test-secret","https://example.invalid/v1","test"),httpx.MockTransport(fake))
                self.assertEqual(code,0 if status==200 else 2)
                for f in Path(tmp).iterdir():self.assertNotIn("test-secret",f.read_text(encoding="utf8"))
