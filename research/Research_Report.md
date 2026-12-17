# Crypto Derivatives Relative-Value Research
**Internal research memo — December 16, 2026 (US Eastern)**  
**Status:** research prototype; no verified deployable alpha; no real orders  
**Scope:** BTC and ETH options, prediction markets, and linear perpetual funding carry

## 1. Executive summary

The project tested three research families: Deribit options-implied versus Kalshi binary probabilities; nested same-event threshold inequalities; and BTC/ETH spot-perpetual funding carry. We obtained public exchange responses, fitted actual option-quote slices, collected public historical archive data and actual Kalshi quote candles, and ran a persistent paper scanner.

**The strongest historical candidate is simple, always-on funding carry**, not a novel signal: long spot and short the same base-unit quantity of USDT-margined perpetuals. Five carry rules were compared on 2023 training and 2024 validation data, with the model and parameters frozen before the 2025 holdout. The 2025 total net return was **+1.965%**, with a raw annualized Sharpe of **12.48**. The subsequent January–November 2026 fixed-rule holdout produced **+0.731%**, raw Sharpe **6.08**. Both are positive after modeled costs, but neither clears a hypothetical 4% annual cash hurdle. A high zero-hurdle Sharpe mainly reflects tiny measured net basis volatility, not evidence of an economically attractive or executable alpha. Two round trips per holdout are insufficient independent trade evidence. No verified live carry fills occurred; global futures data access returned HTTP 451.

The binary market research did not identify an actionable opportunity in the observed sample. The main issue is the comparison of unlike settlement definitions and times. Across an initial snapshot plus three paper scans, none of 598 modeled side-level comparisons was within the configured 15-minute expiry tolerance. The historical nested-strike diagnostic had **0 qualifying quote-candle comparisons out of 1,956**; 3 forward scanning cycles logged **0 qualifying pairs**. No positive binary P&L is claimed.

**Research conclusion:** retain the code and data as a platform for studying the funding premium and binary contract microstructure. Do not represent the result as a proven arbitrage or a fully validated live strategy.

## 2. Market structure and data sources

| Source | Data acquired and verified | Quality and restrictions |
|---|---|---|
| Binance public data archive | 282 monthly ZIPs for spot 8h klines, USDT-M perpetual 8h klines and realized funding; 24 additional 2025 mark-price ZIPs | Actual retrieved data, 8,580 aligned asset-time rows (4,290 per asset), Jan 2023–Nov 2026. Bar opens are fill proxies; high/low depth not available. SHA-256 of retrieved bytes stored; ZIP CRC checked. |
| Deribit public REST | Actual BTC/ETH option instruments, bid/ask summaries, forward and spot indices; sampled option L2 book audit | No synchronized historical chain or L2 replay; no executable hedge claim. Snapshots timestamped; per-maturity strike-range fitting only. |
| Kalshi public REST | 708 market listings per live scan (318 BTC, 390 ETH), series metadata/fees, orderbook integration, historical hourly best bid/ask candles and finalized outcomes | 7 dated events, 26 contracts with valid two-sided quotes, 1,120 candle rows. Aggregate quotes, no historical depth or reliable simultaneous fills. |
| Polymarket CLOB | Attempted public market request | HTTP 403 in this environment; no data used. |
| Global Binance futures REST | Attempted public read-only ticker/funding access | HTTP 451; paper carry ledger stays empty. No restriction bypass. |

API requests used verified public GET endpoints. No private keys or trading API methods. Data ingestion rejects missing UTC dates; spot files after 2024 can carry microsecond timestamps. Funding timestamps are checked near 8-hour boundaries and rounded; signals use at least one complete funding interval lag. The code uses actual realized funding rates, not simulated funding or fabricated order books.

### Settlement distinction

Deribit inverse options use base-coin settlement and a Deribit index delivery average over a 30-minute window at expiry (typically 08:00 UTC). Retrieved Kalshi BTC/ETH rules specify the CF Benchmarks real-time index and a sixty-second averaging observation before market close. Same-underlying labels are therefore not sufficient. Settlement index, averaging window, strike rounding, timestamp, and numeraire must match before calling any trade a riskless replication.

## 3. Hypothesis ranking and research budget

Ranking reflects **research priority, not estimated live profitability**. A bounded experiment selected five carry rules, a seven-event threshold candle sample, one initial live scanner and three forward scans. No indefinite parameter search.

