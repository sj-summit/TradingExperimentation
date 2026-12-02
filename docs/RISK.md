# RISK.md

Risk controls, in order of defense:

1. Configuration (`config/risk.yaml`).
2. Hard caps in code (`src/trader/risk/caps.py`).
3. The pre-trade risk gate (`src/trader/risk/gate.py`).
4. Broker-side stops on every position.
5. Automatic circuit breakers.
6. The kill switch.
7. An independent watchdog process.

Every layer must work even if the layers above it fail.

---

## 1. Hard caps (code constants, human-owned)

`src/trader/risk/caps.py` defines ceilings that configuration can never exceed. Config loading **fails fast** when a configured value breaks a cap. Claude Code must ask before editing this file; the `.claude/settings.json` ask rule enforces that.

| Constant | Value | Meaning |
|---|---|---|
| `MAX_RISK_PER_TRADE_PCT` | 2.0 | Configured per-trade risk may not exceed 2% of equity |
| `MAX_DAILY_LOSS_LIMIT_PCT` | 5.0 | Configured daily loss limit may not exceed 5% |
| `MAX_POSITION_PCT` | 100.0 | Notional per position ≤ 100% of equity (no leverage) |
| `MAX_CONCURRENT_POSITIONS` | 3 | |
| `MAX_ENTRIES_PER_DAY` | 6 | |
| `LEVERAGE` | 1.0 | Gross exposure ≤ cash; margin is never used |
| `ALLOW_SHORT` | False | |
| `ALLOW_EXTENDED_HOURS` | False | |
| `ALLOWED_ASSET_CLASSES` | {"us_equity"} | |
| `MIN_PRICE_FLOOR` | 1.00 | Absolute floor (the config default is 5.00) |
| `LIVE_MAX_ACCOUNT_EQUITY` | 2000.00 | Refuse to trade a live account with more equity than this |
| `FLATTEN_LATEST_BEFORE_CLOSE_MIN` | 3 | The flatten time may not be later than close − 3 min |

## 2. Configurable defaults (`config/risk.yaml`)

| Key | Default | Notes |
|---|---|---|
| `max_risk_per_trade_pct` | 1.0 | Of start-of-day equity |
| `daily_loss_limit_pct` | 3.0 | Two uses. Pre-trade headroom (R-015): realized loss + open risk + new risk must fit. Intraday breaker (§5): realized + unrealized loss reaching it → flatten that book and halt it for the day |
| `max_position_pct` | 50.0 | Notional per position, of start-of-day equity |
| `max_concurrent_positions` | 2 | |
| `max_entries_per_day` | 2 | |
| `min_price` | 5.00 | |
| `max_price` | 1000.00 | Affordability is also enforced by `qty ≥ 1` |
| `min_stop_distance` | 0.03 | $ per share |
| `max_stop_distance_pct` | 5.0 | Of price |
| `max_chase_pct` | 0.30 | Over `trigger_price` |
| `entry_timeout_s` | 10 | Cancel an entry still unfilled this long after the broker accepted it (D-053) |
| `unprotected_position_max_s` | 5 | Flatten a position with no active stop leg after this many seconds |
| `partial_fill_cancel_max_s` | 20 | Partly filled shares whose entry's remaining cancel is pending at the broker get up to this long from the first fill; once the cancel lands, the stop gets `unprotected_position_max_s` from then (D-053) |
| `data_stale_halt_s` | 120 | No market data during regular hours → halt new entries |
| `drawdown_breaker_pct` | 10.0 | Peak-to-trough equity per book → halt until a human resumes |
| `consecutive_losing_days_breaker` | 5 | → halt until a human resumes |
| `event_blackout_before_min` / `after_min` | 5 / 10 | Around high-impact events in `config/events.yaml` |
| `llm_failures_degrade_after` | 3 | Failed attempts in a day: each first try or repair that failed, and each refusal that repeats on every call (a dirty sandbox, a missing prompt, a pack over its cap); not one refused for time or the budget, nor one abandoned in a crash (plan decision 4, D-064). Book B: no new entries for the rest of the day |

