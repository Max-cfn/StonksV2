from unittest import TestCase
from unittest.mock import patch
import hashlib,io,json,tempfile,os
import ledger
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