| Rank / hypothesis | Mechanism, likely counterparties, persistence | Needed data and payoff / principal failure mode | Independent feasibility / status |
|---|---|---|---|
| 1. Funding carry / basis | Leveraged longs pay shorts to keep perpetual near spot; demand for leverage and collateral frictions | Executable spot and perp quotes, mark funding, margin/fees. Long spot/short perp collects positive funding; basis, custody, collateral/rate reversals, USDT depeg can overwhelm it | Historical candidate; bar-proxy net positive, not hurdle-positive |
| 2. Threshold monotonicity | Fragmented quotes, stale or inattentive resting liquidity | Matched nested payout rules and synchronous L2 depth; buy low-strike YES and high-strike NO below $1 total. Non-atomic legs, cancellation and fee rounding | Most straightforward retail research screen; no qualifying pairs observed |
| 3. Options-implied probabilities / digital replication | Different participants and hedging demand in options vs retail prediction events | Synchronous Deribit option L2 and event L2, aligned index/time, financing and replication. Model/numeraire/risk-premium or settlement mismatch | Implemented diagnostic; not arbitrage, no eligible aligned comparison |
| 4. Favorite–longshot / tail bias / calibration | Lottery-like demand for unlikely events; different belief distributions | Large independent event sample and trade-time quote depth, pre-specified Brier and log-loss tests. Overlap, adverse selection, tail risk | Initial descriptive bins only; 26 nested contracts across 7 events insufficient |
| 5. Mutually exclusive/exhaustive baskets | Leg segmentation or asynchronous prices | Rule-verified complete outcome partition; executable all-leg asks. Edge if basket cost < payoff floor; execution and resolution risk | Not tested beyond nested pair logic |
| 6. Cross-market arbitrage | Venue onboarding and collateral segmentation | Exact fungible payout across venues, synchronized depth and all fees; failed hedge, capital lock, regional restrictions | No matching verified Polymarket access; no empirical claim |
| 7. IV skew and term-structure inconsistencies | Dealers hedge inventory and tail risk across maturities | Historical synchronized surface, bid/ask, calendar/butterfly constraints and executable hedge quotes. Carry, spreads, smile dynamics | SVI strike slices only, no calendar-trade test |
| 8. Stale quotes / spot lead–lag | Market makers update asynchronously during spot moves | Millisecond ordered exchange timestamps, L2 updates, observed latency and queue fills; stale quote often unfillable | No historical L2; not tested |
| 9. Orderbook imbalance / short-term mean reversion | Liquidity shocks and passive inventory rebalancing | Fine-resolution L2 sequence and trades; spread capture vs adverse selection, capacity and queue | Not tested; infrastructure/latency limitations |
| 10. Other probability miscalibration | Beliefs or event rules differ from physical outcomes | Point-in-time forecasts, conditional calibration by regime and settlement. Selection and correlated outcomes | Not tested as executable signal |

## 4. Pricing and signal framework

For forward F, strike K, time T, volatility σ and discount D = exp(-rT), Black-76:

- d1 = [ln(F/K) + σ²T/2] / (σ√T); d2 = d1 − σ√T.
- Call C = D[F Φ(d1) − K Φ(d2)]. Put-call parity: C − P = D(F − K).
- Constant-vol cash digital value is DΦ(d2); **with a strike-varying smile, the total strike derivative is necessary**.
- Risk-neutral tail probability Q(S_T > K) ≈ [C(K−h) − C(K+h)]/(2hD).
- Density ≈ [C(K−h) − 2C(K) + C(K+h)]/(h²D).

For each observed maturity, use the median quoted forward, quote-denomination conversion using index spot, out-of-the-money two-sided options, numerical IV inversion, and raw SVI total variance w(k) = a + b[ρ(k−m) + √((k−m)² + s²)], k = ln(K/F). A multi-start nonlinear least-squares fit uses weights inversely related to IV spread. Constrain positive minimum total variance, bounds and wing slope; reject numerically nonmonotonic or nonconvex calls on the observed range. This is not a formal global proof of butterfly/calendar freedom. No unsupported extrapolation at strike wings; no time interpolation. Finite-difference width and deviation from constant vol, quote spread and fit error give a heuristic uncertainty band, not statistical confidence. The code implements forward delta/gamma, vega and fixed-forward theta.

