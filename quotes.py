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
