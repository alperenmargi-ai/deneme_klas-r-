"""AktifSight 0.4.1 • Kaynak mutabakatı. Yalnız kamuya açık belgeler."""
from urllib.parse import urljoin
from izle import (TEBLIGLER,label,check_law,now,TR,ROOT,GUIDE,LAW,RG,safe,sha,items,guide_link,bulletin_url,
                  get,Links,norm,db_at,change,gazette,pdf,HTTPError)
from contextlib import closing
from pathlib import Path
import argparse,datetime as dt,json,html,re,uuid,sys,time

G='f369a69eff2d7f0b6d40e306e65a16e33b9bda5cee9f10df115d0fff6be0c861'
B='cdc7d7797dcf50b0059b574c662c70c811d0d3c636f5a28bd06d7faef070e2ad'
T='9b665a757616e2bfe7d632afe09a379f8810a50b59d37045126099083c5a5739'
# Sadece incelenen tam sürümler için elle tanımlanmış eşleme
def drafts(ok):
    if ok.get('Rehber')!=G:return []
    refs=['Rehber']
    cards=[]
    def add(code,article,title,test,fields,sources):
        cards.append(dict(id=code,dayanak=article,karar='15.12.2026 · 95/2222',
            yururluk=None,kaynaklar={k:ok[k] for k in sources},ad=title,test=test,veri=fields,
            durum='TASLAK',calisti=False))
    note=' 15.12.2026 itibarıyla ihraç edilmiş serbest özel fonlar için son uyum tarihi 31.01.2027. Geçiş durumu ayrıca incelenir.'
    add('SF-01','4.3/2-c · s.36','Serbest özel fon • tek fon',
        'Unvanında özel ibaresi bulunan serbest fon için aynı ihraççının sermayesinde pay > %10 veya tüm oy haklarında pay > %10.'+note,
        'Fon türü, unvan, ihraç tarihi, ihraççı, eldeki pay ve oy, toplam sermaye ve oy, değerleme günü',refs)
    if ok.get('SPK-2026-91')==B and ok.get('Teblig')==T:
        add('SF-02','4.3/2-c · s.36 / III-52.1 m.17/2 / 2026/91 s.4','Tüm fonlar • toplu pay',
            'Aynı yönetici ve kurucuya bağlı tüm fonları ihraççı bazında topla. Serbest özel fonları da dahil et. Sermaye payı > %20 veya oy payı > %20.'+note,
            'SF-01 alanları, yönetici, kurucu ve tam fon listesi',refs+['SPK-2026-91','Teblig'])
    add('KP-01','6.3 · s.46','Pay bölünmesi veya birleştirmesi • izin',
        'İşlem türü ve fonla eşleşen Kurul iznini ara. Kanıt yoksa incelemeye ayır.',
        'Fon, işlem, Kurul izin belgesi ve tarihleri',refs)
    add('KP-02','6.3 · s.46','Pay bölünmesi veya birleştirmesi • bildirim',
        'KAP ve kurucunun seçtiği diğer yöntemlerle yatırımcı bilgilendirmesinin işlemden en az 10 iş günü önce yapılmasını kontrol et.',
        'İşlem günü, KAP ve diğer bildirim kayıtları, iş günü takvimi',refs)
    return cards

def verify(k,b):
    s=pdf(b)
    if not s:raise ValueError('METIN_OKUNAMADI')
    h=norm(s[:2200])
    if k in TEBLIGLER:check_law(k,s)
    if k=='Rehber' and 'yatirim fonlarina iliskin rehber' not in h:raise ValueError('KIMLIK')
    if k.startswith('SPK-'):
        _,y,n=k.split('-')
        if not re.search(rf'\b{y}\s*[/\-]\s*0*{n}\b',h) or 'bulten' not in h:raise ValueError('KIMLIK')
    return s

