from model_test import *
import unittest,httpx,tempfile
T='b) Fon toplam değerinin %5 üzerinde %40 sınırı. c) Fon toplam değerinin'
def answer():
    return dict(cevaplar=list('YDDYDYDYDY'),kural=dict(secim='>',secim_yuzde=5,alarm='>',limit_yuzde=40,payda='FTD',kanit=T.split(' c)')[0]))
class Cases(unittest.TestCase):
    def test_exact(self):
        x=score(json.dumps(answer()),T)
        self.assertEqual(x['dogru'],10);self.assertTrue(x['kanit'])
    def test_bad(self):
        a=answer();a['kural'].update(secim='>=',kanit='olmayan');a['cevaplar'][0]='B'
        x=score(json.dumps(a),T)
        self.assertEqual(x['dogru'],9);self.assertFalse(x['kanit']);self.assertFalse(x['alanlar']['secim'])
    def test_flow(self):
        def fake(req):
            m=json.loads(req.content)['model']
            if m==MODELS[1]:return httpx.Response(403,json={'error':'dummy'})
            if m==MODELS[2]:m='alias'
            return httpx.Response(200,json=dict(id='a',model=m,created=1,object='chat.completion',choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=json.dumps(answer())))]))
        with tempfile.TemporaryDirectory() as f, analiz.client(('dummykey','https://example.invalid','test'),httpx.MockTransport(fake)) as api:
            run(api,Path(f),T)
            s=next(Path(f).glob('*.json')).read_text(encoding='utf8')
            self.assertNotIn('dummykey',s);self.assertIn('MODEL_ADI_FARKLI',s);self.assertIn('HTTP 403',s)
            self.assertEqual(len(json.loads(s)['sonuclar']),4)
