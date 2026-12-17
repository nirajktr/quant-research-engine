# Crypto Derivatives Research Engine

**Research prototype; all exchange requests are public/read-only. No real orders, credentials, transfers or execution gateway.** Results are evidence about the sampled data, not a guarantee of profit.

## Start here (Windows PowerShell, Python 3.11 or 3.12)

Extract the ZIP to a regular folder. Open PowerShell in `quant-research-engine`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_backtest.py
.\.venv\Scripts\python.exe run_second_holdout.py
.\.venv\Scripts\python.exe run_margin_audit.py
.\.venv\Scripts\python.exe run_robustness.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

On macOS/Linux use `python3 -m venv .venv` and replace the Windows interpreter with `.venv/bin/python`. Open the dashboard URL printed by Streamlit, usually http://localhost:8501.

### Live READ-ONLY research

```powershell
.\.venv\Scripts\python.exe run_scanner.py
.\.venv\Scripts\python.exe run_paper_trading.py --cycles 3 --interval 60 --capture-carry
```

For continuous polling, omit `--cycles`; stop with Ctrl+C. Use the dashboard in a separate terminal. Snapshot output goes to `results/live/`; every cycle captures raw quotes and diagnostics. This can grow quickly. The included paper state is from the actual research session: zero simulated entries; restart with preserved log or move the existing paper_state.json, carry_state.json and paper event logs to a dated backup to explicitly initialize a new experiment (do not erase prior records). Only run one paper process per folder. The paper pair module requires a second scan and fresh depth; zero pairs is a legitimate result. Marks are indicative bids, not guaranteed exit prices. `--capture-carry` also launches a quote-proxy carry ledger; it failed closed on HTTP 451 from the global futures endpoint in this environment. Do not attempt to evade regional restrictions. No live P&L for carry was observed.

### Rebuild the dataset and reproduce

Included inputs are archived public data retrieved in this session, not generated fixtures.

```powershell
.\.venv\Scripts\python.exe download_data.py --start 2023-01 --end 2026-11
.\.venv\Scripts\python.exe run_backtest.py
.\.venv\Scripts\python.exe run_second_holdout.py
.\.venv\Scripts\python.exe run_margin_audit.py
.\.venv\Scripts\python.exe run_robustness.py
.\.venv\Scripts\python.exe run_binary_history.py
```

Public Binance archive ZIPs are cached locally (manifest SHA-256 is of retrieved bytes, not compared to exchange-published checksum files); timestamps normalized to UTC and 8h. Missing records or invalid data fail closed. No account required. Historical Kalshi diagnostic fetches 7 dated events and 9 listing-based strike quantiles per event, with error logs. Public API responses can change; the ZIP includes captured inputs and original outputs. Historical data may carry redistribution restrictions: use the included files for private research; verify terms before publishing.

### Code layout

- `src/quant_engine/data.py`: archive ingestion and timestamps.
- `backtest.py`, `second_holdout.py`, `margin_check.py`, `robustness.py`: two-asset carry ledger, frozen selection, margin audit, stress and statistical checks.
- `pricing.py`: Black-76, IV inversion, forward Greeks, constrained raw SVI, numerical digital probabilities/density.
- `exchanges.py`, `scanner.py`: public exchange APIs, option quotes, maturity diagnostics, strict same-event nesting checks, depth sweep.
- `historical_binary.py`: quote-candle diagnostic and descriptive calibration.
- `paper.py`, `carry_paper.py`: persistent read-only simulated monitoring.
- `dashboard.py`: Streamlit dashboard; `tests/`: unit/integration-like deterministic tests.
- `results/`: frozen trial results, ledgers, drawdowns, performance charts, live capture records.
- `research/`: memo and execution logs; `notebooks/`: analysis notebook; `config.yaml`: assumptions.

## What was established and what wasn't

Always-on BTC+ETH long spot/short equal-base-unit linear perpetual capture produced positive fee/slippage-assumed historical carry in both chronological holdouts. It did **not** beat a hypothetical 4% annual cash hurdle in either and is not proven alpha. Global futures availability and executable capacity are not established. No historical full order book data for Deribit/Kalshi was acquired; binary options-diagnostic comparisons are deliberately not executable trade signals because settlement reference and time differ. Per-maturity SVI is checked for numerical strike-range static arbitrage only; no global calendar-arbitrage-free surface, exact settlement replication, or full options chain replay.

The code deliberately does not claim that any orderbook snapshot was filled, that high Sharpe establishes free arbitrage, or that the short paper run is a valid forward performance estimate. Review the research memo before interpreting results.

Optional audited L2 sample: run `python run_depth_audit.py` after a scanner run. The included audit collected six actual Deribit near-ATM options books; calibration itself uses top-of-book summaries.
