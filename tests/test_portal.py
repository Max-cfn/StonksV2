from unittest import TestCase
from unittest.mock import patch
import hashlib,io,json,tempfile,os
import ledger, journal, portfolio
from capture import capture
import server

class TestPortal(TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.old=ledger.DB
        ledger.DB=folder.name+'/t.sqlite'
        self.addCleanup(setattr,ledger,'DB',self.old)
        ledger.init()
        env=patch.dict(os.environ,PORTAL_HOST='host.test',OWNER_SHA=hashlib.sha256(b'owner').hexdigest(),EXT_ID='reader')
        env.start()
        self.addCleanup(env.stop)
    def call(self,path='/api/state',user='owner',method='GET',origin='',host='host.test',payload=None):
        status=[]
        raw=json.dumps(payload).encode()
        result=server.app({'REQUEST_METHOD':method,'PATH_INFO':path,'HTTP_HOST':host,
          'HTTP_ORIGIN':origin,'HTTP_TAILSCALE_USER_LOGIN':user,'CONTENT_TYPE':'application/json',
          'wsgi.input':io.BytesIO(raw),'CONTENT_LENGTH':str(len(raw)),'HTTP_X_STONKS':'capture'},
          lambda s,h:status.append(s))
        return int(status[0][:3]),json.loads(result[0])
    def test_owner_only(self):
        for user in ('','stranger','owner2'):
            self.assertEqual(self.call(user=user)[0],403)
        self.assertEqual(self.call(host='other')[0],403)
        self.assertEqual(self.call()[0],200)
    def test_capture_origin(self):
        for origin in ('','https://foreign.test','chrome-extension://other'):
            self.assertEqual(self.call('/api/capture',method='POST',origin=origin,payload={'lcl':1})[0],403)
        self.assertEqual(self.call('/api/capture',method='POST',origin='chrome-extension://reader',payload={'lcl':1})[0],200)
    def test_incomplete(self):
        capture({'tr':{'total':15,'cash':3,'rows':[['Test',12]]}})
        with self.assertRaises(ledger.Reject):
            capture({'tr':{'total':15,'cash':3,'rows':[['Test',4]]}})
        self.assertEqual(ledger.read()['accounts']['tr']['total'],15)
    def test_debt(self):
        with self.assertRaises(ledger.Reject):
            capture({'loan':{'total':22}})
    def test_direct_wins(self):
        capture({'a':100})
        capture({'pea':{'total':20,'cash':0,'rows':[['Test',1,20,20,10,10,'EUR','FR0000000000']]},
            'external':[11,12,13,14,-15]})
        d=ledger.read()['accounts']
        self.assertEqual(d['a']['total'],100)
        self.assertEqual(d['loan']['total'],-15)
        self.assertEqual(len(d),6)
    def test_broker(self):
        base={'summary':{'currency':'USD','net_liquidation':110,'total_cash_value':10},
              'balances':[{'currency':'EUR','exchange_rate':1.1,'cash_balance':0}],
              'positions':[dict(position=2,market_price=50,market_value=100,contract_description='TEST',currency='USD',asset_class='STK')]}
        ledger.ingest(base)
        self.assertAlmostEqual(ledger.read()['accounts']['ib']['total']/1.1,100)
        with self.assertRaises(ledger.Reject):
            ledger.ingest(dict(base,positions=[]))
    def test_invalid_inputs(self):
        for invalid in ('NaN','inf',-1e22):
            with self.assertRaises(ledger.Reject):
                capture({'bourso':invalid})
    def test_consistent_snapshot(self):
        with self.assertRaises(ledger.Reject):
            capture({'lcl':20,'tr':{'total':10,'cash':0,'rows':[]}})
        self.assertEqual(ledger.read()['accounts'],{})
    def test_return_chain(self):
        item=ledger.snapshot('tr',0,0,[],'Test')
        ledger.save([item],[('2025-01-02',100,0.12)])
        ledger.save([item],[('2025-01-02',100,0),('2025-01-03',102,0.02)])
        history=ledger.read()['history']
        self.assertAlmostEqual(history[-1][2],1.12*1.02-1)
        self.assertEqual(len(history),2)

    def test_fill_import(self):
        item=ledger.snapshot('ib',5,5,[],'Connector')
        trade=['broker-id','2025-01-03T11:00:00Z','XYZ','BUY',0.25,12.5,'USD']
        for _ in range(2):
            ledger.save([item],connector=True,trades=[trade])
        result=ledger.read()['journal']
        self.assertEqual(len(result['fills']),1)
        self.assertNotIn('broker-id',json.dumps(result))
        with self.assertRaises(ValueError):
            ledger.save([dict(item,total=7)],connector=True,trades=[trade[:3]+['SELL']+trade[4:]])
        self.assertEqual(ledger.read()['accounts']['ib']['total'],5)
    def test_changes_ignore_market_movement(self):
        def snap(rows):
            return ledger.snapshot('ib',100,0,[ledger.line(t,q,p,q*p) for t,q,p in rows],'Test')
        a=snap([('ABC',2,3),('DEF',3,5),('GHI',1,5),('JKL',2,3)])
        b=snap([('ABC',2,15),('DEF',1,2),('GHI',2,5),('XXX',7,3)])
        self.assertEqual([x['state'] for x in journal.changes(a,b)],['reduced','increased','removed','added'])
    def test_daily_last_only(self):
        for d,q in [('2025-01-01',2),('2025-01-02',1),('2025-01-02',3)]:
            ledger.save([ledger.snapshot('ib',q,0,[ledger.line('ABC',q,1,q)],'Test',day=d)])
        change=ledger.read()['journal']['changes']
        self.assertEqual(len(change),1)
        self.assertEqual((change[0]['before'],change[0]['after']),(2,3))
    def test_trade_republic_never_guesses_quantity(self):
        def sample(val):
            return ledger.snapshot('tr',val,0,[ledger.line('ABC',None,None,val)],'Test')
        self.assertEqual(list(journal.changes(sample(10),sample(20))),[])
    def test_missing_and_empty_trades_are_distinct(self):
        item=ledger.snapshot('ib',5,5,[],'Connector')
        ledger.save([item],connector=True)
        self.assertNotIn('fills',ledger.read()['journal']['checks'])
        ledger.save([item],connector=True,trades=[])
        self.assertEqual(ledger.read()['journal']['checks']['fills']['count'],0)

    def test_account_scope_without_example_data(self):
        with patch.dict(os.environ,PORTAL_ACCOUNTS='ib,bourso'):
            self.assertEqual(ledger.read()['accounts'],{})
            ledger.save([ledger.snapshot('bourso',7,7,[],'Test'),ledger.snapshot('lcl',18,18,[],'Test')])
            self.assertEqual(set(ledger.read()['accounts']),{'bourso'})
            self.assertEqual(ledger.read()['tracks']['net'],[])
    def test_consolidated_series(self):
        with patch.dict(os.environ,PORTAL_ACCOUNTS='ib,bourso,loan'):
            for key,day,amount,fx in [('ib','2025-01-01',120,1.2),('loan','2025-01-02',-40,1),
                                     ('bourso','2025-01-02',50,1),('ib','2025-01-03',132,1.2)]:
                ledger.save([ledger.snapshot(key,amount,0,[],'Test',day=day,fx=fx)])
            out=ledger.read()['tracks']
            self.assertEqual(out['net'],[['2025-01-02',110,1],['2025-01-03',120,2]])
            self.assertEqual(out['gross'][-1][1],160)
            self.assertEqual(out['bank'],[['2025-01-02',50,0]])
    def test_cash_excludes_insurance_and_debt(self):
        accounts={k:ledger.snapshot(k,v,c,[],'Test',fx=fx) for k,v,c,fx in
                  [('ib',120,12,1.2),('life',50,None,1),('loan',-10,None,1),
                   ('bourso',20,20,1),('a',30,30,1),('pea',50,5,1)]}
        amounts=portfolio.liquid(accounts)
        self.assertEqual([amounts['bank'],amounts['broker'],amounts['total']],[50,15,65])
    def test_quote_not_mixed_into_balance(self):
        item=ledger.snapshot('ib',100,0,[ledger.line('ABC',2,50,100)],'Test')
        ledger.save([item],connector=True,market={'ABC':[55,1736410700,10]})
        d=ledger.read()
        self.assertEqual(d['ibPrices']['ABC']['price'],55)
        self.assertEqual(d['accounts']['ib']['total'],100)
    def test_valuation_only_does_not_invent_new_quantities(self):
        ledger.save([ledger.snapshot('tr',100,0,[ledger.line('Test',10,10,100)],'Test')])
        capture({'tr':{'total':100,'cash':0,'rows':[['Test',100]]}})
        self.assertEqual(ledger.read()['accounts']['tr']['rows'][0]['qty'],10)
        capture({'tr':{'total':110,'cash':0,'rows':[['Test',110]]}})
        self.assertIsNone(ledger.read()['accounts']['tr']['rows'][0]['qty'])

    def test_real_holdings_require_shared_dates(self):
        for key in ('ib','pea','tr'):
            ledger.save([ledger.snapshot(key,12,2,[ledger.line('ABC',2,5,10)],'Test',day='2025-01-03')])
        ledger.save([ledger.snapshot('ib',15,3,[ledger.line('ABC',2,6,12)],'Test',day='2025-01-04')])
        self.assertEqual(ledger.read()['tracks']['held'],[['2025-01-03',30,0]])

    def test_archives_are_separate_from_balances(self):
        with ledger.database() as db:
            db.execute("CREATE TABLE security_archive(source TEXT,day TEXT,eur REAL)")
            db.execute("INSERT INTO security_archive VALUES('tr','2025-01-02',40)")
        d=ledger.read()
        self.assertEqual(d['tracks']['held_tr'],[['2025-01-02',40,0]])
        self.assertFalse(d['accounts'])
        self.assertFalse(d['tracks']['held'])
