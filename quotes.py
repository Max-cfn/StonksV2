"""Indicative market data. Never overwrite an account reading with an estimate."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import re
import threading
import time
from urllib.request import urlopen,Request
from ledger import read,number

lock=threading.Lock()
prices={}
attempt=0

def symbols(accounts):
    out={'EURUSD=X':'USD'} if 'ib' in accounts else {}
    for r in accounts.get('ib',{}).get('rows',[]):
        if re.fullmatch('[A-Z]{1,6}',r['name']) and r['currency']=='USD':
            out[r['name']]='USD'
    for r in accounts.get('pea',{}).get('rows',[]):
        if (ticker:=PARIS_MAP.get(r['isin'])) and re.fullmatch(r'[A-Z0-9.\-]{1,24}',ticker):
            out[ticker]='EUR'
    for r in accounts.get('tr',{}).get('rows',[]):
        if pair:=TR_MAP.get(r['name']):
            symbol,currency=pair
            if re.fullmatch(r'[A-Z0-9.\-]{1,24}',symbol) and currency in ('EUR','USD'):
                out[symbol]=currency
                if currency=='USD':
                    out['EURUSD=X']='USD'
    return out

TR_MAP=json.loads(os.getenv('TR_MARKETS','{}'))
PARIS_MAP=json.loads(os.getenv('MARKET_MAP','{}'))
LABELS=json.loads(os.getenv('ASSET_NAMES','{}'))

def quote(pair):
    ticker,currency=pair
    try:
        req=Request('https://query1.finance.yahoo.com/v8/finance/chart/'+ticker+'?interval=1m&range=1d',
                    headers={'User-Agent':'Mozilla/5.0'})
        with urlopen(req,timeout=6) as response:
            m=json.loads(response.read(1500000))['chart']['result'][0]['meta']
        price=number(m['regularMarketPrice'])
        stamp=int(m['regularMarketTime'])
        if m['currency']!=currency or m['symbol']!=ticker or price<=0 or not -120<time.time()-stamp<5*86400:
            return
        return ticker,dict(price=price,time=stamp,currency=currency,provider="Yahoo Finance")
    except Exception:
        return

def refresh():
    global prices,attempt
    if os.getenv('MARKET_QUOTES','1')=='0':
        return
    if not lock.acquire(False):
        return
    try:
        if time.time()-attempt<55:
            return
        attempt=int(time.time())
        with ThreadPoolExecutor(5) as pool:
            fresh=dict(p for p in pool.map(quote,symbols(read()['accounts']).items()) if p)
        prices={**{k:v for k,v in prices.items() if time.time()-v['time']<5*86400},**fresh}
    finally:
        lock.release()

def background():
    while True:
        try:
            refresh()
        except Exception:
            pass
        now=datetime.now(timezone.utc)
        time.sleep(60 if not prices or len(prices)==1 or now.weekday()<5 and 6<=now.hour<=22 else 1800)

# Backtest of today's basket, isolated from observed balances.
closes={}
last_history=0

def daily(pair):
    ticker,currency=pair
    try:
        req=Request('https://query1.finance.yahoo.com/v8/finance/chart/'+ticker+'?interval=1d&range=1y',
                    headers={'User-Agent':'Mozilla/5.0'})
        with urlopen(req,timeout=9) as res:
            r=json.loads(res.read(1500000))['chart']['result'][0]
        if r['meta']['currency']!=currency or r['meta']['symbol']!=ticker:
            return
        from zoneinfo import ZoneInfo
        tz=ZoneInfo(r['meta']['exchangeTimezoneName'])
        values={datetime.fromtimestamp(t,tz).date().isoformat():number(p)
                for t,p in zip(r['timestamp'],r['indicators']['quote'][0]['close'])
                if p and p>0}
        if values:
            return ticker,values
    except Exception:
        return

def basket(accounts):
    tracks={}
    parts=[]
    allowed=symbols(accounts)
    for k in ('ib','pea','tr'):
        holdings=accounts.get(k,{}).get('rows',[])
        if not holdings:
            continue
        lines=[]
        for r in holdings:
            symbol=(r['name'] if k=='ib' else PARIS_MAP.get(r['isin']) if k=='pea'
                    else TR_MAP.get(r['name'],[None])[0])
            if symbol not in allowed or r['qty'] is None:
                return {}
            lines.append((symbol,r['qty'],allowed[symbol]))
        parts.extend(lines)
        tracks['model_'+k]=combine(lines,closes)
    if parts:
        tracks['model']=combine(parts,closes)
    return tracks

def combine(lines,prices):
    required={s for s,q,c in lines}
    if any(c=='USD' for s,q,c in lines):
        required.add('EURUSD=X')
    if not required or not required<=prices.keys():
        return []
    days=set.intersection(*(set(prices[s]) for s in required))
    return [[d,round(sum(q*prices[s][d]/(prices['EURUSD=X'][d] if c=='USD' else 1)
                         for s,q,c in lines),2),0] for d in sorted(days)]

def history_worker():
    global closes
    if os.getenv('MARKET_QUOTES','1')=='0':
        return
    while True:
        try:
            wanted=symbols(read()['accounts'])
            with ThreadPoolExecutor(4) as pool:
                fresh=dict(x for x in pool.map(daily,wanted.items()) if x)
            closes={**closes,**fresh}
            time.sleep(14400 if wanted and len(fresh)==len(wanted) else 300)
        except Exception:
            time.sleep(300)
