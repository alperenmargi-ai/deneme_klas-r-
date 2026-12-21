import difflib,html,io,re,hashlib
def sections(raw):
    from pypdf import PdfReader
    pages=PdfReader(io.BytesIO(raw)).pages
    body=[]
    for i,p in enumerate(pages,1):
        s=p.extract_text() or ""
        if i<=6 or "İÇİNDEKİLER" in s:continue
        s=re.sub(r"^\s*\d{1,3}\s*\n","",s,count=1)
        body.extend((i,line.strip()) for line in s.splitlines() if line.strip())
    result={}; current=None
    for p,l in body:
        m=re.match(r"^(\d{1,2}\.\d{1,2})\.\s+[(A-ZÇĞİÖŞÜ]",l)
        if m:
            current=m[1]
            if current in result:raise ValueError("Tekrarlanan başlık")
            result[current]=[p,p,[]]
        if current:
            result[current][1]=p
            result[current][2].append(l)
    if not {'4.3','4.4','6.3','6.4'}<=set(result):raise ValueError("Beklenen başlıklar bulunamadı")
    return {k:(f"{v[0]}–{v[1]}",' '.join(v[2])) for k,v in result.items()}

def compare(a,b,path,prepared=None):
    old,new=prepared or (sections(a),sections(b))
    keys=sorted(set(old)|set(new),key=lambda x:tuple(map(int,x.split('.'))))
    changes=[k for k in keys if old.get(k,("", ""))[1]!=new.get(k,("", ""))[1]]
    spaces={k for k in changes if k in old and k in new and old[k][1].replace(" ","")==new[k][1].replace(" ","")}
    changes.sort(key=lambda k:k in spaces)
    doc="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AktifSight • Rehber karşılaştırması</title><style>
body{background:#101923;color:#e0edf7;font:16px/1.65 system-ui;max-width:1250px;margin:auto;padding:3%}
summary{cursor:pointer;color:#8ed1ff;padding:14px;font-weight:650}details{border-top:1px solid #394657}
section{display:grid;grid-template-columns:1fr 1fr;gap:16px}article{background:#192938;padding:18px;overflow-wrap:anywhere}
mark{background:#783d43;color:white}article+article mark{background:#125945}small{overflow-wrap:anywhere}
@media(max-width:700px){section{display:block}}</style><b>AktifSight / Mevzuat izleme</b>
<h1>Yatırım Fonlarına İlişkin Rehber</h1><p>Solda eski, sağda yeni metin. Vurgular sözcük farklarını gösterir. Başlıklar otomatik ayrıldı. Sayfa numaraları PDF sırasıdır. Biçim, dipnot ve metin çıkarma farkları olabilir. Tam metni ayrıca kontrol edin.</p>"""
    for label,raw in [('Önceki',a),('Sonraki',b)]:
        doc+='<small>'+label+' SHA-256 · '+hashlib.sha256(raw).hexdigest()+'</small><br>'
    doc+=f"<h2>{len(changes)} başlıkta metin farkı</h2>"
    doc+=f"<p>Boşluklar çıkarılınca eşit olan {len(spaces)} başlık listenin sonunda gösterilir.</p>"
    for key in changes:
        p,s=old.get(key,('—',''));q,t=new.get(key,('—',''))
        x,y=s.split(),t.split()
        u=[];v=[]
        for op,i,j,k,l in difflib.SequenceMatcher(None,x,y,autojunk=False).get_opcodes():
            for dest,words in ((u,x[i:j]),(v,y[k:l])):
                if words:
                    text=html.escape(' '.join(words))
                    dest.append(text if op=='equal' else '<mark>'+text+'</mark>')
        doc+=f'<details><summary>Madde {key} {"(boşluk farkı)" if key in spaces else ""} · PDF {p} → {q}</summary><section><article><b>Önceki</b><p>{" ".join(u)}</p></article><article><b>Sonraki</b><p>{" ".join(v)}</p></article></section></details>'
    path.write_text(doc+'</html>',encoding='utf8')
    return [k for k in changes if k not in spaces]
