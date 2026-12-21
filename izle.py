"""AktifSight | mevzuat izleme 0.4.1. Python 3.10+"""
import argparse, datetime as dt, difflib, hashlib, html, io, json, re, sqlite3, sys, unicodedata, uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote, unquote
from urllib.request import build_opener, HTTPRedirectHandler, Request
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from contextlib import closing
ROOT=Path(__file__).resolve().parent
TR=dt.timezone(dt.timedelta(hours=3))
def now():return dt.datetime.now(TR).isoformat(timespec="seconds")
RG="https://www.resmigazete.gov.tr/"
GUIDE="https://spk.gov.tr/kurumlar/fonlar/yatirim-fonlari/menkul-kiymet-yatirim-fonlari/duzenlemeler/rehber"
LAW="https://mevzuat.spk.gov.tr/api/Mevzuat/File/167"
TEBLIGLER={
    "Teblig":("III-52.1","Yatırım Fonlarına",LAW),
    "Teblig-BYF":("III-52.2","Borsa Yatırım Fonlarına",LAW.rsplit("/",1)[0]+"/168"),
    "Teblig-GYF":("III-52.3","Gayrimenkul Yatırım Fonlarına",LAW.rsplit("/",1)[0]+"/222"),
    "Teblig-GSYF":("III-52.4","Girişim Sermayesi Yatırım Fonlarına",LAW.rsplit("/",1)[0]+"/170"),
}
def label(k):
    if k not in TEBLIGLER:return k
    code,title,_=TEBLIGLER[k]
    return code+" · "+title+" İlişkin Esaslar Tebliği"
def check_law(k,s):
    code,title,_=TEBLIGLER[k]
    expected=norm(title+" İlişkin Esaslar Tebliği ("+code+")")
    if expected not in norm(s[:500]):raise ValueError("Tebliğ kimliği eşleşmedi "+code)
HOSTS={"www.resmigazete.gov.tr","resmigazete.gov.tr","spk.gov.tr","www.spk.gov.tr","mevzuat.spk.gov.tr"}
def safe(url):
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in HOSTS or u.username is not None or u.port not in (None,443):
        raise ValueError("Kaynak kapsam dışında")
    return quote(url.split("#")[0],safe="/:?=%&+,-._~")
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,safe(newurl))
def get(url):
    with build_opener(Redirect).open(Request(safe(url),headers={"User-Agent":"RegulationMonitor/0.1"}),timeout=40) as r:
        if r.status!=200:raise ValueError("Eksik HTTP yanıtı")
        raw=r.read(20000001)
        if not raw or len(raw)>20000000:raise ValueError("Boyut hatası")
        return raw
def norm(s):
    return " ".join(unicodedata.normalize("NFKD",s.lower()).replace("ı","i").encode("ascii","ignore").decode().split())
class Links(HTMLParser):
    def __init__(self,raw):
        super().__init__()
        self.links=[];self.href=None;self.all=[]
        self.feed(raw.decode("utf-8-sig"))
    def handle_starttag(self,t,attrs):
        if t=="a": self.href=dict(attrs).get("href");self.buf=[]
    def handle_data(self,s):
        self.all.append(s)
        if self.href:self.buf.append(s)
    def handle_endtag(self,t):
        if t=="a" and self.href:
            self.links.append((self.href," ".join(" ".join(self.buf).split())))
            self.href=None
def pdf(raw):
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:raise ValueError("PDF doğrulanamadı")
    try:
        from pypdf import PdfReader
        pages=[" ".join((p.extract_text() or "").split()) for p in PdfReader(io.BytesIO(raw)).pages]
        return "\n".join(pages) if pages and all(pages) else ""
    except Exception:return ""
def bulletin_url(year):return f"https://spk.gov.tr/spk-bultenleri/{year}-yili-spk-bultenleri"
def items(raw,year):
    found={}
    for uri,title in Links(raw).links:
        m=re.search(rf"{year}\s*[/–-]\s*(\d+)",title)
        if m and ".pdf" in uri.lower():found[int(m[1])]=safe(urljoin(bulletin_url(year),uri))
    if not found:raise ValueError("Bülten listesi boş")
    return found
def guide_link(raw):
    links={safe(urljoin(GUIDE,u)) for u,t in Links(raw).links if "yatirim fonlarina iliskin rehber" in norm(t) and ".pdf" in u.lower()}
    if len(links)!=1:raise ValueError("Rehber adresi belirsiz")
    return links.pop()