## 3. Pre-trade risk gate rules

Every `OrderIntent` passes through `RiskGate.check(intent, state)`. The gate returns `approved: bool` and a list of violated rule IDs. Any violation means rejection. The gate never auto-adjusts quantities except where R-009 says so. Every rule needs unit tests for its pass and fail cases.

| ID | Rule |
|---|---|
| R-001 | **Mode.** Paper, or live only with the full live gate satisfied (§7). |
| R-002 | **Long only.** The intent opens a long position (buy). Shorts are rejected. |
| R-003 | **Asset.** `us_equity`, tradable, not OTC. Symbol passes the universe symbol rules. |
| R-004 | **Session.** The current time is inside `[entry_window_start, last_entry]` on a trading day, before `flatten_time`. No extended hours. |
| R-005 | **Book state.** The book is not halted (daily loss, breaker, kill switch, `llm_degraded` for B). |
| R-006 | **Positions.** Open positions + pending entries < `max_concurrent_positions`. |
| R-007 | **Entries.** Today's entries < `max_entries_per_day`. |
| R-008 | **Symbol.** At most one entry per symbol per day per book. |
| R-009 | **Settled cash.** `qty × limit ≤ ledger.available_settled_cash(book)`. If over, reduce qty to fit; reject if that reaches 0. |
| R-010 | **Notional.** `qty × limit ≤ max_position_pct × E × day_size_multiplier`. |
| R-011 | **Risk.** `qty × (limit − stop) ≤ max_risk_per_trade_pct × E × day_size_multiplier`. |
| R-012 | **Stop sanity.** `stop ≤ limit − 0.01`; `limit − stop ≥ min_stop_distance`; `(limit − stop)/limit ≤ max_stop_distance_pct`. |
| R-013 | **Price.** `min_price ≤ limit ≤ max_price`; prices comply with sub-penny rules (2 decimals at or above $1). |
| R-014 | **Quantity.** An integer ≥ 1. No fractional shares: it keeps OTO stop legs simple, and fractional support for advanced orders isn't documented. |
| R-015 | **Daily loss headroom.** `realized_loss_today + open_risk + new_risk ≤ daily_loss_limit_pct × E`. |
| R-016 | **Freshness.** The symbol's latest trade or quote is at most `symbol_quote_max_age_s` (default 15 s) old, and the hub is not stale. Use the stream copy; if it's older, refresh through the REST latest-trade/quote endpoint, because IEX trades can be sparse. |
| R-017 | **Tradability.** The symbol isn't halted (if a status feed is available), and wasn't flagged by a corporate action today. |
| R-018 | **Idempotency.** `client_order_id` is unused, and no open order exists for this signal and book. |
| R-019 | **Account sanity.** Broker equity is within ±20% of ledger equity. In live mode, equity ≤ `LIVE_MAX_ACCOUNT_EQUITY`. |
| R-020 | **No naked positions.** Every existing position has an active stop leg (or our own market sell already on its way out, D-053); otherwise reject new entries and trigger the unprotected-position handler. |
| R-021 | **Event blackout.** Now is outside the blackout window around every `impact: high` event in `events.yaml`. |

## 4. Cash-account ledger (`risk/ledger.py`)

The ledger enforces cash-account behavior, even though Alpaca paper accounts are margin-enabled. The broker can't be relied on to enforce it in paper.

### Rules

- Track `ledger_entries` per book: `deposit`, `buy`, `sell`, `fee`, `adjust`. Each has a `trade_date` and a `settle_date`.
- **Settlement:** equity trades settle **T+1** on trading days (use the trading calendar, which skips weekends and holidays). Deposits are settled immediately in paper.
- **Settled cash at the start of a day** = settled entries up to and including that day.
- **Rule:** the total cost of buys today must not exceed settled cash at the start of the day. Today's sale proceeds don't settle until T+1, so they can't fund another buy today without risking a good-faith violation.
- **Available settled cash** = start-of-day settled cash − cost of today's buys (filled, plus pending entries at their limit).
- **EOD:** reconcile ledger cash with broker cash. A mismatch above $1 is an incident, and the book does not trade next session until it's resolved or acknowledged.
  - Paper and live alike, ledger cash counts the fees the broker charged once they are booked, earlier days' fee estimates until then, and never today's estimates: the broker charges a day's fees after its close (D-055).
  - The difference is stored in `daily_stats.cash_residual`. Above half the tolerance it is a P3 `cash_drift`.