Model diagnostics: for YES, indicative gross discrepancy is Q − ask; conservative model discrepancy subtracts uncertainty, assumed slippage and fee. Analogous complement for NO. Because Q is not a physical forecast and settlement contracts differ, these figures are **never paper trade triggers**. 38 side-level diagnostics across four scans exceeded 3 cents by that heuristic; all comparisons had at least a six-hour expiry gap or greater in their corresponding scans. These are non-comparable model diagnostics, not 38 opportunities.

Nested pair theorem: if K₁ < K₂ and both events observe precisely the same index, time, calculation and rounding rule, YES(S>K₁) + NO(S>K₂) has payoff at least $1. Compare provably matched rule texts, consume opposite-side bids to derive asks, sweep quantity, add general quadratic fees and round conservatively to full cents. Threshold: at least $0.02 per contract net of 1c per-leg extra slippage. 10 contracts per simulated pair, max 5 simultaneous pairs, one position per event, $1,000 experimental paper cash. Revalidation occurs on another scan and another fresh depth request. This is still not atomic execution; fills are simulated. Pair payoff may be $2 if underlying is between thresholds.

Reference Kalshi general event fee: estimated taker fee = 0.07 × series multiplier × C × p(1−p), with conservative rounded fees. Series metadata is requested live. July 2026 fee changes include subcent rounding rules, so full-cent rounding is deliberately conservative; the historical diagnostic assumes the standard multiplier for sampled KXBTCD. Deribit option fees/hedging are not charged to diagnostics because no option trades are proposed or simulated.

## 5. Carry model and execution methodology

Equal capital sleeves: 5,000 USDT allocated to each asset. At entry buy q = 40% × sleeve equity / max(spot open, perp open) units of spot and short q units of linear perpetual. Fixed base units until next exit, no short spot or borrow. Hold remaining capital as stylized collateral/reserve. No forced rebalancing inside a position; gross notional can drift materially with price (e.g. training gross utilization exceeded 100% of sleeve equity), a major capital-risk caveat. Entry and exit use historical aligned 8h opening prices as fill proxies, not actual best bid/ask. Assumed all-in costs: 12 bps per spot leg and 6 bps per futures leg, applied on each open and close, inclusive of modeled slippage and commissions. Actual account and product schedules can differ.

For a held q and consecutive bars t−1, t:

- Basis P&L = q[(S_t − S_(t−1)) − (P_t − P_(t−1))].
- Short funding P&L = q × P_t × realized funding rate_t.
- Net portfolio cash P&L = basis P&L + funding P&L − modeled costs.

Separate audit substitutes historical mark-price open for funding notional and inspects short-account margin at intrabar mark highs. Assumed 15% buffer and stylized 0.5% maintenance are not venue liquidation rules.

Rules: always on; trailing nine realized funding observations, shifted one interval, >0, >0.5bp, >1bp, >1.5bp per eight-hour interval. Train on 2023. Among rules with positive train and validation net returns, maximize 2024 raw validation Sharpe. Freeze in selection.json. Each split independently starts with same cash; forced liquidations at final observation are charged closing fees. 2025 holdout untouched until selection was saved, followed by separate Jan–Nov 2026 holdout without retuning. Quarterly anchored walk-forward audit on pre-2025 data is included. Daily portfolio mark-to-market returns, 365 calendar days annualization. Zero-hurdle Sharpe uses mean daily return/std × √365; cash-hurdle Sharpe subtracts a hypothetical 4% annual cash return converted to a daily rate. No intraday Sharpe inflation by treating overlapping trades as independent. Benchmark equal-weight daily spot return, not an investible cash benchmark; first benchmark daily return is neutral because no previous in-window close.

## 6. Results

### Model selection (returns below are net of modeled trading costs, but not excess returns)

| Rule | 2023 train total return | 2024 validation return | Validation raw Sharpe | Selected |
|---|---:|---:|---:|---|
| Always | +5.28% | +7.39% | 14.97 | Yes |
| Positive trailing funding | +2.65% | +6.76% | 13.24 | No |
| Above 0.5bp | −1.13% | +4.86% | 8.76 | No |
| Above 1bp | +0.06% | +2.38% | 5.27 | No |
| Above 1.5bp | −0.12% | +1.24% | 2.99 | No |

Selective switches increased costs and often performed worse than simple carry. The naive carry benchmark is the selected strategy itself, so no incremental signal alpha is demonstrated.

### Frozen historical holdouts