def scan(folder,fetch=get,date=None,limit=0,refresh=False):
    date=date or dt.datetime.now(TR).date()
    y=date.year
    run=uuid.uuid4().hex
    rows=[];issues=[];ok={};links={};dates={}
    with closing(db_at(folder)) as db:
        def record(k,url,status,err='',digest='',delta='',detail=''):
            row=dict(kaynak=k,baslik=label(k),adres=url,durum=status,saat=now(),hata=err,sha256=digest,
                     fark=delta,detay=detail,liste_tarihi=dates.get(k,''))
            rows.append(row)
            db.execute('insert into events(run,stamp,name,status,detail) values(?,?,?,?,?)',
                       (run,row['saat'],k,status,json.dumps(row,ensure_ascii=False)))
            db.commit()
            print(k,status,err,flush=True)
        def error(k,u,e):
            db.rollback()
            msg='HTTP '+str(e.code) if isinstance(e,HTTPError) else type(e).__name__
            if type(e)==ValueError:msg+=' '+str(e)[:100]
            record(k,u,'HATA',msg)
        def index(k,u,parse):
            try:
                b=fetch(u);v=parse(b)
                change_status,_=change(db,k,u,b,str(v))
                record(k,u,'SAYFA',digest=sha(b),delta=change_status,detail=v if k.startswith('RG-') else '')
                return v
            except Exception as e:error(k,u,e)
        def document(k,u,allow=True,cache=False):
            try:
                recent=db.execute("select status from events where name=? and status in ('HATA','KARANTINA','OKUNDU','ARSIV') order by id desc limit 1",(k,)).fetchone()
                if recent and recent[0] in ('HATA','KARANTINA') and not allow:
                    record(k,u,'YENIDEN_DENEME_BEKLIYOR');return False
                if cache and (not recent or recent[0] in ('OKUNDU','ARSIV')):
                    last=db.execute('select url,hash,raw,txt from archive where name=? order by id desc limit 1',(k,)).fetchone()
                    if last and last[0]==u and last[3]:
                        if sha(last[2])!=last[1]:raise ValueError('ARSIV_HASH')
                        if verify(k,last[2])!=last[3]:raise ValueError('ARSIV_METIN')
                        ok[k]=last[1];record(k,u,'ARSIV',digest=last[1]);return False
                if not allow:
                    record(k,u,'BEKLIYOR');return False
                b=fetch(u)
                try:s=verify(k,b)
                except ValueError as e:
                    if b.startswith(b'%PDF-'):
                        change(db,'Karantina-'+k,u,b,'')
                        record(k,u,'KARANTINA',str(e),sha(b));return True
                    raise
                d,_=change(db,k,u,b,s)
                ok[k]=sha(b)
                candidate=k.startswith('SPK-') and any(x in norm(s) for x in ['yatirim fon','serbest fon','iii-52','i-spk.52','portfoy yonet'])
                record(k,u,'OKUNDU',digest=sha(b),delta=d,detail='Fon anahtar sözcüğü bulundu' if candidate else '')
            except Exception as e:error(k,u,e)
            return True
        for k,(_,_,url) in TEBLIGLER.items():document(k,url)
        u=index('RehberSayfasi',GUIDE,guide_link)
        if u:document('Rehber',u)
        else:record('Rehber',GUIDE,'BAGLI_KAYNAK_EKSIK')
        index('RG-'+str(date),RG,lambda b:gazette(b,date))
        days={x[0][3:] for x in db.execute("select distinct name from archive where name glob 'RG-????-??-??'")}
        missing=[str(date-dt.timedelta(days=j)) for j in range((date-dt.date(y,1,1)).days+1)
                 if str(date-dt.timedelta(days=j)) not in days]
        base=bulletin_url(y)
        def parse(b):
            found=items(b,y)
            for uri,title in Links(b).links:
                m=re.search(rf'{y}\s*[/–-]\s*(\d+)',title)
                if 'bulten no' in norm(title) and (not m or '.pdf' not in uri.lower()):
                    issues.append('Çözümlenemeyen liste satırı '+title[:130])
                if m and '.pdf' in uri.lower():
                    n=int(m[1])
                    if found[n]!=safe(urljoin(base,uri)):
                        issues.append('Aynı numarada farklı adres '+str(n))
                    dates[f'SPK-{y}-{n}']=re.split('Yayımlanma|Yayınlanma',title)[-1].strip(' :')
            return found
        def page(i):
            u=base if i==1 else base+'?s='+str(i)
            def inspect(b):
                nums=[int(m[1]) for a,t in Links(b).links if (m:=re.search(r'[?&]s=(\d+)',a))]
                return parse(b),min(max(nums+[1]),50)
            result=index(f'Dizin-{y}-{i}',u,inspect)
            if not result:return i
            found,last=result
            if set(found)&set(links):issues.append('Sayfalarda yinelenen bülten numarası')
            links.update(found)
            return last
        last=page(1);i=2
        while i<=last:
            last=max(last,page(i));i+=1
        prior=[int(k.split('-')[-1]) for k, in db.execute("select distinct name from events where name like ?",(f'SPK-{y}-%',)) if k.split('-')[-1].isdigit()]
        top=max([0,*prior,*links])
        if top>2000:issues.append('Beklenmeyen bülten numarası');top=2000
        used=0
        for n in range(top,0,-1):
            k=f'SPK-{y}-{n}'
            if n not in links:record(k,base,'LISTEDE_YOK');continue
            latest=n==max(links)
            if document(k,links[n],latest or used<limit,not latest and not refresh) and not latest:
                used+=1
                if fetch is get:time.sleep(.4)
        if not top:issues.append('Yıllık liste belirlenemedi')
    if ok.get('Rehber')!=G:issues.append('Rehber sürümü eşleşmedi. Kontrol taslakları bağlanmadı.')
    if not any(c['id']=='SF-02' for c in drafts(ok)):issues.append('SF-02 için üç kaynak birlikte eşleşmedi.')
    data=dict(run=run,zaman=now(),yil=y,kapsam_tam=False,kaynaklar=rows,uyarilar=issues,
              rg_kaydi_olmayan_gunler=missing,taslaklar=drafts(ok),calistirilan=0)
    render(folder,data)
    return data