### Example

> Start of day: $1,000 settled.
>
> 1. Buy A for $500, stopped out at $490 (the $490 is unsettled until T+1).
> 2. Buy B for $500. Total buys today: $1,000, which equals the settled cash.
> 3. A third buy is rejected (R-009), even though the broker would show $490 of buying power.

Property tests (`hypothesis`) must show:

- available settled cash never goes negative;
- buys never exceed it.

## 5. Intraday controls and circuit breakers

- **Daily loss limit (per book).** When realized loss + unrealized (mark-to-market) loss reaches the limit:
  - cancel the book's pending entries;
  - flatten the book's positions;
  - halt the book for the day;
  - alert.
- **Drawdown breaker.** When peak-to-trough equity drawdown reaches 10%, halt the book until `trader resume --book X --ack-drawdown`. The engine prints the drawdown details and requires typed confirmation.
- **Consecutive losing days.** After 5 losing days in a row, halt until a human resumes.
- **Data staleness.**
  - No market events for 30 s during regular hours → warning.
  - No events for 120 s → halt new entries. Existing positions stay protected by broker stops.
  - Reconnect, then backfill bars over REST.
- **Unprotected position.** A filled position without an active stop leg (leg rejected, cancelled, or missing):
  1. If the last price is already at or below the planned stop, market-sell immediately. While that sell is on its way out, its shares count as covered.
  2. Otherwise submit a standalone stop at the planned stop price.
     - A partly filled entry must be final first: Alpaca refuses a sell while a buy is open (D-030). So its remainder is cancelled after a 1 s grace, and the cancel is sent again while the order keeps working (D-053).
  3. If the stop isn't accepted within `unprotected_position_max_s`, market-sell.
     - For partly filled shares whose entry's cancel is pending at the broker, the limit is `partial_fill_cancel_max_s` from the first fill. Once that cancel lands, the stop gets `unprotected_position_max_s` from then, never past `partial_fill_cancel_max_s` (D-053).
  4. P1 incident.
- **Reconciliation mismatch.** Positions or orders differ between broker and journal → halt new entries for both books, alert, and write reconciliation details to the incident.
- **Flatten verification.** After `flatten_time`, every book must be flat by close − 2 min:
  - retry `close_position` per symbol;
  - escalate to a P1 alert.
- **Book B LLM degradation.** See STRATEGY.md §5.4. It never affects Book A.

## 6. Kill switch and watchdog

### Kill switch

- **File:** if `runtime/KILL` exists, all books flatten immediately and halt new entries. The engine keeps monitoring until flat, then idles. Removing the file does not resume trading; `trader resume` does.
- **CLI:**
  - `trader halt [--book A|B|all] [--flatten]`
  - `trader flatten --book all` (works without the engine running; talks to the broker directly)
  - `trader resume --book X` (typed confirmation)
- **`halt --flatten` and `flatten` halt each book before any network call,** so a running engine stops entering first. A book whose keys are missing is halted but not flattened, and the other book is still flattened (D-083).

### Watchdog

`trader watchdog` is a separate process. The OS scheduler runs it every minute from 09:25 to 16:05 ET on weekdays. It was every 5 min until the human's decision of 2026-11-23 (D-080): with a 60 s heartbeat limit, that let a dead engine go about 6 min unnoticed and missed the last 2 minutes before the close.

Each run checks its own window: a trading day from the open − 5 min to the close + 5 min, early closes included (D-082). Its rules are below.

