# Data specification

## Scope and trust boundary

The design replaces the previous general-purpose aggregator with a single-owner, read-only deployment. The runtime has no access to the former application, banking credentials, trading endpoints, or the GitHub repository. The local hostname, extension identity and owner digest are deployment settings. The receiver checks the exact Host, Serve identity, extension origin, JSON content type and request marker. An extension ID is a public identifier, not a secret. Do not expose the container to untrusted local clients.

## Sources

- Interactive Brokers UK Client Portal in French, dashboard Positions. Supports USD equities, with EUR and USD cash and base currency USD. The reader uses a reconciliation tolerance for accrued amounts. Initial EUR conversion requires a reliable IBKR rate or cash in both currencies including at least EUR 10. A recent precise rate is retained when the change is within rounding tolerance.
- Trade Republic web, boards page, savings panel open. Requires the complete list of positions, not favorites. Amounts come from displayed valuations. Quantity and tax basis are unknown on that view and are not inferred. A separately verified quantity and average cost survive an identical valuation. A changed valuation without a verified quantity falls back to value-only mode. Cash is separate from the savings list.
- BoursoBank PEA, Positions tab. Reads the securities table, total including cash, and checking balance. LCL balances visible through aggregation use the same source keys, never extra accounts. An LCL reading has priority on the same day. Unchanged indirect amounts keep their original timestamps.
- LCL French account overview, savings overview, and individual loan detail. The reader targets a single checking account, Livret A, youth savings, life insurance and one student loan. It uses negative outstanding principal, never the original principal shown in the credit overview. It does not infer a future repayment from an installment amount.

This is not a general parser for arbitrary account layouts. Additional accounts, product types, regional portals, virtualized tables or a website redesign can require changes. Investigate stale timestamps instead of treating absent holdings as zero. Each position list is checked against its account total. A failed batch is not committed. The most recent valid observation remains in view. Direct Chrome readings are not a guarantee of upstream freshness.

## PortfolioAnalyst and IBKR import

Feed JSON on standard input to `docker compose exec -T dashboard python ledger.py`. Use keys summary (object), positions (array), balances (array) matching the IBKR connector's account summary, positions and currency balances outputs. Optionally add history with rows [ISO day, USD NAV, cumulative TWR fraction] in one consistent measurement window. Omit account identifiers. The connector is not embedded in this service. A separate authorized process must supply these data.

The NAV chart includes transfers. Performance rebases the TWR series at the first displayed observation. Rolling series chain at the last available common date. Without overlap the new NAV is kept and returns remain unknown. Daily net worth starts when every selected source has an observation. Subsequent points carry forward the last known balances for accounts that did not update. The graph identifies the number of carried balances and never imputes observations before the first reading. IBKR's standalone USD chart includes independent PortfolioAnalyst history. Balances use the broker FX rate, not the current indicative quote. Indicative estimates multiply observed quantities by reference prices and convert USD at the reference FX rate. The optional market field in the IBKR import maps each held symbol to [last price, UTC epoch seconds, change percent or null]. The latest eligible observation between the broker snapshot and the public quote is used. Missing quantities or prices fall back to broker-reported values and remain outside the refreshed count. They never alter recorded balances.

## Maintainability

A single Python service and SQLite database avoid an external identity provider and background password storage. Retain the latest 120 observations per source per day. Make database backups with the SQLite backup API. Review the reader as website markup changes. Restore by deploying a verified release against the original volume and local configuration. Do not revert to the old upstream sync workflow automatically.

## Reading position changes

The connector imports execution records separately from position snapshots. The optional trades array contains one row per confirmed USD stock or ETF fill, with values in this order: unique execution identifier, UTC ISO timestamp, symbol, BUY or SELL, filled quantity, price, USD. The importer hashes the execution identifier before writing to disk. No order ID or account number is needed. A repeated fill is ignored. A conflicting fill fails the batch. Cash conversions and commissions are not included. Trade-only batches can be sent separately to the same entry point when the transport has a small payload limit.

Each daily comparison uses the last available observation of two consecutive observed dates, over up to 32 calendar observations per source. Only symbols and quantities are compared. Transfers and splits are not classified as fills. The Trade Republic view exposes valuations only, so it only contributes changes in membership. Executions can include round trips that daily deltas miss. The server exposes up to 200 recent fills and 150 changes. Last check timestamps are recorded independently of the browser heartbeat. The server does not store a connector token or schedule jobs by itself.
