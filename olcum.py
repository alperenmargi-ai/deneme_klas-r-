"""Core 1.0.2 • kayıtlı başarılı AI çalışması için çevrimdışı ölçüm."""
import argparse, hashlib, json, re, sys
from datetime import datetime
from pathlib import Path

def check(value,reason):
    if not value: raise ValueError(reason)

def inspect_run(folder):
    def read(name):
        p=folder/name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size<10_000_000,'DOSYA_KONTROL')
        return p.read_bytes()
    def get(name):return json.loads(read(name))
    summary=get('ozet.json')
    check(summary['id'][:12]==folder.name and summary['durum']=='INCELEME_BEKLIYOR' and summary['api']==3 and summary['gorus']==2,'CALISMA_KONTROL')
    events=[json.loads(line) for line in read('KURUM_ICI_iz.jsonl').splitlines() if line.strip()]
    check(all(r['id']==summary['id'] for r in events),'IZ_KIMLIGI')
    def one(tag,action):
        found=[r for r in events if r.get('ad')==tag and r['islem']==action]
        check(len(found)==1,'IZ_EKSIK_VEYA_COKLU')
        return found[0]
    evidence=get('KURUM_ICI_sayim.json')['kanit']
    calls=[]; picks=[]; messages=[]
    for tag in ['plan','gorus0','gorus1']:
        start=one(tag,'ISTEK');end=one(tag,'YANIT');one(tag,'SEMA_OK')
        raw=read('KURUM_ICI_'+tag+'_istek.json')
        check(hashlib.sha256(raw).hexdigest()==start['sha'],'ISTEK_HASH_FARKI')
        req=json.loads(raw)
        check(req['model']==start['model'],'MODEL_FARKI')
        elapsed=(datetime.fromisoformat(end['utc'])-datetime.fromisoformat(start['utc'])).total_seconds()
        check(elapsed>=0,'ZAMAN_FARKI')
        record={'ad':tag,'bayt':len(raw),'sure_sn':round(elapsed,3)}
        if tag!='plan':
            messages.append(req['messages'])
            facts=json.loads(req['messages'][-1]['content'])
            check(facts['kanit']==evidence,'KANIT_FARKI')
            pick=get('KURUM_ICI_'+tag+'_sonuc.json')['kanit']
            check(re.fullmatch('E[0-9]{3}',pick) and pick in evidence,'SECIM_FARKI')
            test=evidence[pick]['test']
            check(test in ('KAPSAM','IHRACCI','ROLLER'),'TEST_FARKI')
            picks.append(pick)
            record.update(kanit=pick,test=test)
        calls.append(record)
    check((picks[0]==picks[1])==summary['ayni_kanit'],'OZET_FARKI')
    total=sum(x['bayt'] for x in calls)
    return dict(toplam_istek_bayt=total,toplam_KiB=round(total/1024,2),cagrilar=calls,
                ayni_mesajlar=messages[0]==messages[1],kanit_adedi=len(evidence),
                ayni_kanit=picks[0]==picks[1],ilk_ornek_E001_iki_modelde=picks==['E001','E001'])

def main():
    p=argparse.ArgumentParser()
    p.add_argument('kimlik',nargs='?',default='df223428f39e')
    key=p.parse_args().kimlik
    check(re.fullmatch('[a-f0-9]{12}',key),'KIMLIK_KONTROL')
    root=Path(__file__).resolve().parent/'calismalar'
    check(not root.is_symlink() and not (root/key).is_symlink(),'KLASOR_KONTROL')
    print(json.dumps(inspect_run(root/key),indent=2,ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except Exception as exc:
        code=str(exc)
        print('OLCUM_DURDU',code if type(exc)==ValueError and re.fullmatch('[A-Z0-9_]{2,35}',code) else type(exc).__name__)
        sys.exit(1)
