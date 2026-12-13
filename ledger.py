"""One immutable observation per source, last successful observation wins."""
import journal
import portfolio
import json
import math
import os
import re
import sqlite3
import time
from datetime import datetime, date, timezone
from zoneinfo import ZoneInfo
from contextlib import contextmanager

DB = os.getenv('LEDGER', '/data/ledger.sqlite')
PARIS = ZoneInfo('Europe/Paris')
SOURCES = {'ib', 'tr', 'pea', 'bourso', 'lcl', 'a', 'youth', 'life', 'loan'}
class Reject(ValueError):
    pass

def number(value):
    v = float(value)
    if not math.isfinite(v) or abs(v) > 1e12:
        raise Reject('Montant invalide.')
    return v

def today():
    return datetime.now(PARIS).date().isoformat()

def line(name, qty, price, value, cost=None, pnl=None, currency='EUR', isin=''):
    q,p,v = (number(qty) if qty is not None else None,number(price) if price is not None else None,number(value))
    if not str(name).strip() or len(str(name)) > 200 or not re.fullmatch('[A-Z]{3}',currency):
        raise Reject('Instrument invalide.')
    return dict(name=str(name),qty=q,price=p,value=v,currency=currency,
                isin=isin,cost=number(cost) if cost is not None else None,
                pnl=number(pnl) if pnl is not None else None)

def snapshot(key, total, cash, rows, origin, day=None, currency='EUR', fx=1, **extra):
    d = date.fromisoformat(day or today())
    if key not in SOURCES or currency not in ('EUR','USD') or d.isoformat() > today() or number(fx)<=0:
        raise Reject('Date, compte ou devise invalide.')
    return dict(key=key,date=d.isoformat(),at=int(time.time()),total=number(total),
                origin=origin,cash=None if cash is None else number(cash),rows=rows,
                currency=currency,fx=number(fx),**extra)

@contextmanager
def database():
    con = sqlite3.connect(DB,timeout=10)
    try:
        with con:
            yield con
    finally:
        con.close()

def init():
    with database() as db:
        db.executescript(journal.SCHEMA+"""
        CREATE TABLE IF NOT EXISTS ib_quotes(symbol TEXT PRIMARY KEY,price REAL,ts INTEGER,change REAL);
        CREATE TABLE IF NOT EXISTS snapshots(
            id INTEGER PRIMARY KEY, source TEXT, day TEXT, payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_day ON snapshots(source,day DESC,id DESC);
        CREATE TABLE IF NOT EXISTS series(day TEXT PRIMARY KEY,nav REAL,ret REAL);
        """)

def latest(db,key):
    r = db.execute('SELECT payload FROM snapshots WHERE source=? ORDER BY day DESC,id DESC LIMIT 1',(key,)).fetchone()
    return json.loads(r[0]) if r else None

def save(items,series=(),allow_history=False,connector=False,trades=None,market=None):
    items=[s for s in items if s['key'] in portfolio.scope()]
    if not items or len(set(i['key'] for i in items))!=len(items):
        raise Reject('Lecture incomplète ou plusieurs comptes du même type.')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        for s in items:
            key,day=s['key'],s['date']
            old=latest(db,key)
            if old and not allow_history:
                if (day,s['at']) < (old['date'],old['at']):
                    raise Reject('Une lecture plus récente est déjà disponible.')
            db.execute('INSERT INTO snapshots(source,day,payload) VALUES(?,?,?)',
                       (key,day,json.dumps(s,allow_nan=False)))
            # Bound intraday storage. Retain the last observation of every day.
            db.execute('DELETE FROM snapshots WHERE source=? AND day=? AND id NOT IN (SELECT id FROM snapshots WHERE source=? AND day=? ORDER BY id DESC LIMIT 120)',(key,day,key,day))
        if connector:
            checked_at=items[0]['at']
            if market:
                portfolio.save_market(db,market,items[0]['rows'],checked_at,number)
            journal.checked(db,'positions',checked_at,len(items[0]['rows']))
            if trades is not None:
                journal.store_trades(db,trades,checked_at,number)
        if series:
            # A rolling window may have a different cumulative return base.
            last=db.execute('SELECT day FROM series ORDER BY day DESC LIMIT 1').fetchone()
            if last:
                overlap=None
                for d,_,r in sorted(series,reverse=True):
                    prior=db.execute('SELECT ret FROM series WHERE day=?',(d,)).fetchone()
                    if prior and prior[0] is not None and r is not None and r>-1:
                        overlap=(1+prior[0])/(1+r)
                        break
                series=[(d,n,(1+r)*overlap-1 if overlap is not None and r is not None else None)
                        for d,n,r in series if d>last[0]]
            db.executemany('INSERT OR REPLACE INTO series VALUES(?,?,?)',series)