def gazette(raw,today):
    htmlpage=Links(raw)
    text=norm(" ".join(htmlpage.all))
    mo="ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()[today.month-1]
    if not re.search(rf"\b0?{today.day} {mo} {today.year} tarihli",text):raise ValueError("Güncel sayı doğrulanamadı")
    if not any(today.strftime("%Y%m%d")+"-" in u for u,t in htmlpage.links):raise ValueError("Eksik liste")
    lines=[t+" "+safe(urljoin(RG,u)) for u,t in htmlpage.links if any(k in norm(t) for k in ("sermaye piyasasi","yatirim fon","iii-52","portfoy yonet","i-spk","menkul kiymet")) and u.startswith(("/","https:","eskiler"))]
    return "\n".join(lines) or "Baslik filtresinde eslesme yok"
def sha(b):return hashlib.sha256(b).hexdigest()
def db_at(path):
    path.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(path/"arsiv.sqlite",timeout=10)
    db.executescript("""CREATE TABLE IF NOT EXISTS archive(id INTEGER PRIMARY KEY, name TEXT, stamp TEXT, url TEXT, hash TEXT, raw BLOB, txt TEXT);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run TEXT, stamp TEXT, name TEXT, status TEXT, detail TEXT);""")
    return db
def previous(db,key):
    return db.execute("select hash,txt,url from archive where name=? order by id desc limit 1",(key,)).fetchone()
def change(db,key,url,raw,txt):
    old=previous(db,key);h=sha(raw)
    if key.startswith("RG-") and old and old[1]==txt and old[2]==url:
        return "BASLIKLAR_AYNI","Filtrelenen başlık ve bağlantılar aynı. Tam metinler taranmadı. Sayfa SHA-256: "+h
    if old and old==(h,txt,url):return "AYNI",""
    db.execute("insert into archive(name,stamp,url,hash,raw,txt) values(?,?,?,?,?,?)",(key,now(),url,h,raw,txt))
    if not old:return "ILK_KAYIT",url
    if txt and old[1]==txt:return "DOSYA_VEYA_ADRES_FARKI",url
    if not txt or not old[1]:return "KIYAS_GEREKLI",url
    def lines(s):return re.split(r"\n|(?<=\.)\s+(?=[A-ZÇÖŞİÜĞ0-9(])",s)
    diff=difflib.unified_diff(lines(old[1]),lines(txt),"eski","yeni",n=1)
    return "METIN_FARKI",url+"\n"+"\n".join(diff)