| Metric | 2025 | Jan–Nov 2026 |
|---|---:|---:|
| Portfolio days | 365 | 334 |
| Net total return | **+1.965%** | **+0.731%** |
| Annualized compounded return | +1.965% | +0.799% |
| Annualized daily volatility | 0.156% | 0.131% |
| Annualized raw Sharpe (0 cash hurdle) | **12.48** | **6.08** |
| Annualized Sortino | 20.46 | 8.40 |
| Maximum drawdown (bar marks) | −0.067% | −0.157% |
| Calmar | 29.41 | 5.09 |
| Funding P&L | 209.77 USDT | 85.38 USDT |
| Basis P&L | 0.54 USDT | −0.73 USDT |
| Modeled fees/slippage | 13.80 USDT | 11.60 USDT |
| Net P&L on 10,000 USDT | 196.50 USDT | 73.05 USDT |
| Completed sleeve trades | 2 | 2 |
| Profitable sleeve trades | 2/2 | 2/2 |
| Profit factor | Undefined (no losing completed sleeve) | Undefined |
| Average P&L per sleeve round trip | 98.25 USDT | 36.53 USDT |
| Turnover / initial portfolio | 1.53× | 1.29× |
| Mean gross exposure / equity | 79.31% | 63.04% |
| 4% cash-hurdle excess Sharpe | −12.68 (mark-adjusted) | −23.89 |

![2025 holdout performance](../results/performance.png)

The daily bar proxy reports extremely low volatility because opposing positions nearly cancel directional price movements. This is not a trustworthy live risk estimate: USDT depeg, exchange custody/default, liquidation, gap risk, failed hedges, delayed transfers, sudden funding reversals, and cash yield are not captured by the daily marks. Market liquidity is not proven; capacity is unknown. Dollar labels elsewhere in dashboard refer to nominal USDT, not guaranteed USD equivalence.

### Stress, robustness, and economic interpretation

| Scenario | 2025 net return | 2026 Jan–Nov net return |
|---|---:|---:|
| Base assumed costs | 1.965% | 0.731% |
| 2× costs | 1.827% | 0.615% |
| 3× costs | 1.689% | 0.499% |

An extra interval of signal delay does not alter an always-on rule. Positive raw carry persisted under the specified fee stresses but decayed markedly in 2026. Bootstrap (2,000 circular block resamples, 14 days) produces conditional 95% total-return ranges of 1.51–2.48% in 2025 and 0.31–1.14% in 2026. Conditional raw Sharpe ranges 7.74–18.85 and 2.21–12.47. Joint centered block resampling of all five validation strategies gives a family-max zero-return null p-value 0.00050 (minimum resolution). These estimates **do not establish excess returns**, independence of settlement periods, stable future funding, or realistic tail risk. Nonstationarity and some multiple-testing assumptions are important. A formal deflated Sharpe including all prior research outside the session was not computed. 2025 spot benchmark total return −6.88%; return-series BTC/ETH equal-weight spot beta 0.00033. The contemporaneous 30-day >=5% bull/<=−5% bear/sideways buckets all show positive mean carry returns on this sample; these ex-post categories are descriptive, not predictive.

2025 mark audit: replacing the funding notional proxy by actual mark openings gives total return 1.96506%. Short-account minimum historical margin ratios at 8h mark highs: BTC 88.69%, ETH 70.43%, neither under 15% assumed buffer. These are stylized checks for 2025 only; no liquidation model, insurance/ADL, exact funding-time mark trades or other periods' intrabar balances. The large fixed-notional position drift and all omitted risks must be addressed before any forward allocation.

## 7. Historical binary diagnostic

Seven events from September 1–7, 2026, predetermined dates and nine equally spaced listed strike quantiles per event (sampling based on listing, not outcomes). Hourly candle closes before market expiry; retain valid positive bid and ask strictly below $1. 63 selected contracts were requested; 26 had valid quote data. 1,120 rows, 1,956 same-rule pair checks. **Zero** qualified at the fee/slippage-adjusted 2-cent threshold. Zero persisted to next hour. Candle aggregate close prices are asynchronous and lack depth, so even a positive indicative result would not establish a fill. One early quote midpoint per valid contract compared to finalized outcome gives Brier score 0.1418, purely descriptive with 7 highly clustered underlying events; no claim of calibrated alpha or significance.

## 8. Live collection / forward status

