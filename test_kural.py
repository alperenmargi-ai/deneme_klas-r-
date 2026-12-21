from pathlib import Path
import unittest,tempfile,httpx
from kural import *
q='Bu örnekte hayali üst sınır %10 olarak kullanılmıştır.'
def response(q=q,limit='%10'):
    c=dict.fromkeys(FIELDS,'YOK')
    c.update(ad='Örnek <script>',otomasyon='KISMI',alinti=q,esik=limit)
    return json.dumps(dict(gerekce='Deneme',kontroller=[c]))
class TestKural(unittest.TestCase):
    def test_quote(self):
        self.assertIn('ALINTI_ESLESMEDI',parse(response(),dict(metin='x'))[1][0]['hata'])
    def test_percent(self):
        t=q.replace('%10','%100')
        self.assertIn('ESIK_TEYITSIZ',parse(response(t),dict(metin=t))[1][0]['hata'])
    def test_missing(self):
        with self.assertRaises(ValueError):parse('{}',dict(metin=q))
    def test_empty(self):
        self.assertEqual(parse('{"gerekce":"yok","kontroller":[]}',dict(metin=q))[1],[])
    def test_end(self):
        def fake(req):
            return httpx.Response(200,json=dict(id='t',object='chat.completion',created=1,model='test',
                choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=response()))]))
        inputs={k:dict(belge=k[0],sayfa=[1,2],metin=q,pdf_sha='h',metin_sha='m') for k in TARGETS}
        with tempfile.TemporaryDirectory() as f,analiz.client(('fake-key','https://example.invalid','test'),httpx.MockTransport(fake)) as api:
            self.assertEqual(run(Path(f),'test',inputs,api,'test'),0)
            self.assertNotIn('<script>',next(Path(f).glob('*.html')).read_text(encoding='utf8'))
            self.assertNotIn('fake-key',next(Path(f).glob('*.json')).read_text(encoding='utf8'))
