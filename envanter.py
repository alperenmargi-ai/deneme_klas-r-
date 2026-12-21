"""AktifSight 0.5 • Ağ ve model çağrısı yapmadan yerel arşivi incele."""
import re,sqlite3,io,json,html,uuid,sys
from contextlib import closing
from pathlib import Path
from pypdf import PdfReader
from izle import TEBLIGLER,ROOT,sha,now,label,check_law,norm,safe
from kapsam import drafts
keys=[*TEBLIGLER,'Rehber']
# 21.12.2026 test kopyalarının karşılaştırma listesi. Yeni sürümlerde yeniden teyit gerekir.
def expected(k):
    if k=='Rehber':
        a=['TANIMLAR']
        for i,n in enumerate([7,0,0,10,6,12,9,6,8,0,0,5,0,0],1):
            a.append(str(i))
            a.extend(f'{i}.{j}' for j in range(1,n+1))
        count=4
    else:
        end,tmp,count,add={'Teblig':(39,4,4,[]),'Teblig-BYF':(25,2,5,[]),
            'Teblig-GYF':(37,2,4,['12/A','18/A']),'Teblig-GSYF':(35,2,4,['12/A','12/B'])}[k]
        a=list(map(str,range(1,end+1)))+add+[f'GEÇİCİ {i}' for i in range(1,tmp+1)]
    return a+[f'EK {i}' for i in range(1,count+1)]
def split(k,pages):
    guide=k=='Rehber'
    lines=[(p,' '.join(s.split())) for p,t in enumerate(pages,1) for s in t.splitlines() if s.strip()]
    notes=[];marks=[];active=not guide; annex=False; main=0
    if guide:
        toc={m[1] for _,s in lines[:next((i for i,(_,s) in enumerate(lines) if s=='TANIMLAR'),0)] if (m:=re.match(r'^(\d+\.\d+)\.\s*[(A-ZÇĞİÖŞÜ]',s))}
    for i,(p,s) in enumerate(lines):
        if guide and s=='TANIMLAR':
            active=True;marks.append((i,s,s));continue
        if not active:continue
        m=re.fullmatch(r'EK\s*[/–-]\s*(\d+)',s)
        if m:
            annex=True;marks.append((i,'EK '+m[1],lines[i+1][1] if i+1<len(lines) else s));continue
        if annex:continue
        if guide:
            m=re.match(r'^(\d+)(?:\.(\d+))?\.\s*([(A-ZÇĞİÖŞÜ].*)',s)
            if not m:continue
            n=int(m[1])
            if not m[2]:
                if n!=main+1 or (n==6 and 'Katılma Pay' not in s):continue
                main=n
            elif n!=main:
                notes.append(f'Başlık sırası incelensin, s.{p} · {s[:60]}');continue
            marks.append((i,m[1]+('.'+m[2] if m[2] else ''),m[3]))
        else:
            m=re.match(r'^((?:GEÇİCİ |EK )?)MADDE (\d+(?:/[A-ZÇĞİÖŞÜ])?)\s*[–—‒−-]',s)
            if not m:
                if 'MADDE ' in s:notes.append(f'Madde işareti incelensin s.{p} · {s[:60]}')
                continue
            j=i-1
            if j>=1 and re.match(r'^III\. KISIM',lines[j][1]):j-=1
            if j<0 or re.match(r'^III\. KISIM|^\d+$',lines[j][1]) or lines[j][1].endswith('.'):j=i
            marks.append((j,m[1]+m[2],lines[j][1] if j<i else ('Geçici madde' if m[1] else 'Başlık teyit edilmeli')))
    ids=[m[1] for m in marks]
    if guide:
        body={i for i in ids if '.' in i}
        if toc!=body:notes.append('Rehber iki düzeyli başlıkları incelensin '+str(sorted(toc^body)))
    for group,values in [('Eksik',set(expected(k))-set(ids)),('Yeni',set(ids)-set(expected(k))),('Tekrar',{i for i in ids if ids.count(i)>1})]:
        if values:notes.append(group+' · '+', '.join(sorted(values)))
    parts=[]
    for index,(a,num,title) in enumerate(marks):
        b=marks[index+1][0] if index+1<len(marks) else len(lines)
        text='\n'.join(x for _,x in lines[a:b])
        tags=[]
        for name,rx in [('Yürürlük','yururlu'),('Geçiş','gecici madde|uyum sagla'),('Mülga ifadesi','mulga|yururlukten kaldir'),('Oran','%|yuzde'),('İstisna','haric|muaf|uygulanmaz|istisna')]:
            if re.search(rx,norm(text)):tags.append(name)
        parts.append(dict(no=num,baslik=title,sayfa=[lines[a][0],lines[max(a,b-1)][0]],metin=text,
            etiket=tags,sha256=sha(text.encode()),taslak=[]))
    start=marks[0][0] if marks else len(lines)
    return parts,notes,'\n'.join(s for _,s in lines[:start])

