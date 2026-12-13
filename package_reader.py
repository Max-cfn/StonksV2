"""Build the Chrome folder and a matching origin allowlist without financial data."""
import base64,hashlib,io,json,re,sys,zipfile
from pathlib import Path

def build(host,public,out):
    if not re.fullmatch(r'[a-z0-9.-]+\.ts\.net:\d{2,5}',host):
        raise ValueError('Invalid host')
    sha=hashlib.sha256(base64.b64decode(public,validate=True)).hexdigest()[:32]
    eid=''.join(chr(97+int(v,16)) for v in sha)
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in ('manifest.json','read.js','relay.js'):
            content=(Path('extension')/name).read_text(encoding='utf-8')
            z.writestr(name,content.replace('__PORTAL__','https://'+host).replace('__KEY__',public))
    return eid

if __name__=='__main__':
    print('EXT_ID='+build(sys.argv[1],sys.argv[2],'public/reader.zip'))
