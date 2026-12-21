import unittest, tempfile, sqlite3, json
from pathlib import Path
import kapsam11 as m

class Tests(unittest.TestCase):
    def setUp(self):
        self.rows={k:dict(sec='4.3',o=dict(bent=b,ad=k,test=t,atif='YOK')) for k,b,t in [('X','4.3/7','Yayın'),('Y','4.3/7 (ikinci cümle)','Bildirim'),('Z','4.3/8','İstisna')]}
        self.a=dict(id='X',ilgili=['Y'],karar='BAGIMLI',gerekce='Test',kanit='Kamuya açık örnek metin')
    def test_dayanak(self):
        self.assertEqual([(x['a'],x['b']) for x in m.compare(self.rows)],[('X','Y')])
    def test_bent(self):
        self.assertNotEqual(m.anchor({'bent':'Madde 17/1-c'}),m.anchor({'bent':'Madde 17/1-ç'}))
    def test_atif(self):
        self.rows['X']['o']['atif']='Fon Tebliği m.17/2'
        self.rows['Z']['o']['bent']='Madde 17/2'
        self.assertEqual(len(m.compare(self.rows)),2)
    def test_tekrar(self):
        self.rows['Z']['o']['test']='Yayın'
        self.assertTrue(any('Aynı test metni' in p['neden'] for p in m.compare(self.rows)))
    def decode(self,items):
        return m.parse(m.js(dict(kontroller=items,bosluklar=[])),self.rows,{'X'},'Kamuya açık örnek metin')
    def test_yanit(self):
        self.assertTrue(self.decode([self.a])['kontroller'][0]['kanit_ok'])
        self.assertFalse(self.decode([dict(self.a,kanit='YOK')])['kontroller'][0]['kanit_ok'])
    def test_eksik(self):
        for x in [[],[self.a,self.a],[dict(self.a,ilgili=['XYZ'])],[dict(self.a,ilgili=['X'])]]:
            with self.assertRaises(m.Stop):self.decode(x)
    def test_son_surum(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'deneme.sqlite'
            db=sqlite3.connect(f)
            db.execute('create table olay(no integer,kod text,icerik text,eylem text,kapsam text)')
            for i in (1,2):
                obj=dict(oneri={},inceleme=dict(bolum='17',ai=dict(karar='Test')),surum=i,kaynak=[],girdiler=[])
                db.execute('insert into olay values(?,?,?,?,?)',(i,'X',json.dumps(obj),'Test','1'))
            db.commit();db.close()
            before=f.read_bytes()
            self.assertEqual(m.read_db(f)['X']['v'],2)
            self.assertEqual(before,f.read_bytes())
if __name__=='__main__':unittest.main()
