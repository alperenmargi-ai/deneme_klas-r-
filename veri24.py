"""AktifSight 0.24 | V0.23 pilot hafızası için ayrı hedef ve doğrulanmış aktarım."""
from pathlib import Path
from contextlib import closing
import argparse,datetime as dt,hashlib,html,json,os,re,sqlite3,sys,uuid

ROOT=Path(__file__).resolve().parent
FIELDS={'rules':('code','version','formula','state'),
        'evidence':('id','sha','stamp','payload'),
        'history':('run','stamp','source','sha','status')}
LABELS={'rules':'Kurallar','evidence':'Kanıt raporları','history':'Aktarım geçmişi'}
DDL="""CREATE TABLE IF NOT EXISTS {table} (mem_key TEXT PRIMARY KEY NOT NULL, body TEXT NOT NULL, checksum TEXT NOT NULL, imported_by TEXT NOT NULL)"""
class Stop(Exception):pass
def check(ok,msg):
    if not ok:raise Stop(msg)
def dump(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()
def moment():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def validate(name,row):
    check(all(type(v) is str for k,v in row.items() if k!='version'),'KAYNAK_ALAN_HATASI')
    if name=='rules':
        check(type(row['version']) is int and row['code'] and row['state'],'KURAL_HATASI')
    elif name=='evidence':
        x=json.loads(row['payload'])
        check(isinstance(x,dict) and x.get('id')==row['id'] and isinstance(x.get('days'),list)
              and re.fullmatch('[0-9a-f]{64}',row['sha']),'KANIT_HATASI')
def source_snapshot(path):
    check(path.is_file(),'KAYNAK_YOK')
    data={}
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        check(db.execute('PRAGMA quick_check').fetchone()==('ok',),'SQLITE_KONTROL_HATASI')
        for name,fields in FIELDS.items():
            cols=tuple(r[1] for r in db.execute('PRAGMA table_info('+name+')'))
            check(cols==fields,'V023_SEMA_UYUSMUYOR')
            rows={}; repeated={}
            for values in db.execute('SELECT * FROM '+name+' ORDER BY rowid'):
                row=dict(zip(fields,values))
                validate(name,row)
                body=dump(row)
                if name=='history':
                    seq=repeated.get(row['run'],0)+1
                    repeated[row['run']]=seq
                    key=[row['run'],seq]
                else:key=list(values[:2 if name=='rules' else 1])
                uid=sha(dump([name,key]))
                check(uid not in rows,'TEKRARLI_ANAHTAR')
                rows[uid]=body
            data[name]=rows
    check(data['rules'] and data['evidence'],'KURAL_VEYA_KANIT_YOK')
    return data

def fingerprint(rows):
    return sha(dump(sorted((k,sha(v)) for k,v in rows.items())))
def table(name,ms):
    check(name in FIELDS,'TABLO_HATASI')
    return ('[agent24].' if ms else '')+'[mem_'+name+']'
def read_table(cur,name,ms):
    result={}
    cur.execute('SELECT mem_key,body,checksum FROM '+table(name,ms))
    for k,body,h in cur:
        check(k not in result and sha(body)==h,'HEDEF_BUTUNLUK_HATASI')
        result[k]=body
    return result
def memory_read(db,name,ms=False):
    with closing(db.cursor()) as cur:
        return [json.loads(b) for b in read_table(cur,name,ms).values()]

def connect(folder,ms):
    if not ms:
        path=folder/'hafiza24.sqlite3'
        check(not path.is_symlink() and (not path.exists() or not path.samefile(folder.parent/'rapor23'/'hafiza23.sqlite3')),'HEDEF_YOL_HATASI')
        return sqlite3.connect(path,timeout=10)
    server=os.getenv('AGENT_DB_SERVER','').strip()
    database=os.getenv('AGENT_DB_NAME','').strip()
    port=os.getenv('AGENT_DB_PORT','1433').strip()
    check(re.fullmatch(r'[A-Za-z0-9.-]{1,253}',server) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',database) and
          port.isdecimal() and 0<int(port)<=65535,'AGENT_DB_AYAR_EKSIK')
    check(database.casefold() not in ('yfyo','master','model','tempdb','msdb'),'HEDEF_YASAK')
    import pyodbc
    driver=next((f'ODBC Driver {n} for SQL Server' for n in (18,17) if f'ODBC Driver {n} for SQL Server' in pyodbc.drivers()),None)
    check(driver,'ODBC_SURUCU_YOK')
    return pyodbc.connect('DRIVER={'+driver+'};SERVER=tcp:'+server+','+port+';DATABASE='+database+
        ';Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=no;APP=AktifSightMemory24;',autocommit=False,timeout=10)

def transfer(db,source,run,ms=False,preview=False):
    metrics=[]
    try:
        with closing(db.cursor()) as cur:
            if ms:
                cur.execute("SELECT DB_NAME(),OBJECT_ID(N'agent24.mem_history',N'U')")
                dest=cur.fetchone()
                check(dest and dest[0].casefold()==os.environ['AGENT_DB_NAME'].strip().casefold() and dest[1] is not None,'MSSQL_HEDEF_TEYIT_EDILEMEDI')
            else:
                cur.execute('BEGIN IMMEDIATE')
                for name in FIELDS:cur.execute(DDL.format(table=table(name,ms)))
            for name in FIELDS:
                wanted=source[name]
                old=read_table(cur,name,ms)
                check(old.keys()<=wanted.keys(),'HEDEFTE_FAZLA_KAYIT_'+name)
                check(all(wanted[k]==v for k,v in old.items()),'ICERIK_CELISKISI_'+name)
                new=wanted.keys()-old.keys()
                if not preview:
                    for k in sorted(new):
                        body=wanted[k]
                        cur.execute('INSERT INTO '+table(name,ms)+' (mem_key,body,checksum,imported_by) VALUES (?,?,?,?)',(k,body,sha(body),run))
                actual=read_table(cur,name,ms)
                if not preview:check(actual==wanted,'AKTARIM_FARKI_'+name)
                metrics.append([name,len(wanted),len(old),len(new),len(actual),fingerprint(wanted),fingerprint(actual)])
        if preview:db.rollback()
        else:db.commit()
        return metrics
    except Exception:
        db.rollback()
        raise

def save(folder,d):
    esc=lambda x:html.escape(str(x))
    p=folder/('aktarim_'+d['id'][:12])
    p.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    txt=['''<!doctype html><html lang="tr"><meta charset="utf-8"><title>AktifSight 0.24</title>
<style>body{background:#0e1726;color:#edf4fd;max-width:1030px;margin:4% auto;padding:0 18px;font:16px/1.6 system-ui}
h2,b{color:#8cd8ff}table{width:100%;background:#17283a;border-collapse:collapse}td,th{padding:12px;text-align:right;border-bottom:1px solid #344a60}td:first-child,th:first-child{text-align:left}div{overflow:auto}</style>
<small>AKTİFSIGHT / VERİ AJANI 0.24</small><h1>Hafıza aktarımı</h1>''',
        '<h2>'+esc(d['hedef']+' · '+d['durum'])+'</h2>']
    if 'sonuc' in d:
        txt.append('<div><table><tr><th>Kayıt</th><th>Kaynak</th><th>Önceden</th><th>'+('Planlanan' if d['onizleme'] else 'Yeni')+'</th><th>Hedef</th><th>İçerik</th></tr>')
        for name,n,b,a,t,h1,h2 in d['sonuc']:
            txt.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [LABELS[name],n,b,a,t,'Eşit' if h1==h2 else 'Farklı'])+'</tr>')
        txt.append('</table></div>')
    txt.append('<p>Kaynak V0.23 salt okunur açıldı. Önizlemede ekleme yapılmaz. Bu işlem kural onayı veya mevzuat kontrolü oluşturmaz.</p>')
    txt.append('<p>'+esc(d['bitis'])+' · '+esc(d['id'])+'</p></html>')
    p.with_suffix('.html').write_text(''.join(txt),encoding='utf8')
    print(p.with_suffix('.html'))

