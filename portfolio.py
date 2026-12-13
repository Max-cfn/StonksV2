"""Portfolio scope, historical coverage and bank / broker liquidity."""
import json
import os

ALL=('ib','pea','bourso','lcl','a','youth','life','tr','loan')
BANK=('bourso','lcl')
SAVINGS=('a','youth')
INVESTED=('ib','pea','tr')
def scope():
    names=tuple(dict.fromkeys(x.strip() for x in os.environ.get('PORTAL_ACCOUNTS',','.join(ALL)).split(',') if x.strip()))
    if not names or set(names)-set(ALL):
        raise ValueError('Check PORTAL_ACCOUNTS')
    return names

def liquid(accounts):
    def group(keys,field):
        return sum(accounts[k][field]/accounts[k]['fx'] for k in keys
                   if k in accounts and accounts[k].get(field) is not None)
    bank=group(BANK,'total')
    savings=group(SAVINGS,'total')
    broker=group(INVESTED,'cash')
    return dict(checking=bank,savings=savings,broker=broker,bank=bank+savings,
                total=bank+savings+broker)

def series(db,enabled):
    """One observed value per day. Carry forward only after an actual observation."""
    tracks={k:[] for k in enabled}
    scopes={'net':enabled,'gross':[k for k in enabled if k!='loan'],
            'bank':[k for k in enabled if k in BANK+SAVINGS],
            'invested':[k for k in enabled if k in INVESTED]}
    out={k:[] for k in scopes}
    dates={}
    for k,d,total,fx in db.execute("""SELECT source,day,json_extract(payload,'$.total'),
        json_extract(payload,'$.fx') FROM snapshots WHERE id IN
        (SELECT max(id) FROM snapshots GROUP BY source,day) ORDER BY day"""):
        if k not in enabled:
            continue
        tracks[k].append([d,total/fx,0])
        dates.setdefault(d,{})[k]=total/fx
    latest={}
    for d,updates in sorted(dates.items()):
        latest.update(updates)
        for group,keys in scopes.items():
            if not keys or not set(keys).intersection(updates) or not set(keys)<=latest.keys():
                continue
            out[group].append([d,sum(latest[k] for k in keys),len(set(keys)-updates.keys())])
    # Archival security-only totals never enter the current account ledger.
    security={k:{} for k in enabled if k in INVESTED}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='security_archive'").fetchone():
        for k,d,v in db.execute('SELECT source,day,eur FROM security_archive'):
            if k in security:
                security[k][d]=v
    for k,d,payload in db.execute("""SELECT source,day,payload FROM snapshots WHERE id IN
        (SELECT max(id) FROM snapshots GROUP BY source,day)"""):
        if k in security:
            a=json.loads(payload)
            security[k][d]=sum(r['value'] for r in a['rows'])/a['fx']
    for k,points in security.items():
        out['held_'+k]=[[d,v,0] for d,v in sorted(points.items())]
    shared=set.intersection(*(set(v) for v in security.values())) if security else set()
    out['held']=[[d,sum(v[d] for v in security.values()),0] for d in sorted(shared)]
    return dict(**out,**tracks)

def save_market(db,items,rows,now,number):
    symbols={r['name'] for r in rows}
    for ticker,entry in items.items():
        price,ts,change=entry
        if ticker not in symbols or number(price)<=0 or not 0<int(ts)<=now+120:
            raise ValueError('Invalid instrument quote')
        db.execute("""INSERT INTO ib_quotes VALUES(?,?,?,?)
            ON CONFLICT(symbol) DO UPDATE SET price=excluded.price, ts=excluded.ts,
            change=excluded.change WHERE excluded.ts>=ib_quotes.ts""",
            (ticker,number(price),int(ts),None if change is None else number(change)))

def ib_prices(db,accounts):
    current={r['name'] for r in accounts.get('ib',{}).get('rows',[])}
    return {ticker:dict(price=price,time=ts,change=change,currency='USD',provider='IBKR')
            for ticker,price,ts,change in db.execute('SELECT * FROM ib_quotes') if ticker in current}
