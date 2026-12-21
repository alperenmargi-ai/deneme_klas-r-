import unittest,tempfile,io,contextlib
from kapsam import *
from unittest.mock import patch
class Coverage(unittest.TestCase):
    def test_dash(self):
        self.assertEqual(set(items(b'<a href="/a.pdf">2026-13</a>',2026)),{13})
    def test_no_rollover(self):
        self.assertEqual(drafts({'Rehber':'x'}),[])
        self.assertEqual(len(drafts({'Rehber':G})),3)
        self.assertEqual(len(drafts({'Rehber':G,'Teblig':T,'SPK-2026-91':B})),4)
    def test_identity(self):
        with patch('kapsam.pdf',return_value='SPK Bülteni 2026/12'):
            with self.assertRaises(ValueError):verify('SPK-2026-1',b'x')
    def test_pages_and_gaps(self):
        def fetch(u):
            if u==bulletin_url(2026):return b'<a href="/3.pdf">2026/3</a><a href="?s=2">2</a>'
            if u.endswith('?s=2'):return b'<a href="/1.pdf">2026-1</a>'
            if u.endswith('/3.pdf'):return b'%PDF-wrong'
            raise HTTPError(u,503,'',{},None)
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            d=scan(Path(tmp),fetch,dt.date(2026,1,2))
            self.assertEqual(d['bulten_durumlari'],{'KARANTINA':1,'LISTEDE_YOK':1,'BEKLIYOR':1})
            self.assertFalse(d['kapsam_tam'])
            self.assertIn('HTTP 503',(Path(tmp)/'kapsam.html').read_text(encoding='utf8'))
            self.assertEqual(d['calistirilan'],0)
    def test_failed_refresh(self):
        def fetch(u):
            if u==bulletin_url(2026):return b'<a href="/2.pdf">2026/2</a><a href="/1.pdf">2026/1</a>'
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            for n,exp in [(1,'HATA'),(0,'YENIDEN_DENEME_BEKLIYOR')]:
                d=scan(Path(tmp),fetch,dt.date(2026,1,2),n)
                self.assertEqual(d['kaynaklar'][-1]['durum'],exp)

class TebligTest(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual({t[0] for t in TEBLIGLER.values()},{'III-52.1','III-52.2','III-52.3','III-52.4'})
    def test_wrong_document(self):
        with self.assertRaises(ValueError):check_law('Teblig-GYF','Borsa Yatırım Fonlarına İlişkin Esaslar Tebliği (III-52.3)')
        with self.assertRaises(ValueError):check_law('Teblig-BYF','Borsa Yatırım Fonlarına İlişkin Esaslar Tebliği (III-52.4)')
    def test_separate_status(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            d=scan(Path(tmp),lambda u:b'<html>error</html>',dt.date(2026,1,2))
            self.assertEqual(sum(r['kaynak'] in TEBLIGLER and r['durum']=='HATA' for r in d['kaynaklar']),4)
            self.assertIn('0 / 4 okundu',(Path(tmp)/'kapsam.html').read_text(encoding='utf8'))