def execute(root,ms=False,preview=False):
    folder=root/'rapor24'
    folder.mkdir(exist_ok=True)
    check(not folder.is_symlink(),'HEDEF_YOL_HATASI')
    d={'id':uuid.uuid4().hex,'baslangic':moment(),'surum':'0.24','hedef':'MSSQL' if ms else 'SQLite','onizleme':preview,
       'kod_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    stage='KAYNAK'
    try:
        data=source_snapshot(root/'rapor23'/'hafiza23.sqlite3')
        stage='BAGLANTI'
        with closing(connect(folder,ms)) as db:
            stage='AKTARIM'
            d['sonuc']=transfer(db,data,d['id'],ms,preview)
        d['durum']='ONIZLEME' if preview else 'AKTARIM_DOGRULANDI'
    except Stop as e:d['durum']=str(e)
    except Exception as e:
        d['durum']=stage+'_HATASI'
        if e.args and re.fullmatch('[A-Z0-9]{5}',str(e.args[0])):d['sqlstate']=str(e.args[0])
    d['bitis']=moment()
    print(d['hedef'],d['durum'],d.get('sqlstate',''))
    for name,n,b,a,t,*_ in d.get('sonuc',[]):print(LABELS[name],n,'önceden',b,'planlanan' if preview else 'yeni',a,'hedef',t)
    save(folder,d)
    return 0 if 'sonuc' in d else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    opts=parser.add_mutually_exclusive_group()
    opts.add_argument('--mssql-onizle',action='store_true')
    opts.add_argument('--mssql-aktar',action='store_true')
    args=parser.parse_args()
    try:sys.exit(execute(ROOT,args.mssql_onizle or args.mssql_aktar,args.mssql_onizle))
    except (OSError,Stop):sys.exit('Rapor klasörü veya dosya hatası. Hedefe yazılmış olabilir. Tekrar çalıştırarak doğrulayın.')