def read():
    with database() as db:
        db.execute('BEGIN')
        enabled=portfolio.scope()
        accounts={k:s for k in enabled if (s:=latest(db,k))}
        return dict(journal=journal.read(db,enabled),tracks=portfolio.series(db,enabled),
                    accounts=accounts,enabled=enabled,liquid=portfolio.liquid(accounts),
                    ibPrices=portfolio.ib_prices(db,accounts),
                    history=db.execute('SELECT * FROM series ORDER BY day').fetchall() if 'ib' in enabled else [],
                    today=today(),now=int(time.time()))

def broker(data, origin):
    s=data['summary']
    if s['currency']!='USD':
        raise Reject('Le compte IBKR attendu a pour devise de base le dollar.')
    balances={x['currency']:x for x in data['balances']}
    fx=number(balances['EUR']['exchange_rate'])
    if not .25 < fx < 4:
        raise Reject('Conversion EUR/USD indisponible.')
    rows=[]
    for p in data['positions']:
        if number(p['position'])==0:
            continue
        if p['currency']!='USD' or p.get('asset_class') not in ['STK','ETF']:
            raise Reject('Un instrument nécessite une conversion ou un multiplicateur non pris en charge.')
        rows.append(line(p['contract_description'],p['position'],p['market_price'],p['market_value'],
                         p.get('average_price'),p.get('unrealized_pnl'),'USD'))
    if len(set(r['name'] for r in rows))!=len(rows):
        raise Reject('Lignes IBKR en double.')
    nav,cash=map(number,(s['net_liquidation'],s['total_cash_value']))
    if abs(nav-cash-sum(x['value'] for x in rows))>max(5,abs(nav)*.01):
        raise Reject('Les positions et les espèces ne correspondent pas au total IBKR.')
    return snapshot('ib',nav,cash,rows,origin,currency='USD',fx=fx,
                    available=s.get('available_funds'),margin=s.get('maintenance_margin'),
                    cashDetail={k:number(v['cash_balance']) for k,v in balances.items() if k!='BASE'})

def ingest(data,origin='IBKR · ChatGPT'):
    history=data.get('history',[])
    series=[]
    for day,nav,ret in history:
        d=date.fromisoformat(day).isoformat()
        if d>today():
            raise Reject('Date de performance invalide.')
        series.append((d,number(nav),number(ret) if ret is not None else None))
    s=broker(data,origin)
    save([s],series,connector=True,trades=data.get("trades"),market=data.get("market"))
    return len(s['rows'])

if __name__=='__main__':
    import sys
    init()
    data=json.load(sys.stdin)
    if set(data)=={'trades'} and data['trades']:
        if 'ib' not in portfolio.scope():
            raise Reject('IBKR disabled')
        with database() as db:
            journal.store_trades(db,data['trades'],int(time.time()),number)
        print('Executions checked:',len(data['trades']))
    else:
        print('IBKR positions:',ingest(data))
    print('Stored executions:',len(read()['journal']['fills']))
