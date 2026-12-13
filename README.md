# Stonks

A private, read-only portfolio dashboard in French. It consolidates a USD brokerage account, a PEA, a Trade Republic account, current and savings accounts, life insurance and a student loan. One owner per installation.

## Data flow

- The browser reads the dashboard every 15 seconds while visible. This request does not authenticate with a bank.
- The optional Chrome reader checks supported French portfolio pages every 15 seconds. It sends changed values plus a heartbeat every two minutes while the matching view is available. The website may display cached data. A read timestamp is not an exchange timestamp.
- The IBKR importer also accepts an explicit account snapshot and optional executions and PortfolioAnalyst time series through standard input. No API credentials, cookies, account numbers, login form content or personal configuration belong in this repository.
- The server checks public quote symbols on Yahoo Finance during the workweek. Only symbols are requested. Prices may be delayed or unavailable. The dashboard keeps them separate from account values.
- No orders, transfers or bank login automation. No external fonts, analytics or offline balance cache.

## Installation

Requires Docker Compose v2, Python 3.11+, OpenSSL and a Tailscale node owned by the intended user. Use a dedicated machine or a trusted host. Serve forwards identity headers. Never put this service behind Funnel or an untrusted proxy.

Run as an administrator in this checkout, on a fresh install. Use a free port in place of 8445 if needed. Create the local configuration once. Preserve it across upgrades.

```sh
umask 077
mkdir -p /etc/stonks-portal
python3 icons.py
python3 - <<'PY'
import json, hashlib, subprocess
from pathlib import Path
from package_reader import build
status=json.loads(subprocess.check_output(['tailscale','status','--json']))
node=status['Self']
assert not node.get('Tags')
login=status['User'][str(node['UserID'])]['LoginName']
assert login
host=node['DNSName'].rstrip('.')+':8445'
key=subprocess.check_output(['openssl','genrsa','2048'])
pub=subprocess.check_output(['openssl','rsa','-pubout','-outform','DER'],input=key)
import base64
public=base64.b64encode(pub).decode()
eid=build(host,public,'public/reader.zip')
with Path('/etc/stonks-portal/owner.env').open('x') as out:
    print('PORTAL_HOST='+host,file=out)
    print('OWNER_SHA='+hashlib.sha256(login.lower().encode()).hexdigest(),file=out)
    print('EXT_ID='+eid,file=out)
    print('READER_PUBLIC_KEY='+public,file=out)
PY
docker compose up -d --build
tailscale serve --bg --https=8445 http://127.0.0.1:8795
tailscale serve status
```

Open the indicated tailnet-only address on a second device signed in to the same Tailscale user. The loopback port must return 403 without the Serve identity. Local administrators can read the volume or emulate headers, so secure the host. The SQLite volume is persistent and is not independently encrypted. Use encrypted storage and protect backups. A new clone needs the original configuration and reader public key to rebuild an extension with the same ID.

Optional settings in the environment file are ASSET_NAMES (JSON dictionary of symbol or ISIN to display name) and MARKET_MAP (JSON dictionary of supported PEA ISINs to EUR quote symbols). Do not commit the environment file, compiled extension, private mappings, screenshots or database. Generate the icons and extension before each build. Use `python3 package_reader.py "$PORTAL_HOST" "$READER_PUBLIC_KEY"` with the original values and check that EXT_ID matches.

## Daily positions

Open Positions for the journal of IBKR fills and daily position changes. A scheduled external reader can push daily snapshots and executions over standard input. See [the data specification](docs/data.md) for input formats, display limits and the distinction between an execution, a change in quantity and a change in market value. The dashboard cannot renew expired bank sessions.

## Activate the reader

Download the zip from the authenticated Connections page, extract it to a permanent directory and use Chrome's Load unpacked command in developer mode. Reload the selected tab after installation or sign-in. A green OK badge means the server accepted a reading. Disable the extension to disconnect. Closing a tab, suspending Chrome, an expired login, a changed page or a missing field can interrupt updates.

Supported views and limitations are documented in [the data specification](docs/data.md). Install the dashboard on iOS through Share → Add to Home Screen in Safari. The phone needs Tailscale. The Chrome reader runs separately on desktop.

## Tests

```sh
python3 -m unittest discover -s tests -v
node --check public/app.js
node --check extension/relay.js
node --test tests/reader.cjs
```

Tests use synthetic values and temporary SQLite files. An authorized live session is required for end-to-end account checks.
