"""AktifSight • aynı test ile tek Gemma çağrısı. Ham yanıt kaydedilmez."""
import json,re,time,uuid,sys
import model_test as base
import analiz
from izle import now,sha
MODEL='gemma4-31b-fp8'

def original(raw,text):
    s=re.sub(r'^<think>.*?</think>','',raw.strip(),flags=re.S).strip()
    s=re.sub(r'^`{3}(?:json)?\s*|\s*`{3}$','',s,flags=re.I)
    try:a=json.loads(s)
    except json.JSONDecodeError as ex:
        return dict(durum='JSON_OKUNAMADI',satir=ex.lineno,sutun=ex.colno)
    if not isinstance(a,dict):return dict(durum='NESNE_BEKLENDI')
    errors=[]
    answers=a.get('cevaplar');r=a.get('kural')
    if not isinstance(answers,list):errors.append('cevaplar listesi eksik veya tipi hatalı')
    elif len(answers)!=10:errors.append('Yanıt sayısı '+str(len(answers))+' / 10')
    else:
        bad=[i for i,v in enumerate(answers,1) if v not in ['D','Y','B']]
        if bad:errors.append('D/Y/B biçimine uymayan sıra '+str(bad))
    fields={'secim','secim_yuzde','alarm','limit_yuzde','payda','kanit'}
    if not isinstance(r,dict):errors.append('kural nesnesi eksik veya tipi hatalı')
    else:
        if fields-set(r):errors.append('Eksik alanlar '+', '.join(sorted(fields-set(r))))
        if set(r)-fields:errors.append('Fazladan kural alanı sayısı '+str(len(set(r)-fields)))
        if not isinstance(r.get('kanit'),str):errors.append('kanit metin olmalı')
    if errors:return dict(durum='SEMA_HATASI',neden=errors)
    scored=base.score(raw,text)
    return dict(durum='PUANLANDI',**{k:scored[k] for k in ('dogru','eksik','cevaplar','alanlar','kanit')})

def diagnose(raw,text):
    first=original(raw,text)
    if first['durum']!='NESNE_BEKLENDI':return first
    s=re.sub(r'^<think>.*?</think>','',raw.strip(),flags=re.S).strip()
    obj=json.loads(re.sub(r'^`{3}(?:json)?\s*|\s*`{3}$','',s,flags=re.I))
    first['ust_tip']=type(obj).__name__
    if isinstance(obj,str):
        try:obj=json.loads(obj)
        except ValueError:return first
        first['ic_tip']=type(obj).__name__
    if isinstance(obj,list):
        first['eleman_sayisi']=len(obj)
        first['eleman_tipleri']=sorted(set(type(x).__name__ for x in obj))
        if len(obj)==10 and all(x in ('D','Y','B') for x in obj):
            first.update(durum='SADECE_CEVAPLAR',dogru=sum(a==('D' if truth else 'Y') for a,(_,truth) in zip(obj,base.CASES)),kural='YOK')
            return first
        if len(obj)!=1:return first
        obj=obj[0]
    if isinstance(obj,dict):
        first['sarmal_acilinca']=original(json.dumps(obj),text)
    return first

def run(api,text,folder):
    msg=base.request_text(text)
    d=dict(model=MODEL,zaman=now(),pdf_sha=base.REF,istek_sha=sha(msg.encode()))
    t=time.monotonic()
    try:
        res=api.chat.completions.create(model=MODEL,messages=[dict(role='user',content=msg)])
        c=res.choices[0];a=c.message.content or ''
        d.update(kimlik_eslesti=res.model==MODEL,token=getattr(res.usage,'total_tokens',None),yanit_sha=sha(a.encode()))
        if not d['kimlik_eslesti']:d['durum']='MODEL_FARKLI'
        elif c.finish_reason!='stop' or not a.strip():d['durum']='BOS_VEYA_KESIK'
        else:d.update(diagnose(a,text))
    except Exception as e:
        d.update(durum=type(e).__name__,http=getattr(e,'status_code',None))
    d['sn']=round(time.monotonic()-t,2)
    path=folder/('gemma_yapi_'+uuid.uuid4().hex+'.json')
    folder.mkdir(exist_ok=True)
    report=json.dumps(d,ensure_ascii=False,indent=2)
    path.write_text(report,encoding='utf8')
    print(report);print(path)
    return 0 if d['durum']=='PUANLANDI' else 2
if __name__=='__main__':
    try:
        text=base.load()
        with analiz.client(analiz.config()) as api:sys.exit(run(api,text,base.ROOT/'model_rapor'))
    except Exception as e:print('Arşivi ve .env ayarlarını kontrol edin.',type(e).__name__);sys.exit(2)
