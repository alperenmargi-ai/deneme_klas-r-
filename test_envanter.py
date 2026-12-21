import unittest
from envanter import split,expected,keys
class Envanter(unittest.TestCase):
    def test_counts(self):
        self.assertEqual([len(expected(k)) for k in keys],[47,32,45,43,82])
    def test_extra(self):
        a,n,_=split('Teblig-GSYF',['Başlık\nMADDE 12/A- x.\nİki\nMADDE 12/B- y.\nGEÇİCİ MADDE 1 – deneme.\nEK/1\nForm'])
        self.assertEqual([i['no'] for i in a],['12/A','12/B','GEÇİCİ 1','EK 1'])
        self.assertTrue(n)
    def test_duplicate(self):
        a,n,_=split('Teblig',['Amaç\nMADDE 1 – x.\nTekrar\nMADDE 1 – y.'])
        self.assertTrue(any(v.startswith('Tekrar') for v in n))
    def test_guide(self):
        a,n,_=split('Rehber',['1.1.Alt ...\nTANIMLAR\n1. Başlık\n1.1.Alt\nMetin'])
        self.assertEqual([p['no'] for p in a],['TANIMLAR','1','1.1'])
    def test_partial(self):
        a,n,_=split('Teblig',['Amaç\nMADDE 1 – (1) A.\n(2) Mülga.'])
        self.assertIn('Mülga ifadesi',a[0]['etiket'])
