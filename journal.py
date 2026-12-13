"""Executed trades and structural changes in observed positions are distinct."""
import hashlib
import json
import re
from datetime import datetime, timezone

SCHEMA="""
CREATE TABLE IF NOT EXISTS fills(
    digest TEXT PRIMARY KEY, ts INTEGER NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL,
    qty REAL NOT NULL, price REAL NOT NULL, currency TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS fill_time ON fills(ts DESC);
CREATE TABLE IF NOT EXISTS last_check(
    kind TEXT PRIMARY KEY, at INTEGER NOT NULL, item_count INTEGER NOT NULL
);
"""

def checked(db,kind,ts,count):
    db.execute('INSERT OR REPLACE INTO last_check VALUES(?,?,?)',(kind,ts,count))

def store_trades(db,records,ts,number):
    if not isinstance(records,list):
        raise ValueError('Missing executions')
    for record in records:
        trade_id,when,symbol,side,qty,price,currency=record
        stamp=datetime.fromisoformat(when)
        amount=abs(number(qty))
        value=number(price)
        if (not isinstance(trade_id,str) or not 1<=len(trade_id)<=180
            or stamp.tzinfo is None or stamp.timestamp()>ts+120
            or not re.fullmatch(r'[A-Z0-9. -]{1,24}',symbol)
            or side not in ('BUY','SELL') or currency!='USD' or amount==0 or value<=0):
            raise ValueError('Invalid execution')
        digest=hashlib.sha256(trade_id.encode()).hexdigest()
        row=(int(stamp.timestamp()),symbol,side,amount,value,currency)
        old=db.execute('SELECT ts,symbol,side,qty,price,currency FROM fills WHERE digest=?',(digest,)).fetchone()
        if old is not None and old!=row:
            raise ValueError('Conflicting fill, review required')
        db.execute('INSERT OR IGNORE INTO fills VALUES(?,?,?,?,?,?,?)',(digest,*row))
    checked(db,'fills',ts,len(records))

def changes(before,after):
    def index(item):
        return {r.get('isin') or r['name']:r for r in item['rows']}
    prior,current=index(before),index(after)
    for symbol in sorted(set(prior)|set(current)):
        a,b=prior.get(symbol),current.get(symbol)
        if not a:
            state='added'
        elif not b:
            state='removed'
        elif a['qty'] is None or b['qty'] is None:
            continue
        else:
            # IBKR web view rounds fractional quantities to four decimal places.
            tolerance=.000051 if after['key']=='ib' and 'Chrome' in (before['origin'],after['origin']) else 1e-8
            if abs(a['qty']-b['qty'])<=tolerance:
                continue
            state='increased' if a['qty']<b['qty'] else 'reduced'
        yield dict(key=after['key'],symbol=symbol,name=(a or b)['name'],state=state,
                   before=a['qty'] if a else 0,after=b['qty'] if b else 0,
                   start=before['date'],day=after['date'])

def read(db,enabled):
    result=[]
    checks={k:{'at':t,'count':n} for k,t,n in db.execute('SELECT * FROM last_check')}
    fills=db.execute('SELECT ts,symbol,side,qty,price,currency FROM fills ORDER BY ts DESC,digest LIMIT 200').fetchall()
    if 'ib' not in enabled:
        fills,checks=[],{}
    comparisons={}
    for key in ('ib','pea','tr'):
        if key not in enabled:
            continue
        daily=db.execute("""SELECT payload FROM snapshots WHERE id IN
            (SELECT max(id) FROM snapshots WHERE source=? GROUP BY day ORDER BY day DESC LIMIT 32)
            ORDER BY day DESC""",(key,)).fetchall()
        data=[json.loads(r[0]) for r in daily]
        if len(data)>1:
            comparisons[key]=[data[1]['date'],data[0]['date']]
        for newer,older in zip(data,data[1:]):
            result.extend(changes(older,newer))
    result.sort(key=lambda c:c['day'],reverse=True)
    return dict(checks=checks,fills=fills,changes=result[:150],comparisons=comparisons)
