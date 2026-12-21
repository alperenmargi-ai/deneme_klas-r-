from gemma_yapi import diagnose
import unittest,json
class Shapes(unittest.TestCase):
    def test_array(self):
        self.assertEqual(diagnose('["D","Y"]','')['eleman_sayisi'],2)
    def test_string(self):
        self.assertEqual(diagnose(json.dumps(json.dumps({})),'')['sarmal_acilinca']['durum'],'SEMA_HATASI')
    def test_partial(self):
        self.assertEqual(diagnose(json.dumps(list('YDDYDYDYDY')),'')['dogru'],10)
    def test_null(self):
        self.assertEqual(diagnose('null','')['ust_tip'],'NoneType')
