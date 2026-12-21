"""AktifSight 0.7.2. model_test.py yanında çalışır."""
import argparse, json, re, sys, time, uuid
import model_test as base
import analiz
from izle import now

def category(err):
    msg=str(getattr(err,'body','')).lower()
    for result,patterns in [
        ('YETKI',('permission','forbidden','access denied','not authorized','not allowed','yetki')),
        ('MODEL_KIMLIGI',('model_not_found','model not found','unknown model','invalid model','does not exist','model bulunamadı','no such model','model is not supported')),
        ('KOTA',('quota','rate limit')),
        ('ISTEK_BICIMI',('unsupported parameter','invalid parameter','messages','validation','chat template','required field')),
        ('SERVIS',('no available','unavailable','deployment not ready'))]:
        if any(x in msg for x in patterns):return result
    return 'NEDEN_BELIRSIZ'

def diagnose(api,folder,preferred=None):
    log=dict(zaman=now(),liste='BEKLIYOR',adaylar=[],denemeler=[])
    default='GEMMA4-31B'
    try:
        page=api.models.list()
        ids=sorted({m.id for m in page.data if isinstance(m.id,str) and re.fullmatch(r'[a-zA-Z0-9_./:-]{1,120}',m.id) and 'gemma' in m.id.lower()})
        log['adaylar']=ids
        log['liste']='GEMMA_BULUNDU' if ids else 'LISTEDE_GEMMA_GORULMEDI'
    except Exception as err:
        log['liste']='LISTE_ALINAMADI '+str(getattr(err,'status_code',None) or type(err).__name__)
    print(log['liste'],log['adaylar'],flush=True)
    candidates=[i for i in log['adaylar'] if re.fullmatch(r'(?:[^/]+/)?gemma[-_]?4[-_]?31b(?:[-_]fp8)?',i,re.I)]
    choices=[preferred] if preferred else [default]
    other=[i for i in candidates if i!=default]
    if not preferred and len(other)==1:choices.append(other[0])
    folder.mkdir(exist_ok=True)
    path=folder/('gemma_'+uuid.uuid4().hex+'.json')
    chosen=None
    for name in choices:
        row=dict(model=name,zaman=now());start=time.monotonic();stop=False
        try:
            res=api.chat.completions.create(model=name,messages=[dict(role='user',content='Sadece OK yaz.')])
            ch=res.choices[0]
            row['ayni_kimlik']=res.model==name
            row['durum']='OK' if (ch.message.content or '').strip()=='OK' and ch.finish_reason=='stop' else 'YANIT_BICIMI'
            if not row['ayni_kimlik']:row['durum']+=' / MODEL_ADI_FARKLI'
            if row['durum']=='OK':chosen=name
            stop=True
        except Exception as err:
            code=getattr(err,'status_code',None)
            row['durum']=('HTTP '+str(code) if code else type(err).__name__)+' '+category(err)
            stop=code not in (400,404) or category(err) in ('YETKI','KOTA')
        row['sn']=round(time.monotonic()-start,2);log['denemeler'].append(row)
        print(name,row['durum'],row['sn'],flush=True)
        if stop:break
    log['secim']=chosen
    path.write_text(json.dumps(log,indent=2,ensure_ascii=False),encoding='utf8')
    print(path)
    return chosen

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model')
    p.add_argument('--karsilastir',action='store_true')
    args=p.parse_args()
    if args.model and (not re.fullmatch(r'[a-zA-Z0-9_./:-]{1,120}',args.model) or 'gemma' not in args.model.lower()):
        p.error('Gemma model kimliğini kontrol edin.')
    folder=base.ROOT/'model_rapor'
    try:
        text=base.load() if args.karsilastir else None
        with analiz.client(analiz.config()) as api:
            name=diagnose(api,folder,args.model)
            if not args.karsilastir:return 0 if name else 2
            base.MODELS=[name if m=='GEMMA4-31B' else m for m in base.MODELS if name or m!='GEMMA4-31B']
            print('Karşılaştırmaya katılan modeller',base.MODELS)
            return base.run(api,folder,text)
    except Exception as err:
        print('İşlem durdu.',type(err).__name__,'Ayarları ve arşivi kontrol edin.')
        return 2
if __name__=='__main__':sys.exit(main())