- **Heartbeat.** The engine writes `runtime/heartbeat.json` every 10 s, and once as BOOT begins, so a restart mid-session isn't taken for dead while its books start (D-083). A heartbeat that is absent, unreadable or older than 60 s is read again 25 s later before anything is done. If it still isn't fresh:
  - **during regular hours,** with positions or open orders at the broker: flatten those accounts (a `p1_incident` halt) and send a P1 alert (`engine_down_flattened`);
  - **during regular hours, with nothing open:** a P2 alert (`engine_down`), once per episode;
  - **before the open:** a P2 alert;
  - **after the close:** shares without a working GTC stop get one, with a P1 (`watchdog_overnight`).
- **Stop check.** Independently, every open position must be covered (R-020's rule, the engine's own code):
  - by a working sell stop;
  - by a stop leg held behind its buy, once that buy is final;
  - or by a market sell at work. That covers for as long as it works: in regular hours one fills in seconds.

  Shares found bare are read a second time before anything is done (D-083):
  - **in a book the engine runs,** after `partial_fill_cancel_max_s` + 10 s, so the engine can cover them first;
  - **in a book no engine runs today,** after 2 s, since a stop filling between two reads looks like bare shares.

  What needs no second read is done at once, then come the 2 s reads, then the 30 s ones.
  - **The check stands aside** within 40 s of the flatten time, while the engine says it is flattening the book, and under someone's `flattening` marker.
  - **The result:** a P1 (`watchdog_unprotected`) and a flatten. Before the open, GTC stops are placed instead.