def monitor(folder,fetch=get,today=None):
    today=today or dt.datetime.now(TR).date()
    year=today.year
    run=uuid.uuid4().hex
    events=[]
    with closing(db_at(folder)) as db:
        def event(key,status,note=""):
            db.execute("insert into events(run,stamp,name,status,detail) values(?,?,?,?,?)",(run,now(),key,status,note))
            db.commit()
            events.append(dict(source=key,status=status,detail=note))
            print(key,status,flush=True)
        def save(key,url,raw,txt):
            status,note=change(db,key,url,raw,txt)
            if not txt:
                status="METIN_OKUNAMADI"
                note="PDF arşivlendi. Metni manuel kontrol edin. "+url
            event(key,status,note)
            if key=="Rehber" and status=="METIN_FARKI":
                try:
                    from fark import compare
                    older=db.execute("select raw from archive where name='Rehber' order by id desc limit 1 offset 1").fetchone()[0]
                    name="fark_"+run+".html"
                    keys=compare(older,raw,folder/name)
                    event("Rehber","MADDE_RAPORU",name+" | "+", ".join(keys))
                except Exception as exc:
                    event("Rehber","KAPSAM_UYARISI","Madde ayrıştırma hatası: "+type(exc).__name__)
        def failed(key,exc):
            db.rollback()
            detail=type(exc).__name__
            if isinstance(exc,HTTPError):detail+=" "+str(exc.code)
            if type(exc) is ValueError:detail+=" "+str(exc)[:90]
            event(key,"KAYNAK_HATASI",detail)
        def document(name,url,raw):
            txt=pdf(raw)
            if name in TEBLIGLER and txt:check_law(name,txt)
            if name=="Rehber" and txt and "yatirim fonlarina" not in norm(txt[:1800]):
                raise ValueError("Beklenen başlık yok")
            save(name,url,raw,txt)
        urls={**{k:v[2] for k,v in TEBLIGLER.items()},"Rehber":GUIDE,"Bulten":bulletin_url(year),"RG":RG}
        with ThreadPoolExecutor(4) as pool:
            future={k:pool.submit(fetch,url) for k,url in urls.items()}
            for key,url in urls.items():
                try:
                    try:raw=future[key].result()
                    except (TimeoutError,ConnectionError) as err:
                        event(key,"TEKRAR_DENEME",type(err).__name__)
                        raw=fetch(url)
                    if key=="Rehber":
                        address=guide_link(raw)
                        document(key,address,fetch(address))
                    elif key=="Bulten":
                        links=items(raw,year)
                        index=f"BultenListesi-{year}"
                        old=previous(db,index)
                        known={int(n) for n in re.findall(r"^(\d+) ",old[1],re.M)} if old else set()
                        latest=max(links)
                        if known and (latest<max(known) or min(links)>max(known)+1):
                            event(key,"KAPSAM_UYARISI","Liste geriye gitti veya tarama aralığında boşluk var.")
                        save(index,url,raw,"\n".join(f"{n} {links[n]}" for n in sorted(links)))
                        targets={latest}|(set(links)-known if old else set())
                        if old:
                            for n in links:
                                stored=previous(db,f"SPK-{year}-{n}")
                                if stored and links[n]!=stored[2]:targets.add(n)
                        for (source,) in db.execute("SELECT name FROM events WHERE name LIKE ? GROUP BY name HAVING MAX(CASE WHEN status='KAYNAK_HATASI' THEN id ELSE 0 END)=MAX(id)",(f"SPK-{year}-%",)):
                            n=int(source.split("-")[-1])
                            if n in links:targets.add(n)
                        for n in sorted(targets,reverse=True):
                            name=f"SPK-{year}-{n}"
                            try:
                                document(name,links[n],fetch(links[n]))
                                txt=previous(db,name)[1]
                                if events[-1]["status"] not in ("AYNI","METIN_OKUNAMADI") and any(t in norm(txt) for t in ("iii-52.1","yatirim fonlarina iliskin","i-spk.52")):
                                    match=re.search(r"yatırım fonlarına ilişkin|III-52[.]1|i-spk[.]52",txt,re.I)
                                    excerpt=txt[max(0,match.start()-160):match.start()+380] if match else "Metni kontrol edin"
                                    event(name,"FON_ADAYI",links[n]+"\n"+excerpt)
                            except Exception as ex:failed(name,ex)
                    elif key=="RG":
                        txt=gazette(raw,today)
                        name="RG-"+today.isoformat()
                        save(name,url,raw,txt)
                        if not txt.startswith("Baslik") and events[-1]["status"] in ("ILK_KAYIT","METIN_FARKI"):
                            event(name,"FON_ADAYI",txt)
                    else:document(key,url,raw)
                except Exception as exc:failed(key,exc)
    return report(folder,run,events)
