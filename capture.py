from datetime import date
import re
from portfolio import scope
from ledger import read, save, number, line, snapshot, today, Reject

DIRECT=('lcl','a','youth','life','loan')
def clean_row(key, r):
    if not isinstance(r,list) or not isinstance(r[0],str) or not re.fullmatch(r"[\w .&'()+,/%:’°\-]{1,100}",r[0]):
        raise Reject('Nom de titre inconnu.')
    if key=='tr' and len(r)==2:
        return line(r[0],None,None,r[1])
    if key=='ib' and (len(r)!=7 or r[6]!='USD' or not re.fullmatch(r'[A-Z0-9. -]{1,15}',r[0])):
        raise Reject('Ligne IBKR inconnue.')
    if key=='pea' and (len(r)!=8 or r[6]!='EUR' or not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',r[7])):
        raise Reject('ISIN invalide.')
    if key=='tr':
        raise Reject('Ligne Trade Republic incomplète.')
    return line(*r)

def capture(data,origin='Chrome'):
    existing=read()['accounts']
    output=[]
    if not isinstance(data,dict) or not data:
        raise Reject('Format inattendu.')
    for key, raw in data.items():
        if key!='external' and key not in scope():
            continue
        if key=='external':
            if 'pea' not in data or len(raw)!=5 or number(raw[-1])>0:
                raise Reject('Comptes externes invalides.')
            for k,v in zip(DIRECT,raw):
                old=existing.get(k)
                # A direct LCL view takes precedence on the same day. Never
                # relabel unchanged balances from the aggregator as new LCL data.
                if old and (old['total']==number(v) or (old['date']==today() and old['origin']!='Via BoursoBank')):
                    continue
                extra={}
                if k=='loan' and old:
                    extra={n:old[n] for n in ('payment','end','initial') if n in old}
                output.append(snapshot(k,v,None,[],'Via BoursoBank',**extra))
        elif key in ('bourso','lcl','a','youth','life'):
            output.append(snapshot(key,raw,raw if key!='life' else None,[],origin))
        elif key=='loan':
            total=number(raw['total'])
            if total>0 or raw['asOf']!=date.fromisoformat(raw['asOf']).isoformat() or raw['asOf']>today() or not re.fullmatch(r'\d{2}/\d{2}/\d{4}',raw['end']):
                raise Reject('Crédit non reconnu.')
            output.append(snapshot('loan',total,None,[],origin,asOf=raw['asOf'],
                        initial=number(raw['initial']),payment=number(raw['payment']),end=raw['end']))
        elif key in ('tr','pea','ib'):
            total,cash=number(raw['total']),number(raw['cash'])
            rows=[clean_row(key,r) for r in raw['rows']]
            if not rows or len(rows)>500 or len(set(r['name'] for r in rows))!=len(rows):
                raise Reject('Lignes manquantes ou dupliquées.')
            if abs(total-cash-sum(r['value'] for r in rows))> (max(5,abs(total)*.001) if key=='ib' else max(.04,.006*len(rows))):
                raise Reject('Le détail ne correspond pas au total.')
            extra={}
            if key=='tr':
                # A daily value is not proof of a new quantity. Keep dated detail
                # only while the same holding has the same displayed valuation.
                old=existing.get('tr',{}).get('rows',[])
                for row in rows:
                    prior=next((x for x in old if x['name']==row['name']),None)
                    if prior and prior.get('qty') is not None and abs(prior['value']-row['value'])<.005:
                        row.update(prior)
            if key=='ib':
                old=existing.get('ib',{})
                detail={k:number(v) for k,v in raw.get('cashDetail',{}).items() if k in ('EUR','USD')}
                fx=old.get('fx')
                fx_date=old.get('fxDate',old.get('date'))
                if abs(detail.get('EUR',0))>=10 and 'USD' in detail:
                    rate=(cash-detail['USD'])/detail['EUR']
                    if .5<rate<2 and (not fx or abs(rate-fx)>.0002):
                        fx=rate
                        fx_date=today()
                if not fx:
                    raise Reject('Cours de change manquant.')
                extra=dict(fx=fx,currency='USD',fxDate=fx_date,cashDetail=detail)
                # Preserve the broker's precision when Chrome shows identical rounded values.
                for row in rows:
                    previous=next((x for x in old.get('rows',[]) if x['name']==row['name']),None)
                    if previous and abs(previous['value']-row['value'])<.006 and abs(previous['qty']-row['qty'])<.0001:
                        row.update(previous)
            output.append(snapshot(key,total,cash,rows,origin,**extra))
        else:
            raise Reject('Source inconnue.')
    save(output)
    return [s['key'] for s in output]
