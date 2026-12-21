"""Yerel PDF kopyalarını bütünlük kontrolünden sonra dışarı aktarır."""
import sqlite3,hashlib,re
from contextlib import closing
from pathlib import Path
def export(root):
    errors=total=0
    for name in ['izleme','tarihsel']:
        path=root/name/'arsiv.sqlite'
        if not path.is_file():continue
        dest=root/'pdfler'/name
        dest.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            for i,k,h,b in db.execute("select id,name,hash,raw from archive order by id"):
                if hashlib.sha256(b).hexdigest()!=h:
                    print('HASH UYUŞMAZLIĞI',name,i);errors+=1;continue
                if not b.startswith(b'%PDF-') or k.startswith('Karantina-'):continue
                fn=dest/(str(i)+'_'+re.sub('[^a-zA-Z0-9-]','_',k)[:45]+'_'+h[:12]+'.pdf')
                if fn.exists():
                    if hashlib.sha256(fn.read_bytes()).hexdigest()!=h:
                        print('DIŞ KOPYA FARKLI',fn);errors+=1;continue
                else:
                    with fn.open('xb') as out:out.write(b)
                total+=1
    print(total,'PDF kopyası ·',errors,'hata')
    return 2 if errors or not total else 0
if __name__=='__main__':raise SystemExit(export(Path(__file__).resolve().parent))