GOOD={'OKUNDU','ARSIV','SAYFA'}
def render(folder,d):
    rows=d['kaynaklar'];cards=d['taslaklar']
    esc=lambda x:html.escape(str(x))
    notes=d['uyarilar']
    problems=[r for r in rows if r['durum'] not in GOOD]
    bs=[r for r in rows if r['kaynak'].startswith('SPK-')]
    count=sum(r['durum'] in GOOD for r in bs)
    miss=d['rg_kaydi_olmayan_gunler']
    status_counts={s:sum(r['durum']==s for r in bs) for s in sorted(set(r['durum'] for r in bs))}
    d['bulten_durumlari']=status_counts
    out=folder/('kapsam_'+d['run'])
    out.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    page="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AktifSight | Kapsam</title>
<style>body{background:#0b121c;color:#dfebfc;max-width:1140px;margin:3% auto;padding:16px;font:16px/1.55 system-ui}
b,a,summary{color:#86ceff}summary{cursor:pointer}section,details{padding:16px;background:#142235;margin:10px 0;border-radius:10px;overflow-wrap:anywhere}
strong{color:#ffcc80}small{color:#b1c4db}h2{margin-top:32px}span{display:inline-block;padding:12px;background:#1e344e;margin:4px;border-radius:8px}p{white-space:pre-wrap}</style>
<b>AktifSight / Aktif Portföy &nbsp; · &nbsp; 0.4.1</b><h1>Mevzuat kapsamı ve kontrol dayanakları</h1>"""
    page+=f"<small>{esc(d['zaman'])} · {esc(d['run'])}</small>"
    page+=f"<p><strong>Kısmi kapsam · Yürürlük teyidi yapılmadı</strong></p><span>{d['yil']} bülten PDF’leri &nbsp; {count} / {len(bs) if bs else '?'}</span><span>{len(problems)} eksik veya bekleyen kayıt</span><span>{len(cards)} kontrol taslağı</span><span>0 kontrol çalıştı</span>"
    page+="<p>"+' · '.join(f'{k} {v}' for k,v in status_counts.items())+"</p>"
    page+="<p>Rakamlar kaynak erişimini gösterir. Portföy verisi kullanılmadı. Listelenmeyen hükümler, geçmiş yıllar, mükerrer sayılar, fon bazlı izahnameler, içtüzükler, KAP ve diğer düzenlemeler ayrıca araştırılmalıdır.</p>"
    laws=[r for r in rows if r['kaynak'] in TEBLIGLER]
    page+=f"<h2>Fon tebliğleri · {sum(r['durum']=='OKUNDU' for r in laws)} / {len(TEBLIGLER)} okundu</h2>"
    for r in laws:
        page+=f"""<section><a href="#{esc(r['kaynak'])}">{esc(r['baslik'])}</a><br>{esc(r['durum'])} · {esc(r['fark'])} {esc(r['hata'])}</section>"""
    page+="<h2>Takip gerektirenler</h2>"+''.join('<p><strong>'+esc(n)+'</strong></p>' for n in notes)
    for r in problems:
        if r['durum']!='BEKLIYOR':page+='<p>'+esc(r['kaynak']+' · '+r['durum']+' '+r['hata'])+'</p>'
    page+=f"<details><summary>Resmî Gazete · yıl başından itibaren {len(miss)} gün için arşiv kaydı yok</summary>Bu tarihler yayın yapıldığı anlamına gelmez. Günlük ana sayfada yalnız başlık filtresi uygulanır. Tam metinler incelenmedi.<p>{esc(', '.join(miss))}</p></details>"
    page+="<h2>Kontrol taslakları</h2><p>Önceden tanımlanan pilot eşlemeler yalnızca incelenen dosya sürümleriyle gösterilir. Tüm maddelerden otomatik kural çıkarımı yapılmadı. Eksik veri uygunluk kanıtı sayılmaz.</p>"
    for c in cards:
        page+=f"""<section id="{c['id']}"><b>{c['id']} · {esc(c['ad'])}</b><br><small>{esc(c['karar'])} · {esc(c['dayanak'])}</small><p>{esc(c['test'])}</p>Gerekli veri · {esc(c['veri'])}<p>"""+' &nbsp; '.join(f'<a href="#{k}">{k}</a>' for k in c['kaynaklar'])+"</p><strong>Taslak · çalıştırılmadı</strong></section>"
    page+='<h2>Kaynak kayıtları</h2><p>ARSIV daha önce indirilen kopyayı gösterir. Uzak dosya tekrar kontrol edilmedi. Liste tarihi SPK sayfasından alınır ve yürürlük tarihi değildir. Ayrıntılar için satırı açın.</p>'
    for r in rows:
        k=r['kaynak']; ids=', '.join(c['id'] for c in cards if k in c['kaynaklar']) or 'Bağlı kontrol yok'
        page+=f"""<details id="{esc(k)}"><summary>{esc(label(k))} · {esc(r['durum'])} · {esc(r['fark'])} {esc(r['liste_tarihi'])} · {ids}</summary>
        <a href="{esc(r['adres'])}">Resmî kaynak</a> · {esc(r['saat'])}<p>{esc(r['detay'])} {esc(r['hata'])}</p><small>SHA-256 · {esc(r['sha256'] or '—')}</small></details>"""
    page+='</html>'
    out.with_suffix('.html').write_text(page,encoding='utf8')
    (folder/'kapsam.html').write_text(page,encoding='utf8')
    print(folder/'kapsam.html')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--adet',type=int,default=0,help='Son bülten dışında indirilecek en fazla eski PDF')
    p.add_argument('--yenile',action='store_true',help='Arşiv yerine yeniden indir. Tam turda yeterli adet seçin.')
    args=p.parse_args()
    if not 0<=args.adet<=500:p.error('0–500 arası adet seçin')
    d=scan(ROOT/'izleme',limit=args.adet,refresh=args.yenile)
    sys.exit(2 if d['uyarilar'] or any(r['durum'] not in GOOD for r in d['kaynaklar']) else 0)
