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

Each person runs **their own copy** on a trusted Linux server. Cloning the repository does not grant access to data, a Tailscale network, a broker, or the owner's scheduled tasks. The default profile supports a single USD IBKR account and the French web views described in [docs/data.md](docs/data.md). It is not a multi-user hosted service.

Choose an unused HTTPS port and the desired accounts. With an active Tailscale session, run the following from the repository root on a fresh machine. The setup command refuses to overwrite an existing profile.

```sh
sudo python3 setup_portal.py --accounts ib,pea,bourso,tr
sudo docker compose up -d --build
sudo tailscale serve --bg --https=8445 http://127.0.0.1:8795
tailscale serve status
```

Omit --accounts to enable all supported sources. The configuration is in /etc/stonks-portal/owner.env. On upgrades run `sudo python3 setup_portal.py --rebuild` before rebuilding the image to preserve the extension ID. Use the same HTTPS port for setup and Serve. Do not mix profiles or share volumes across owners. Start with an empty volume. Import your own data through the browser reader or the standard input importer. No sample financial values are included.

| PORTAL_ACCOUNTS key | Included data |
| --- | --- |
| ib | Interactive Brokers stocks, USD base, EUR and USD cash |
| pea | BoursoBank PEA, including its cash |
| bourso | BoursoBank current account |
| tr | Trade Republic securities and cash |
| lcl | LCL current account |
| a, youth | Livret A and Livret Jeune |
| life | LCL life insurance |
| loan | Outstanding LCL study loan |

Choose keys separated by commas without spaces. Changing the selection filters ingestion and display. It does not erase previously stored readings. For strict data minimization, load the reader only for the views you intend to use. The reader is optional, requires reloading the relevant page on login, and does not unlock any institution. Some bank layouts differ between users. New banks, additional accounts of the same type and other currencies require code changes.

Optional settings in the environment file are ASSET_NAMES (JSON symbol or ISIN to display name), MARKET_MAP (JSON PEA ISIN to EUR quote symbol) and TR_MARKETS (JSON display name to [quote symbol, currency]). Use single quotes around JSON in the environment file. Set MARKET_QUOTES=0 to avoid sending reference symbols to Yahoo. Never commit the environment file, compiled extension, private mappings, screenshots or database. SQLite is not encrypted by the app. Protect the host, use encrypted storage and prevent untrusted processes from reaching the local listener.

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