One initial scan plus three paper cycles on December 16 US Eastern (December 17 UTC), from 01:47 UTC to ~01:52 UTC. Response data and timing are retained in results/live. The paper portion ran approximately 2 minutes 47 seconds (01:49:17–01:52:04 UTC); no qualified pair, no open/closed paper position, hypothetical $1,000 cash unchanged. 708 listings per scan, 20–21 fitted option maturity slices. No exact time-aligned model comparisons. Six actual near-ATM Deribit orderbooks were sampled (3 BTC, 3 ETH); each response had 6–10 displayed levels on each side. Those L2 snapshots are an integration/audit artifact; the SVI calibration used top-of-book summaries, not depth weighting. Separately sampled actual Kalshi orderbook showed ten YES ask levels reconstructed from NO bids and no displayed opposing bids for NO asks in that particular snapshot. No fills claimed. The carry collector attempted public futures access and logged HTTP 451 rather than fabricating trade marks. Forward-validation objective remains unmet, not a completed performance study.

Run the paper process locally to continue timestamped collection in a permitted environment with publicly accessible data. A longer period covering multiple finalized events is essential; collect high-frequency book states and independently replay adverse executions. User controls poll cadence, risk settings and capital, but execution is always disabled.

## 9. Limitations / next steps

1. Acquire synchronized historic Deribit L2 snapshots and Kalshi L2 updates (potentially paid vendor), including timestamped changes, order sizes, old listings and settlements. Do not substitute reconstructed midpoints. Deribit public historical trades/marks alone are not historical executable order book chains.
2. Build settlement-comparable contract whitelist and explicitly hedge the 30-minute versus 60-second averaging/reference basis. Verify ledger currency, fee, index, threshold and expiry. If exact settlement replication unavailable, use statistical mispricing hypotheses only.
3. For carry, use permitted spot/perp markets, account-specific costs, mark-based margin/liquidation simulation, collateral transfer/interest, actual depth and latency; evaluate excess return vs cash and relevant capital alternatives. No coverage of jurisdiction-specific market availability.
4. Pre-register an entirely new forward evaluation: multiple months, realistic sequential/partial fills, failed hedges, venue outage scenarios, cross-market capacity and tail stress. No live order submission.
5. Increase binary sample to independent dates/assets, evaluate physical calibration and multiple testing, compare to randomized signals, and use time-series blocks accounting for overlapping events. Current nested binary results lack executable history and no longer-run forward data.
6. Implement SSVI or constrained multi-maturity interpolation with calendar/butterfly validation and exact numeraire adjustment if research merits it; existing SVI slices are a bounded diagnostic.
7. Add true multi-leg order-event simulation, transaction-cost calibration, further delayed fills, funding carry capital risk, comprehensive regime/high-low-vol analysis and database retention. This prototype intentionally lacks a production OMS, full historical L2 replay, calibrated real fill probabilities and a formal complete risk model.

## 10. Sources and reproducibility

- Binance archive documentation: https://github.com/binance/binance-public-data — monthly file layout and microsecond spot timestamp transition. Archive source: https://data.binance.vision/data/
- Binance USDS-M futures API: https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/Introduction
- Deribit book summaries: https://docs.deribit.com/api-reference/market-data/public-get_book_summary_by_currency
- Deribit instrument/market-data methods: https://docs.deribit.com/
- Deribit inverse option settlement: https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options
- Deribit delivery settlement: https://support.deribit.com/hc/en-us/articles/29734325712413-Settlement
- Kalshi markets: https://docs.kalshi.com/api-reference/market/get-markets
- Kalshi orderbook representation: https://docs.kalshi.com/api-reference/market/get-market-orderbook
- Kalshi historical candles: https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks
- Kalshi fee schedule: https://kalshi.com/fee-schedule and https://kalshi.com/docs/kalshi-fee-schedule.pdf (July 2026 PDF)
- Kalshi settlement evidence: actual market/series metadata preserved in data/raw and results/live raw JSON.

See README for Windows setup and every command. All historical results, logs, raw archive ZIPs, cleaned inputs, checksums, paper collector records and audit outputs are included. Nine deterministic tests passed; Streamlit AppTest executed without exceptions. Sample exchange orderbook calls were executed. No synthetic series supplied as evidence; small synthetic fixtures only validate software behavior.

**Final disposition:** positive bar-proxy carry premium, no economically compelling excess return at the illustrative hurdle, no demonstrated executable prediction-market opportunity. This is an honest research infrastructure deliverable and a basis for further investigation, not a recommendation or trading system certified for real capital.
