from dogrula import *
import unittest
class Review(unittest.TestCase):
    def test_ids(self):
        with self.assertRaises(ValueError):decode('{"inceleme":[]}', ['a'],'')
    def test_quote(self):
        item=dict(id='a',karar='ITIRAZ_YOK',kanit='YOK',gerekce='x',duzeltme='x',sinama='x')
        self.assertFalse(decode(json.dumps(dict(inceleme=[item])),['a'],'')['a']['kanit_eslesti'])
    def test_limit(self):
        c=dict.fromkeys(FIELDS,'YOK')
        c.update(alinti='Tutarın %100 olması halinde',esik='%10')
        self.assertIn('SAYI_TEYITSIZ',checks(c,c['alinti'])[0])
    def test_c(self):
        c=dict.fromkeys(FIELDS,'YOK')
        c.update(alinti='(c) bendindeki sınır uygulanmaz',test='(ç) kapsamı')
        self.assertIn('C_CEDILLI_ATIF_FARKI',checks(c,c['alinti'])[0])
