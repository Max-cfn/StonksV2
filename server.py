import hashlib
import hmac
import json
import os
from pathlib import Path
import threading
import time

import ledger
import quotes
from capture import capture

BASE=Path(__file__).parent/'public'
STATIC={'/':'index.html','/style.css':'style.css','/app.js':'app.js','/mark.svg':'mark.svg',
        '/manifest.webmanifest':'manifest.webmanifest','/sw.js':'sw.js','/icon.png':'icon.png',
        '/icon512.png':'icon512.png','/reader.zip':'reader.zip'}
TYPE={'html':'text/html; charset=utf-8','css':'text/css','js':'text/javascript',
      'webmanifest':'application/manifest+json','svg':'image/svg+xml','png':'image/png','zip':'application/zip'}
HEADERS=[('Cache-Control','private, no-store'),('Referrer-Policy','no-referrer'),
         ('Cross-Origin-Resource-Policy','same-origin'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),
         ('Permissions-Policy','camera=(), microphone=(), geolocation=()'),
         ('Content-Security-Policy',"default-src 'self'; connect-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'")]
def authorized(env):
    user=env.get('HTTP_TAILSCALE_USER_LOGIN','').strip().lower()
    return bool(user and env.get('HTTP_HOST')==os.environ.get('PORTAL_HOST') and
                hmac.compare_digest(hashlib.sha256(user.encode()).hexdigest(),os.getenv('OWNER_SHA','-')))

def api(env,path,method):
    if path=='/api/state' and method=='GET':
        d=ledger.read()
        d["tracks"].update(quotes.basket(d["accounts"]))
        return dict(**d,quotes=quotes.prices,map=quotes.PARIS_MAP,trMap=quotes.TR_MAP,labels=quotes.LABELS,quoteCheck=quotes.attempt)
    if method!='POST' or env.get('CONTENT_TYPE','').split(';')[0]!='application/json':
        raise PermissionError
    origin=env.get('HTTP_ORIGIN','')
    header=env.get('HTTP_X_STONKS','')
    if path=='/api/capture' and header=='capture' and origin=='chrome-extension://'+os.environ['EXT_ID']:
        count=int(env.get('CONTENT_LENGTH') or '0')
        if not 1<=count<=150000:
            raise ledger.Reject('Taille non valide.')
        return {'updated':capture(json.loads(env['wsgi.input'].read(count)))}
    if origin=='https://'+os.environ['PORTAL_HOST'] and header=='portal' and path=='/api/refresh':
        quotes.refresh()
        return {'checked':quotes.attempt}
    raise PermissionError

def app(env,start):
    def respond(status,data,mime='application/json'):
        if not isinstance(data,bytes):
            data=json.dumps(data,allow_nan=False).encode()
        start(status,HEADERS+[('Content-Type',mime),('Content-Length',str(len(data)))])
        return [data]
    try:
        if not authorized(env):
            raise PermissionError
        path,method=env['PATH_INFO'],env['REQUEST_METHOD']
        if path in STATIC and method=='GET':
            file=BASE/STATIC[path]
            return respond('200 OK',file.read_bytes(),TYPE[file.suffix[1:]])
        if path.startswith('/api/'):
            return respond('200 OK',api(env,path,method))
        return respond('404 Not Found',{})
    except PermissionError:
        return respond('403 Forbidden',{'error':'Accès réservé au propriétaire Tailscale.'})
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):
        return respond('422 Unprocessable Entity',{'error':'Lecture incomplète. Dernières données conservées.'})
    except Exception:
        return respond('500 Internal Server Error',{'error':'Service indisponible.'})

if __name__=='__main__':
    from waitress import serve
    os.umask(0o077)
    assert all(os.environ.get(k) for k in ('PORTAL_HOST','OWNER_SHA','EXT_ID'))
    ledger.init()
    threading.Thread(target=quotes.background,daemon=True).start()
    threading.Thread(target=quotes.history_worker,daemon=True).start()
    serve(app,host='0.0.0.0',port=8080,max_request_body_size=160000,threads=6,expose_tracebacks=False)
