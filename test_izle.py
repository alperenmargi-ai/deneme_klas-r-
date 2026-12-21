import tempfile,unittest
from izle import *
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=db_at(Path(tmp.name))
        self.addCleanup(self.db.close)
    def check(self,b,t):return change(self.db,"D","test",b,t)[0]
    def test_repeat(self):
        self.assertEqual(self.check(b'1','a'),'ILK_KAYIT')
        self.assertEqual(self.check(b'1','a'),'AYNI')
    def test_diff(self):
        self.check(b'1','a')
        self.assertEqual(self.check(b'2','b'),'METIN_FARKI')
    def test_binary(self):
        self.check(b'1','a')
        self.assertEqual(self.check(b'2','a'),'DOSYA_VEYA_ADRES_FARKI')
    def test_address(self):self.assertRaises(ValueError,safe,"https://example.com/")
    def test_wrong_file(self):self.assertRaises(ValueError,pdf,b'<title>not pdf</title>')
    def test_broken(self):self.assertRaises(ValueError,guide_link,b'<a>error</a>')
    def test_bulletin(self):
        self.assertIn(91,items(b'<a href="/data/a.pdf">No: 2026/91</a>',2026))
    def test_rg(self):
        self.assertRaises(ValueError,gazette,b"yesterday",dt.date(2026,12,18))
    def test_rg_positive(self):
        raw='18 Aralık 2026 Tarihli <a href="/eskiler/2026/12/20261218-1.htm">Yatırım Fonları</a>'
        self.assertIn("Yatırım",gazette(raw.encode(),dt.date(2026,12,18)))

class RGTests(unittest.TestCase):
    def test_header(self):
        with tempfile.TemporaryDirectory() as tmp, closing(db_at(Path(tmp))) as db:
            def save(raw,txt):return change(db,"RG-2026-12-18",RG,raw,txt)[0]
            self.assertEqual(save(b"a","a"),"ILK_KAYIT")
            self.assertEqual(save(b"b","a"),"BASLIKLAR_AYNI")
            self.assertEqual(db.execute("select count(*) from archive").fetchone()[0],1)
            self.assertEqual(save(b"c","c"),"METIN_FARKI")
