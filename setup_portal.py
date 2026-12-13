"""Prepare a fresh owner-scoped deployment without cloning any account data."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import os
import subprocess
from package_reader import build
from icons import icon
from portfolio import ALL

def prepare(host,login,accounts,config,public=None):
    if not login.strip() or not accounts or set(accounts)-set(ALL):
        raise ValueError('Specify an owner and supported accounts')
    if config.exists():
        raise FileExistsError('Configuration already exists, use --rebuild')
    if not public:
        private=subprocess.check_output(['openssl','genrsa','2048'])
        der=subprocess.check_output(['openssl','rsa','-pubout','-outform','DER'],input=private)
        public=base64.b64encode(der).decode()
    eid=build(host,public,'public/reader.zip')
    config.parent.mkdir(parents=True,exist_ok=True)
    with config.open('x') as out:
        print('PORTAL_HOST='+host,file=out)
        print('OWNER_SHA='+hashlib.sha256(login.lower().strip().encode()).hexdigest(),file=out)
        print('EXT_ID='+eid,file=out)
        print('READER_PUBLIC_KEY='+public,file=out)
        print('PORTAL_ACCOUNTS='+','.join(dict.fromkeys(accounts)),file=out)

def rebuild(config):
    rows=dict(l.split('=',1) for l in config.read_text().splitlines() if '=' in l and not l.startswith('#'))
    eid=build(rows['PORTAL_HOST'],rows['READER_PUBLIC_KEY'],'public/reader.zip')
    if eid!=rows['EXT_ID']:
        raise ValueError('Extension ID mismatch')

def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser()
    cli.add_argument('--accounts',default=','.join(ALL))
    cli.add_argument('--port',type=int,default=8445)
    cli.add_argument('--rebuild',action='store_true')
    args=cli.parse_args()
    env=Path('/etc/stonks-portal/owner.env')
    if args.rebuild:
        rebuild(env)
    else:
        status=json.loads(subprocess.check_output(['tailscale','status','--json']))
        node=status['Self']
        if node.get('Tags') or not node.get('Online') or not 1<=args.port<=65535:
            raise ValueError('An online, user-owned Tailscale node and a valid port are required.')
        owner=status['User'][str(node['UserID'])]['LoginName']
        host=node['DNSName'].rstrip('.')+':'+str(args.port)
        prepare(host,owner,args.accounts.split(','),env)
    Path('public/icon.png').write_bytes(icon(192))
    Path('public/icon512.png').write_bytes(icon(512))
    print('Local assets prepared. Review the owner and account selection before deployment.')

if __name__=='__main__':
    main()