def build(folder):
    dbfile=folder/'arsiv.sqlite'
    if not dbfile.exists():
        print('izleme/arsiv.sqlite bulunamadı. Önce python kapsam.py çalıştırın.');return 2
    baseline=json.loads((Path(__file__).with_name('surumler.json')).read_text(encoding='utf8'))
    run=uuid.uuid4().hex
    result=dict(zaman=now(),run=run,belgeler=[],kontrol_calisti=False,yururluk_teyit=False)
    ok={};dest=folder/'envanter_pdf';dest.mkdir(exist_ok=True)
    with closing(sqlite3.connect(dbfile.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('begin')
        for k in keys+['SPK-2026-91']:
            row=db.execute('select stamp,url,hash,raw from archive where name=? order by id desc limit 1',(k,)).fetchone()
            ev=db.execute("select stamp,status from events where name=? and status not in ('FON_ADAYI','MADDE_RAPORU','TEKRAR_DENEME') order by id desc limit 1",(k,)).fetchone()
            bad=not ev or ev[1] not in ('OKUNDU','ARSIV','AYNI','ILK_KAYIT','METIN_FARKI','DOSYA_VEYA_ADRES_FARKI')
            if k=='SPK-2026-91':
                if row and not bad and sha(row[3])==row[2]:ok[k]=row[2]
                continue
            d=dict(kod=k,ad=label(k) if k!='Rehber' else 'Yatırım Fonlarına İlişkin Rehber',maddeler=[],uyari=[],son_olay=ev)
            result['belgeler'].append(d)
            if bad:d['uyari'].append('Son erişim teyitsiz. Eski kopya olabilir.')
            if not row:d['uyari'].append('Arşiv kaydı yok');continue
            stamp,url,h,raw=row
            d.update(kayit=stamp,sha256=h)
            try:
                if sha(raw)!=h:raise ValueError('HASH')
                d['url']=safe(url)
                if baseline[k]!=h:d['uyari'].append('Farklı belge sürümü. Başlık listesini yeniden doğrulayın.')
                pages=[p.extract_text() or '' for p in PdfReader(io.BytesIO(raw)).pages]
                if not pages:raise ValueError('PDF')
                if k in TEBLIGLER:check_law(k,pages[0])
                elif 'yatirim fonlarina iliskin rehber' not in norm(pages[0]):raise ValueError('KIMLIK')
                for i,s in enumerate(pages,1):
                    if not s.strip():d['uyari'].append(f'Boş veya okunamayan sayfa {i}')
                parts,w,prefix=split(k,pages)
                path=dest/(k+'_'+h+'.pdf')
                if not path.exists():
                    with path.open('xb') as f:f.write(raw)
                if sha(path.read_bytes())!=h:raise ValueError('YEREL_HASH')
                d.update(maddeler=parts,on_metin=prefix,sayfa=len(pages),dosya='envanter_pdf/'+path.name)
                d['uyari'].extend(w)
                if not d['uyari']:ok[k]=h
            except Exception as e:d['uyari'].append('İşlenemedi · '+str(e)[:100])
            print(k,len(d['maddeler']),d['uyari'],flush=True)
    result['taslaklar']=drafts(ok)
    for d in result['belgeler']:
        for part in d['maddeler']:
            for c in result['taslaklar']:
                target={'Rehber':'4.3' if c['id'].startswith('SF') else '6.3','Teblig':'17'}
                if d['kod'] in c['kaynaklar'] and target.get(d['kod'])==part['no']:part['taslak'].append(c['id'])
    save(folder,result)
    return 2 if any(d['uyari'] for d in result['belgeler']) else 0

def save(folder,r):
    e=lambda x:html.escape(str(x))
    allparts=[p for d in r['belgeler'] for p in d['maddeler']]
    total=len(allparts);pending=sum(not p['taslak'] for p in allparts)
    out=folder/('envanter_'+r['run'])
    out.with_suffix('.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    page="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AktifSight · Madde envanteri</title>
<style>body{margin:auto;max-width:1100px;padding:24px;background:#0b121c;color:#e4edf9;font:16px/1.55 system-ui}b,a{color:#80caff}strong{color:#ffcf85}small{color:#a8bcd3}details,article,nav{background:#152338;border:1px solid #253850;border-radius:9px;margin:7px 0;padding:12px;overflow-wrap:anywhere}summary{cursor:pointer}nav{position:sticky;top:0;background:#102039}input,select{background:#0b121c;border:1px solid #55718f;color:white;font:inherit;margin:4px;padding:7px;border-radius:6px;max-width:95%}pre{white-space:pre-wrap;font:inherit}h2{margin-top:35px}section{scroll-margin-top:130px}</style>
<b>AktifSight &nbsp; / &nbsp; Aktif Portföy &nbsp; · &nbsp; 0.5</b><h1>Madde envanteri</h1>"""
    page+=f"""<small>{e(r['zaman'])} · {e(r['run'])}</small>
    <h2>{total} bölüm &nbsp; · &nbsp; {pending} taslaksız &nbsp; · &nbsp; 0 kontrol çalıştı</h2>
    <strong>Yerel arşiv görüntüsü · Güncellik ve yürürlük teyidi yapılmadı</strong>
    <p>Başlık sayısına ekler, geçici maddeler ve Rehber tanımları dahildir. Bir başlıkta birden çok yükümlülük olabilir. Taslağı olmayan her bölüm kontrol gerektirmeyebilir. Etiketler metinde geçen sözcükleri gösterir. Mülga ifadesi yalnız bir fıkrayla ilgili olabilir.</p>"""
    for d in r['belgeler']:
        ev=d['son_olay'] or ('—','—')
        page+=f"""<article><a href="#{d['kod']}">{e(d['ad'])}</a> · {len(d['maddeler'])} bölüm<br><small>Son olay · {e(ev[0])} · {e(ev[1])}</small>"""
        for warn in d['uyari']:page+='<br><strong>'+e(warn)+'</strong>'
        page+='</article>'
    page+='<h2>Pilot kontrol taslakları</h2>'
    if not r['taslaklar']:page+='<p>Bu arşivde kaynak koşullarını karşılayan taslak yok.</p>'
    for c in r['taslaklar']:
        page+=f"""<details><summary>{e(c['id'])} · {e(c['ad'])}</summary><p>{e(c['dayanak'])} · {e(c['karar'])}</p>{e(c['test'])}<p>Gerekli veri · {e(c['veri'])}</p></details>"""
    page+="""<nav><input id="q" placeholder="Madde, metin veya SF-01" aria-label="Arama"><select id="filter" aria-label="Filtre"><option>Hepsi</option><option>Taslaksız</option><option>Taslaklı</option><option>Yürürlük</option><option>Geçiş</option><option>Mülga ifadesi</option><option>Oran</option><option>İstisna</option></select> <b id="num"></b></nav>"""
    for d in r['belgeler']:
        page+=f"""<section id="{d['kod']}"><h2>{e(d['ad'])}</h2>"""
        if 'dosya' in d:
            page+=f"""<p><a href="{d['dosya']}">Arşiv PDF</a> · {d['sayfa']} sayfa · Kayıt {e(d['kayit'])}</p><small>SHA-256 · {e(d['sha256'])}</small><details><summary>İlk başlık öncesindeki metin</summary><pre>{e(d['on_metin'])}</pre></details>"""
        for p in d['maddeler']:
            a,b=p['sayfa'];ids=', '.join(p['taslak']) or 'Taslak yok'
            tags=p['etiket']+['Taslaklı' if p['taslak'] else 'Taslaksız']
            page+=f"""<details class="item" data-tags="{e('|'.join(tags))}"><summary><b>{e(p['no'])}</b> · {e(p['baslik'])}<br><small>s. {a}–{b} · {e(ids)} · {e(' · '.join(p['etiket']))}</small></summary><a href="{d['dosya']}#page={a}">PDF sayfasına git</a><pre>{e(p['metin'])}</pre></details>"""
        page+='</section>'
    page+="""<script>
const q=document.querySelector('#q'),f=document.querySelector('#filter');
function search(){let n=0;const term=q.value.toLocaleLowerCase('tr').trim();
for(const row of document.querySelectorAll('.item')){
row.hidden=!(row.textContent.toLocaleLowerCase('tr').includes(term)&&(f.value==='Hepsi'||row.dataset.tags.split('|').includes(f.value)));
if(!row.hidden)n++}
document.querySelector('#num').textContent=n+' bölüm'}
q.oninput=f.onchange=search;search()
</script></html>"""
    for p in (out.with_suffix('.html'),folder/'envanter.html'):p.write_text(page,encoding='utf8')
    print(folder/'envanter.html')

if __name__=='__main__':sys.exit(build(ROOT/'izleme'))