def report(folder,run,events):
    extra=[]
    with closing(db_at(folder)) as db:
        for stamp,name,status in db.execute("select stamp,name,status from events where status IN ('FON_ADAYI','METIN_FARKI','MADDE_RAPORU','KAPSAM_UYARISI','KAYNAK_HATASI') order by id desc limit 12"):
            extra.append(html.escape(f"{stamp} · {name} · {status}"))
    errors=any(e["status"] in ("METIN_OKUNAMADI","KAYNAK_HATASI","KAPSAM_UYARISI") for e in events)
    alerts=[e for e in events if e["status"] not in ("AYNI","BASLIKLAR_AYNI","ILK_KAYIT","DOSYA_VEYA_ADRES_FARKI")]
    data=dict(run=run,time=now(),incomplete=errors,alerts=alerts,events=events)
    (folder/(run+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    page="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AktifSight • Mevzuat</title>
<style>body{max-width:960px;margin:5% auto;background:#0c131c;color:#e5eef7;font:16px/1.5 system-ui;padding:16px}
section{background:#162332;margin:12px 0;padding:18px;border-radius:10px}b{color:#75caff}pre{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#adbed0}strong{color:#ffca80}</style>
<b>AktifSight / Aktif Portföy</b><h1>Mevzuat izleme</h1>"""
    page+=f'<small>{data["time"]} · {run[:12]}</small><p><strong>{len(alerts)} inceleme kaydı</strong> · '+("Eksik tarama" if errors else "Planlanan adımlar tamamlandı")+"</p>"
    page+="<p>İlk kayıt karşılaştırma temelidir. Metin farkı hukuki değerlendirme gerektirir. Kontroller değiştirilmedi.</p>"
    for e in events:
        page+="<section><b>"+html.escape(label(e["source"]))+"</b> &nbsp; "+e["status"]+"<pre>"+html.escape(e["detail"])+"</pre></section>"
    if extra:page+="<h2>Son 12 önemli olay</h2><small>Geçmiş kayıtlar, açık alarm sayısını göstermez.</small><p>"+"<br>".join(extra)+"</p>"
    (folder/"sonuc.html").write_text(page+"</html>",encoding="utf8")
    print(folder/"sonuc.html")
    return 2 if errors else 0
def demo():
    folder=ROOT/"ornek"/uuid.uuid4().hex[:10]
    with closing(db_at(folder)) as db:
        events=[]
        for n in (20,20,18):
            txt=f"ÖRNEK · Kurgusal iç limit %{n}."
            status,note=change(db,"Deneme","SENTETIK",txt.encode(),txt)
            events.append(dict(source="Simülasyon",status=status,detail=note))
            print(status)
        db.commit()
    return report(folder,"demo",events)
EXAMPLES=['https://spk.gov.tr/data/6adef9948f95db2330f21fea/Yatırım Fonlarına İlişkin Rehber_26102026.pdf', 'https://spk.gov.tr/data/61e4a3a01b41c60d1404d7d2/Yatırım Fonlarına İlişkin Rehber_17122026.pdf']
def main():
    from fark import compare,sections
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group()
    group.add_argument("--canli",action="store_true")
    group.add_argument("--rehber-ornek",action="store_true")
    group.add_argument("--arsiv",action="store_true")
    p.add_argument("--ai",action="store_true")
    args=p.parse_args()
    if not any((args.canli,args.rehber_ornek,args.arsiv)):
        if args.ai:p.error("--rehber-ornek, --canli veya --arsiv seçin")
        return demo()
    if args.ai:
        from analiz import config,analyze
        try:settings=config()
        except (OSError,ValueError,ImportError):
            print("Ayarları kontrol edin. AKTIFGPT_API_KEY, AKTIFGPT_API_URL (HTTPS), AKTIFGPT_MODEL ve python-dotenv gerekir.")
            return 2
    folder=ROOT/"izleme"
    if args.rehber_ornek:
        mode="ornek"
        urls=[safe(u) for u in EXAMPLES]
        print("İki tarihsel Rehber indiriliyor...",flush=True)
        with ThreadPoolExecutor(2) as pool:a,b=pool.map(get,urls)
        with closing(db_at(ROOT/"tarihsel")) as db:
            for k,u,bts in zip(("Eski","Rehber"),urls,(a,b)):
                change(db,k,u,bts,pdf(bts))
                db.commit()
        output=ROOT/"rehber_ornek.html"
    else:
        if args.canli:
            result=monitor(folder)
            if result or not args.ai:return result
            with closing(db_at(folder)) as db:
                ev=db.execute("select status from events where name='Rehber' order by id desc limit 1").fetchone()
                if not ev or ev[0]!="METIN_FARKI":
                    print("Yeni Rehber metin farkı yok. Model çağrılmadı.")
                    return 0
        mode="arsiv"
        if not (folder/"arsiv.sqlite").exists():
            print("Arşiv yok.");return 2
        with closing(db_at(folder)) as db:
            rows=db.execute("select raw,url,hash,txt from archive where name='Rehber' and txt<>'' order by id desc")
            versions=[]
            for row in rows:
                if not versions or row[3]!=versions[0][3]:versions.append(row)
                if len(versions)==2:break
        if len(versions)<2:
            print("İki farklı Rehber metni gerekiyor. --rehber-ornek --ai kullanın.");return 2
        for raw,url,h,text in versions:
            if sha(raw)!=h:raise ValueError("HASH")
        a,b=[v[0] for v in versions[::-1]]
        urls=[safe(v[1]) for v in versions[::-1]]
        output=folder/"son_karsilastirma.html"
    prepared=(sections(a),sections(b))
    keys=compare(a,b,output,prepared)
    print(output)
    if not args.ai:return 0
    old,new=prepared
    targets=["4.3","6.3"] if args.rehber_ornek else keys
    pair=[(k,old[k],new[k]) for k in targets if k in old and k in new and k in keys]
    if not pair or len(pair)!=len(targets) or len(pair)>6:
        print("Madde sayısı veya kapsam uygun değil. Ham farkı inceleyin. API çağrılmadı.");return 2
    return analyze(a,b,pair,urls,ROOT/"ai_rapor",mode,settings)
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as exc:
        print("İşlem tamamlanamadı:",type(exc).__name__)
        sys.exit(2)