- **Late check.** From close − 2 min, any open position: flatten and send a P1 alert (`watchdog_late`). There is no second P1 when the engine's own flatten already raised `not_flat` for that book, at or after its flatten time. An earlier `not_flat` that day doesn't count (D-083).
- **After the close, with the heartbeat fresh:** a book the engine doesn't run gets GTC stops for any shares without one, with a P1 (`watchdog_overnight`). The engine's own books are left to its after-close pass (D-083).
- **KILL file.** With the heartbeat stale, during regular hours and the late check, the watchdog flattens every book with anything open under a `kill_switch` halt, as the engine would have. That is a P2 (`watchdog_kill_file`), not a P1: a person asked for it. Its sells carry the `kill_switch` purpose. Before the open and after the close, the file changes nothing the watchdog does: a market sell can't fill then, and the usual GTC stops still go on.
- **Alerts.**
  - **A flatten's alert** is journaled once per halt: the same halt never alerts twice, and a new incident after a `trader resume` alerts again (D-083).
  - **The others** are journaled once per episode (the stale heartbeat's last `ts`), or once per book per day.
  - **A P2 `engine_down`** is dropped when another alert already spoke for that episode. It names any book whose account couldn't be read.
  - The watchdog pushes alerts itself only while the heartbeat is stale, so its pump never races a live engine's.
  - A broker it can't read is a P2 (`watchdog_blind`) once a day.
- **The engine watches the watchdog back** (D-083). Once the schedule runs a watchdog, a watchdog that hasn't run for 10 min between open + 10 min and the close is a P2 (`watchdog_silent`), once per silence.
- **Known limitations** (D-082, D-083):
  - **A halt set by another process doesn't stop an entry already on its way.** It doesn't set the engine's `_closing`, so an entry whose submit lands after the watchdog's cancel pass can rest. R-020 then protects it, and the late check flattens it.
  - **Two flatteners on one book at once** (say, the watchdog and a person's `trader flatten`). The first to finish clears the `flattening` marker, and the other renews it on its next pass. A running engine may place a stop in that gap, and the flatten's next pass cancels it.
  - **Shorting.** A sell racing another for the same shares could only open a short where the account may short.
    - Alpaca allows shorting only from $2,000 of equity. Its docs don't say whether that holds on paper.
    - Doctor warns when an account's `shorting_enabled` is true.
    - Alpaca's `no_shorting` account configuration makes an account long-only.

## 7. Live-mode gate (Phase 7, human only)

The engine refuses live trading unless **all** of these hold:

1. `mode: live` in `config/settings.yaml`.
2. Environment variable `TRADER_LIVE_CONFIRM=I-ACCEPT-REAL-MONEY-RISK`.
3. `config/LIVE_APPROVED` exists, created by the human (Claude Code is denied edit access). It contains:
   - an approval date;
   - the approved Book policy (A or B);
   - the SHA-256 of `config/risk.yaml` and of `src/trader/risk/caps.py` at approval.
   The engine verifies both hashes at boot.
4. The live account is a separate Alpaca account, and its equity is ≤ `LIVE_MAX_ACCOUNT_EQUITY`.
5. `live.size_multiplier` ≤ 0.5 for the first 10 live sessions (enforced by session counter).

### Live kill criteria (human pre-commitment)

Stop live trading and return to paper if either happens:

- live drawdown reaches 20% ($200 on $1,000);
- a P1 incident has its root cause in code.

## 8. LLM-specific risks

| Risk | Mitigation |
|---|---|
| Prompt injection via news, filings, or web pages | Text is passed as labeled untrusted data. The system prompt forbids following embedded instructions. Output is schema-constrained. Claude has no tools by default. Its output can only veto or reduce. Suspicious strings ("ignore previous instructions", etc.) flag the item (`llm/sanitize.py`, D-062). A candidate's items are also checked joined, so a phrase split across two headlines is flagged too (D-063). Code then puts `suspicious_content` in that candidate's risk flags after validation, so an injection can't suppress it. |
| Hallucinated symbols or facts | Verdicts for symbols outside the candidate list are dropped. Reasons are journaled for audit. The post-close review scores process quality. |
| Schema drift or invalid JSON | `--json-schema` plus pydantic validation. One repair retry, then the role's fallback (STRATEGY.md §5.4). |
| Overfitting "lessons" | Statistical promotion gate (STRATEGY.md §6.3). Lessons are soft guidance only and can't touch rules or limits. |
| Silent model changes | Log the model alias and any resolved model ID per call. A prompt or model change means a new epoch: boot fingerprints the LLM setup and raises a P3 `llm_fingerprint_changed` when it changes (D-065). |
| Subscription limits or outage | Book B degrades to `llm_unavailable` skips. Book A is unaffected. Calls are capped at `llm.max_calls_per_day`. |
| Silent API billing | The LLM subprocess env passes only an allowlist, so no `ANTHROPIC_*` or `CLAUDE_*` variable from the shell reaches a call; `ANTHROPIC_API_KEY` is set from `.env` only when `llm.provider: anthropic_api`. `--setting-sources user` keeps a project's settings (their `env` block, `apiKeyHelper`) out. `doctor` asserts `claude auth status` reports `authMethod: oauth_token` (`api_key` for that provider) (D-064). |

## 9. Operational risks

- **Credentials.**
  - `.env` only; the paper keys and the Claude token are separate secrets.
  - The `claude setup-token` token lasts about one year. `doctor` warns from 30 days before the one-year expiry, computed from `CLAUDE_TOKEN_CREATED=YYYY-MM-DD` in `.env`.
- **Clock.** At boot, system time must be within 2 s of Alpaca's clock; otherwise P2 incident and refuse to arm signals. The skew is read again every hour (D-055): past 2 s that is a P2 alert, once per episode, and arms or disarms nothing.
- **Calendar.** Holidays and early closes come from the Alpaca calendar (cached). DST is handled by `zoneinfo`. Test the March/November transition days and the day after Thanksgiving.
- **Machine.** It must not sleep from 08:15 to 16:45 ET on weekdays.
  - `run-day` keeps the PC awake for its whole run, with `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`; the display may still sleep (D-081).
  - Before 08:25 the PC may be asleep, by its idle timer or because someone chose Sleep. So run-day's task starts at 08:25 and, while the day hasn't started, again every 10 minutes through 09:15. Each start can wake the PC (D-092).
  - A start right at a wake waits about 3 minutes at most for the network. A start Task Scheduler catches up on a weekend or before 07:30 stands down (D-093).
  - `doctor`'s `machine.sleep` reads the active power scheme's AC standby timeout, wake timers and unattended sleep timeout (how long a PC a timer woke stays up).
    - **It passes** when wake timers are on and a timer-woken PC stays up at least 15 minutes, past run-day's next start.
    - **It warns otherwise,** even for a PC that never sleeps by itself, and when a setting can't be read (D-092).
- **Disk** (D-084). Under 2 GiB free, `doctor` warns, and a paper run-day raises a P2 `disk_low` before the engine starts, once a day: a full disk stops the journal, the recordings and the backup. After each finished paper day, retention deletes logs, and simulated and replayed days, older than `retention_days`, and recordings and LLM artifacts only once they are that old *and* from before the current epoch. What won't go is a P3 `retention_failed`.
- **Backups** (D-084). After DONE the engine takes a checked, self-contained copy of the journal and keeps `db_backups_keep` of them. With `storage.backup_copy_dir` set, a local folder off this disk (OneDrive, USB) gets a copy too. A failed backup or copy is a P2 `backup_failed`, which run-day pushes before it exits; the earlier backups stay.
- **Outages.** If Alpaca, the network, or Anthropic is down:
  - the engine retries idempotent reads only;
  - order submission is never blindly retried; query by `client_order_id` first;
  - broker-side stops protect open positions.

## 10. Terms and compliance (do not violate)

- **Fidelity:** its Terms of Use prohibit third-party automated access tools for trading. Never automate it (DECISIONS.md D-001).
- **Anthropic:** use the subscription only through Anthropic's own `claude` CLI, for this personal project. Never script claude.ai, and never pass the OAuth token to other tools (D-002). Re-check the policy status in D-002 each quarter.
- **Alpaca:** use the official API and SDK; respect rate limits.
- **SEC EDGAR:** send a declared User-Agent (name + email, set by the human) and stay well under 10 requests/second (default 5).
- **Personal, non-commercial use only.** Nothing here is investment advice.

## 11. Incident severities

| Severity | Examples | Response |
|---|---|---|
| P1 | Unprotected position; not flat by close − 2 min; reconciliation mismatch with positions; daily loss limit breached beyond the configured value; the watchdog's flattens (`engine_down_flattened`, `watchdog_unprotected`, `watchdog_late`, `watchdog_overnight`) | Immediate push alert; auto-flatten the affected book; halt until the human acknowledges |
| P2 | Engine heartbeat stale with no positions (`engine_down`); the KILL file acted on by the watchdog (`watchdog_kill_file`); a broker the watchdog can't read (`watchdog_blind`); a scheduled job that failed (`scheduled_job_failed`, D-080); a silent watchdog (`watchdog_silent`, D-083); data stale > 120 s; LLM degraded (`llm_degraded`: Book B halted until the next open); clock skew; an LLM call refused for a cause a human must fix (`llm_refused`: a dirty sandbox, a missing prompt, a pack over its cap); a Book B job that failed in the engine (`llm_job_failed`); Book B off because the CLI or its credential is missing (`llm_unavailable`); a book kept off today whose account holds positions or open orders that nothing watches (`idle_book_not_flat`); a backup that failed, or wasn't copied to `storage.backup_copy_dir` (`backup_failed`, D-084); under 2 GiB free when run-day starts (`disk_low`, D-084) | Push alert; halt new entries as the rule requires (the hourly clock reading only alerts) |
| P3 | A single LLM failure (`llm_call_failed`, one per failed attempt; `llm_call_refused` for a call refused for time or the day's cap); no brief today (`brief_missed`); a failed pre-market scan (`premarket_scan_failed`) or news feed (`news_unavailable`); scan slow; a minor data gap; fees not readable; a cash residual over half the tolerance; a changed LLM setup (`llm_fingerprint_changed`); a `claude` CLI newer than the last one tested (`llm_cli_untested`); EDGAR unusable for the day, so every pack's filings are unknown (`edgar_unavailable`); something retention couldn't delete (`retention_failed`, D-084: raised after the day's report, so the weekly report shows it) | Log; show in the daily report |
