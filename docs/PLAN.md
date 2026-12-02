# PLAN.md — build plan for Claude Code

**How to use this file (Claude Code):**

- Work top to bottom. Start each phase in plan mode and present your file-level plan.
- Do tasks in order unless a task says it can run in parallel.
- After each task, tick its box, update the status block, and run `uv run pytest && uv run ruff check .`.
- At a **🛑 HUMAN GATE**, stop and ask the human; do not continue past it on your own.
- If reality contradicts a spec (an API behaves differently, a number doesn't work), stop, propose a fix, and record the outcome in `docs/DECISIONS.md`.

```
STATUS
current_phase: 6 in progress (plan docs/PHASE6_PLAN.md, approved 2026-11-23); 🛑 G6b passed 2026-11-27 (D-087); P6.5 done 2026-12-01 (D-092, D-093), and the human reinstalled the schedule at 19:43 that evening (run-day's six starts dated 2026-12-02); next: Phase 6's Done when, 5 consecutive unattended A+B sessions from Wednesday 2026-12-02 (2026-12-01 had no run, which broke the count begun 2026-11-30; the weekly report's Operations table and `trader schedule show` list them) and the human reading docs/RUNBOOK.md
last_completed_task: P6.5 (D-092, D-093). D-093: an audit of everything that could stop the 5 sessions (six areas, each finding put to skeptics). Two wrapper changes: a run-day start on a weekend or before 07:30 ET is Task Scheduler catching up a missed one, and stands down quietly (a catch-up after midnight would have booted the session hours early, into the task's 10-hour limit; a failed weekend one counted against Monday); and before each run-day start the wrapper waits about 3 min at most for Alpaca's host to accept a connection, so a start at a timer wake doesn't race the network back (a failure before BOOT is retried, but the session stops counting). install's first starts are the next day's, so the human installs before midnight and never on a session day; the RUNBOOK gains the rules for the sessions (no stepping in, evenings and weekends included; hiding Sleep; heavy Claude use after 16:30). Left alone for the window, each unlikely: post-BOOT broker failures at boot, EOD's 6.5-min retry, a false not_flat after a 16:00 outage, the universe build's retry, a late catch-up counting. D-092: 2026-12-01 had no run. The Start menu put the PC to sleep at 01:02; a wake timer woke it at 08:28, after the 08:25 start had passed; and Task Scheduler never started run-day, though the PC stayed up. The watchdog's 09:25 run pushed the P2 engine_down. The fix: run-day's task also starts at 08:35, 08:45, 08:55, 09:05 and 09:15 (each start can wake the PC, and Task Scheduler ignores them while run-day runs). The wrapper reads today's state before starting: DONE or running, it stands down; booted with no engine running, a P2 and no restart; unreadable, it starts. doctor's machine.sleep reads the unattended sleep timeout (warning under 15 min), and warns when wake timers are off even on a PC that never sleeps by itself. schedule show lists the starts and compares every trigger. Built in a git worktree during the session and brought in after 16:05. Before it, G6b (D-087): the fire drill on 2026-11-27, a 13:00 early close. `smoke paper --marketable --hold` bought 1 F under its stop leg at 10:00, and the human killed the engine at about 10:01:35. The watchdog's 10:03 run found the heartbeat stale, read it again 25 s later, halted Book A p1_incident, cancelled the stop leg, sold F at market and pushed the P1 engine_down_flattened through Discord at 10:03:30, about 2 minutes after the kill. run-day, restarted by hand at 10:52, re-armed the scan's signals (D-043) and reached DONE at 13:30 with both books' cash matching the broker's; resume lifted Book A's halt. The first attempt (2026-11-25 at 15:18) was refused by R-007, so RUNBOOK §10 now runs the drill early in the session. Found: the PC had been put to sleep at 02:56 and its wake timer woke it at 08:27, so run-day started then; RUNBOOK §8 now says never to sleep it during a session, and §6.6 that a restart keeps trading. Before it, G6a (D-086): the schedule installed 2026-11-24 09:50 ET under S4U as MSI2023\Admin (run-day Mon-Fri 08:25, the watchdog every minute 09:25-16:05, weekly-job Sat 10:00; first runs 2026-11-25); `schedule check`'s probe, run as the task, passed doctor with 0 FAIL and 0 WARN and pushed through Discord, so S4U reaches Alpaca, Discord and Claude's auth over HTTPS (D-080's question). Before it, P6.4 (D-085): docs/RUNBOOK.md for whoever operates the bot: the emergency stop, what runs when, the daily 2-minute check, reading the reports and heartbeat.json/watchdog.json/the logs, halt/resume/flatten and what lifts each halt, every P1 and P2 code with what to do, after a P1 (wait for the watchdog's alert before restarting run-day), the common failures, restoring the journal, renewals and key rotation, the operating rules, the schedule, the fire drill, backups and retention; tests/unit/test_runbook.py walks the CLI's command tree for every trader command and option the runbook quotes; Windows commands checked against Microsoft's docs; HANDOFF updated. Before it, P6.3 (D-084): Journal.backup writes a .partial, leaves WAL mode, must read journal_mode delete and pass quick_check, then replaces the old copy once the files beside it are gone (an experiment showed SQLite applies a stray -wal to a new file of the same name); pruning keeps 30 by date and removes side files and partials; the optional storage.backup_copy_dir (local only, never made; doctor's backup.copy line) gets a read-back copy, from live paper days only; a failed backup or copy is a P2 backup_failed, and run-day pumps alerts once more after the day; trader backup [--to DIR]; ops/retention.py and trader retention [--apply]: logs and simulated or replayed days kept 60 days (replays also by their last change), recordings and LLM artifacts also through the current epoch (epoch 0 keeps them all), links never followed; run-day applies it after DONE (P3 retention_failed); disk_low, a P2 under 2 GiB free before the engine starts. Before it, P6.2b (D-083): the heartbeat's pid and each book's flattening flag, and one beat as BOOT begins so a restart isn't taken for dead; watchdog_silent (a P2 when the installed watchdog has been silent 10 min; live paper only); claude children in a kill-on-close job object; smoke paper refuses beside a running engine, except --marketable --hold (the fire drill), which needs an engine running Book A. An adversarial review's 3 majors and 10 minors are fixed: trader flatten and halt --flatten halt before any network call; reconcile's in-flight symbols are today's submitting or uncertain orders only; a flatten's alert is keyed by its halt; a book no engine runs is read twice, 2 s apart; the KILL file's sells carry kill_switch; doctor warns when an account may short. 59 mutants of the rules and fixes are all caught. Before it, P6.2a (D-082): orchestrator/watchdog.py and trader watchdog: one run a minute in a trading day's window (open - 5 to close + 5), a stale heartbeat read again after 25 s, coverage by the engine's own R-020 rule; stale: open books flattened (P1) or a P2; fresh: bare shares get 30 s then a flatten, a book no engine runs at once; the late check from close - 2; GTC stops after the close; the KILL file; one alert per episode, pumped only while the engine is down; runtime/watchdog.json; execution/flatten.py (halt, marker, concurrent books, stuck sells settled) shared with trader flatten. Before it, P6.1b (D-081): memory/unattended.py: a session is unattended when the scheduler started it, it ran to DONE with one BOOT, and no human command, KILL file, run-day failure or Book B absence touched it; S§8 criterion 4 passes on 20 consecutive unattended P1-free calendar sessions (insufficient data under 60 sessions, then fail), and the outcome needs criteria 1-4; the weekly report's Operations table; schedule show's last five sessions; run-day holds SetThreadExecutionState while it runs; doctor's machine.sleep (powrprof) and notify checks. Before it, P6.1a (D-080): src/trader/ops/: Windows Task Scheduler tasks under S4U (run-day 08:25, the watchdog every minute 09:25-16:05, weekly-job Sat 10:00, universe 20:00 opt-in), their XML checked by Task Scheduler's validate-only call; the wrapper `python -m trader.ops.scheduled` (output to runtime/logs/scheduled, a failed job journaled and pushed once a day, run-day retried before BOOT until 09:20); trader schedule show|install|uninstall|check|probe (install refuses without notifications or outside an ET-DST zone); trader weekly-job; orchestrator/heartbeat.py. Before it, P5.5 (D-079): reports/evaluation.py and trader report evaluation [--epoch] [--through] (offline): the minimum data, H1-H4 and criteria 1-5 each pass, fail or insufficient data, then S§8's outcome with the pre-registered inconclusive row. Phase 5's "Done when" holds: the weekly report and the memo render from a multi-day fixture journal and from G4b's replayed one; the DSL and promotion are tested (37 tests, 12 mutants, D-076); a full playbook fits the packs' size caps (D-077). Before it, P5.4 (D-078): reports/weekly.py: an ISO week beside the epoch to date (equity curves A/B/SPY as inline SVG, each book's metrics, V and the vetoed side's own mean, B - A, live - shadow R, lessons, the factor tally, bad_process reviews, open follow-ups, incidents, epochs); trader report weekly [--week] [--offline] fills SPY's missing closes first. Before it, P5.3 (D-077): memory/playbook.py: the promoted lessons ranked by n x |effect| (at most 15) in every pack, with their validated conditions; matching_lessons on the vet's candidates only (the brief's pre-market gap isn't the lessons' opening gap); runtime/playbook.md from lessons evaluate --promote; reports/render.py shared. Before it, P5.2 (D-076): memory/lessons.py: the DSL's typed whitelist (applied in Python, never SQL), feature rows from what the engine knew before the outcome, promotion tested once on signals after the proposal's day, demotion on the month's first run; trader lessons evaluate [--promote] | list. Before it, P5.1 (D-075): memory/stats.py (each book's metrics; V over the triggered longs with a standing verdict, the vetoed side's own mean; live R - shadow R; B - A; SPY held) with intervals that resample whole days; the review's stats gain V; the epoch record (migration 0010; trader epoch show|start, the human's). Before it, P5.0b (D-074): a stop leg on the symbol of an entry still waiting for its answer is logged "stop leg ahead of its entry's answer", not "foreign order"; the resync runs either way (the plan's wait-and-look-again deadlocked the SimClock drivers, so it was dropped). Before it, P5.0a (D-073): from the open, the packs' market gives each index its opening gap ({sym}_gap_pct) and its change since the previous close ({sym}_change_pct, to the last regular-hours print, else the daily bar's close); the review's trades gross_pnl_usd and fees_est_usd, its books net_pnl_usd; its stats b_vetoed_triggers and b_veto_verdicts; one standing-verdict rule (memory/verdict_view.py) for the review and the daily report; pack version 3; max_turns 4 (the next live boot logs the expected P3 llm_fingerprint_changed). The A+B golden's three pack_ids changed, nothing else. Before it: G4b (D-072), the day a golden replay; Phase 4 (D-055 to D-071). Commits: the human's 0997717 ("P5.5 Done") holds Phase 5, 9993a01 ("P6.2 Done") P6.1a-P6.2b, and 29158c7 ("P6.3 Done") P6.3; P6.4 is uncommitted; 1920 tests (1 skipped: symlinks)
open_questions: read docs/HANDOFF.md first. The schedule was reinstalled 2026-12-01 at 19:43, and its start dates checked (D-093). Next: Phase 6's Done when: 5 consecutive unattended A+B sessions from Wednesday 2026-12-02, and the human reading the RUNBOOK. Windows Update's active hours were set to 08:00-17:00 on 2026-11-27 (read back as 8 and 17; RUNBOOK §8), and the PC is never put to sleep during a session. Book A's losing streak is 0 since 2026-11-30, a session without trades (D-048, D-091); RISK §5's breaker is 5. Phase 7 starts only after the 5 sessions and the RUNBOOK reading (the human, 2026-11-28), and no code changes while the sessions run. max_turns is back at 4 for all three roles (D-089, 2026-11-28). For the human: optional (D-084): storage.backup_copy_dir. Also for the human: D-079's reading of S§8, that before 90 days a V interval spanning 0 by more than 0.5 R keeps the epoch running instead of failing H1. The human's Phase 5 decisions (2026-11-21): lessons count only later signals; the bootstrap resamples whole trading days; S§8 gains an "inconclusive" row; max_turns rises to 4. To settle before P7.1's freeze (D-072 and the held items): leveraged and inverse ETFs in the universe; re-vetting a premarket verdict when the open's gap is much larger; the stop's width and a take-profit; the payoff asymmetry in the veto prompts; exclude_corporate_action_days; pinning model ids; recording retention. The human answers or closes the review's follow-ups (trader followups list). Q2 partly answered (D-072): two market-data sockets are allowed; still open: whether channels count toward the 30 (15 symbols x trades+quotes = 30 drew no 405) and whether IEX sends statuses. Q6 partly answered
eval_epoch: 0
```

Specs referenced: ARCHITECTURE.md (A§), STRATEGY.md (S§), RISK.md (R§).

---

## Phase 0 — Scaffold, configuration, health checks

### Human prerequisites (the human does these; Claude Code verifies them in 0.4)

- [x] **H0.1** Create an Alpaca account. In the dashboard, create **two paper accounts with a $1,000 starting balance each**: click the paper account number → "Open New Paper Account". Generate API keys for each.
  - **Data note:** Alpaca says *paper-only* accounts are entitled to IEX data only. The plan uses free 15-minute-delayed SIP *history* (ADV/ATR filters, shadow outcomes), which the free plan gives regular accounts. So prefer a regular brokerage account (identity check; no deposit needed to start) and create the paper accounts under it. P1.2 verifies access (DECISIONS Q7).
- [x] **H0.2** Install Claude Code ≥ 2.1.268. Run `claude setup-token`, then copy the printed token into `.env` as `CLAUDE_CODE_OAUTH_TOKEN`, with `CLAUDE_TOKEN_CREATED=<today>`.
- [x] **H0.3** Copy `config/env.example` → `.env`, `config/settings.example.yaml` → `config/settings.yaml`, and `config/risk.example.yaml` → `config/risk.yaml`. Fill in `.env`, including `SEC_EDGAR_USER_AGENT` with your name and email.
- [x] **H0.4** (done: this PC, MSI2023; doctor's `machine.sleep` passes, D-086) Pick the machine that will run the bot: always on, awake 08:15–16:45 ET on weekdays, with a stable network. A desktop, mini PC, or small VPS all work.
- [x] **H0.5** (done 2026-11-24: Discord, D-086) (Optional) Pick a notification channel (ntfy topic or Discord webhook).

### Tasks

- [x] **P0.1** Create `pyproject.toml` (uv, Python 3.12) with the A§13 deps, the src layout from A§2, ruff, mypy, and pytest config (markers `paper`, `llm`, `network`, excluded by default; sockets disabled in tests). Add a `trader` CLI entry point with `--help`.
- [x] **P0.2** Write `config.py`, which loads `settings.yaml`, `risk.yaml`, and `.env` into pydantic models.
  - Reject unknown keys.
  - Enforce `risk/caps.py` and fail fast on any violation (R§1).
  - Add a secret-redaction helper; secrets never appear in `repr` or logs.
- [x] **P0.3** Write the core modules:
  - `core/clock.py` (`RealClock`, `SimClock`, ET helpers; ban naive datetimes with a lint rule or test);
  - `core/logging.py` (structlog JSON + console);
  - `core/ids.py`.
- [x] **P0.4** Write `trader doctor`, which reports:
  - Python and uv versions; config validity;
  - required `.env` keys present (names only);
  - Alpaca A and B: authenticated, `is_paper`, equity ≈ $1,000, no positions;
  - Alpaca clock and skew under 2 s;
  - the `claude` binary is present and its version ≥ min;
  - `claude auth status` → `authMethod == oauth_token`, run under the isolated env (A§7.1);
  - runtime dirs writable; free disk space;
  - token age; `events.yaml` coverage.
- [x] **P0.5** Write the SQLite journal: migrations runner + `0001_init.sql` (A§6) + repository skeleton with a single-writer queue (WAL).
- [x] **P0.6** Create `.gitignore` coverage for `runtime/` and `.env`, plus a test asserting no secret values reach the logs.

**Done when:**

- `uv run pytest` is green;
- `uv run ruff check .` and `uv run mypy src` are clean;
- `uv run trader doctor` is all green against both paper accounts.

---

## Phase 1 — Market data, calendar, universe, news

- [x] **P1.1** Write `core/calendar.py`: Alpaca calendar → `trading_days` cache, sessions, early closes, `add_trading_days`. Use fixture tests: DST weeks (March and November), the day after Thanksgiving, Christmas Eve, and July 3.
- [x] **P1.2** Write `data/ratelimit.py` and `data/alpaca_rest.py`: bars (multi-symbol, batching, pagination, feed param), snapshots, assets, corporate actions, and `movers` (return `None` if the plan lacks it). Write respx-mocked tests.
- [x] **P1.3** Write `data/indicators.py`: Wilder ATR14, ADV14, OR features (`or_range_atr`, `or_return_pct`), `rel_vol`. Check against hand-computed fixtures.
- [x] **P1.4** Write `data/universe.py` (S§3.1): `trader universe build` and `trader universe or-baseline`.
  - Daily features come from SIP daily bars.
  - OR baselines come from the live feed.
  - Log counts: total assets, eligible, excluded by reason.
- [x] **P1.5** Write `data/stream.py` (`MarketDataHub`): one WebSocket; subscription limit enforced; consumer fan-out; reconnect, resubscribe and backfill; staleness metrics. Add the dev command `trader stream`. Write fake-WS tests.
- [x] **P1.6** Write `data/news.py` (`NewsHub`: stream + REST backfill) and `data/edgar.py` (user agent, rate limit, ticker→CIK cache, recent-filing flags). Write mocked tests.
- [x] **P1.7** Write `data/recorder.py`: daily recordings per A§4.2.
- [x] **P1.8** Fill `config/events.yaml` for the next 3 months. Claude Code drafts it from the official Federal Reserve FOMC calendar and the BLS release schedule (CPI, Employment Situation), with source URLs. **The human verifies the dates.** (Verified 2026-10-12; covers to 2027-01-08.)

**Done when:**

- unit and component tests are green;
- `trader universe build` produces plausible counts. Expect roughly 800–2,000 eligible symbols; investigate if far outside that range;
- the OR baseline exists for at least 14 sessions;
- during market hours, `trader stream --symbols SPY,QQQ --minutes 2` prints minute bars (a manual check by the human is fine);
- news and EDGAR lookups work for a known ticker.

---

## Phase 2 — Broker, ledger, risk gate, execution (no strategy yet)

- [x] **P2.1** Write `execution/broker.py` (protocol), `execution/orders.py`, and `execution/alpaca_broker.py`.
  - `orders.py` covers OTO construction (limit entry plus a `stop_loss` leg), sub-penny rounding, and `client_order_id`.
  - Verify the request classes against Alpaca docs (`/us/docs/orders-at-alpaca.md`). Whole shares only.
- [x] **P2.2** Write `execution/sim_broker.py`: deterministic fills (A§4.6), partial-fill option, rejections, and a trade-updates stream.
- [x] **P2.3** Write `risk/caps.py` (🛑 the human approves the file contents; the `.claude/settings.json` ask rule will prompt) and `risk/ledger.py` (R§4), with unit tests and hypothesis tests. (`caps.py` was created and approved in P0.2 and is unchanged, D-014.)
- [x] **P2.4** Write `risk/gate.py` implementing R-001…R-021, with pass and fail tests for every rule. Target 100% branch coverage of `gate.py`.
- [x] **P2.5** Write `risk/breakers.py` and `risk/killswitch.py`, plus the `halt`, `resume` (typed confirmation), and `flatten` CLI commands. `flatten` must work without the engine running.
- [x] **P2.6** Write `execution/service.py` and `execution/reconcile.py`:
  - submit, track, entry timeout;
  - the R-020 unprotected-position loop;
  - flatten with verification;
  - a reconciliation diff.
  Run SimBroker scenario tests for: a happy path; a stop-out; an entry that never fills; a partial fill; a rejected stop leg (it must protect or flatten within 5 s); a submit timeout (it must look up by `client_order_id` and never double-submit).
- [x] **P2.7** Write `trader smoke paper`.
  - Place one **non-marketable** 1-share OTO buy (limit far below market) in paper account A, confirm it was accepted with the stop leg attached, cancel it, and confirm it's cancelled.
  - With `--marketable`, buy 1 share of a liquid sub-$50 stock, confirm the stop leg is live, then `flatten` it.
  - Print the journal rows.
- [x] 🛑 **HUMAN GATE G2:** The human runs `uv run trader smoke paper` (then `--marketable`) during market hours and confirms the results. Do not run it yourself.

**Done when:**

- all tests are green, and the gate is 100% branch-covered;
- the human has run the smoke tests successfully;
- the kill switch flattens SimBroker positions within 10 s in tests.

---

## Phase 3 — Strategy engine, Book A, orchestrator, shadow outcomes, replay, backtest

- [x] **P3.1** Write `strategy/orb_sip.py` (S§3.2): parallel batched OR scan, filters, top-20, direction, persistence of all top-20 rows. Test the scan with fixture bars: ties, missing bars, doji, liquidity guards.
- [x] **P3.2** Write `strategy/triggers.py` (S§3.3): one-shot triggers; entry window; chase guard; `missed_at_arm` handling.
- [x] **P3.3** Write `strategy/sizing.py` (S§3.5) as a pure function, with property tests: never over the settled cash, risk cap, or notional cap.
- [x] **P3.4** Write `books/base.py` and `books/baseline.py` (Book A), journaling decisions with the reason-code enum (A§4.4).
  - Also, moved here from Phase 2 (D-037): add a `broker_rejected` reason code, for an entry the broker refused after the gate approved it; and write the `trades` rows (P&L, R, estimated fees, exit reason) from the journaled fills.
- [x] **P3.5** Write `orchestrator/day.py`: the state machine and timeline (A§3), early-close handling, late start, crash-restart recovery, and heartbeat. Add `trader run-day --books A [--sim]`. (D-048: also `--dry-run`, the run lock, boot reconciliation, and 17 whole-day scenario tests.)
  - Also, from Phase 2 (D-036, D-037):
    - seed each book's ledger from a flat account at the first boot;
    - wire the EOD drawdown and losing-streak breakers, and the EOD cash check (`ledger.eod_check`, then an incident and a halt);
    - run the kill switch's watch loop;
    - call `ExecutionService.flatten` at the flatten time, and keep calling it until the book is flat or the close.
- [x] **P3.6** Write `memory/shadow.py` (S§7.2, including the `mfe_r`, `mae_r`, and `minutes_held` path stats) and `memory/regime.py`. Run them at 16:12.
- [x] **P3.7** Write `reports/daily.py` (MD and HTML) and `notify.py` (providers: none, ntfy, discord).
- [x] **P3.8** Write `trader replay --date`: recorded day → `ReplayMarketData` + `SimClock` + `SimBroker`. Add a golden test on a synthetic fixture day.
  - [x] P3.8a: recording and replay market data, `RecordingBroker`, `ReplayHub`, hub taps, the inline journal, `simdrive`, the synthetic-day builder (D-047).
  - [x] P3.8b: `ReplayBroker`, `trader replay --date` seeded from `boot.json`, the golden synthetic-day test, two replays in separate processes that match, a record-then-replay round trip (D-049).
- [x] **P3.9** Write `trader backtest`: the rules-only ORB on historical SIP data over a configurable range. Report:
  - long-only leg stats and long+short shadow stats;
  - mean R by rel_vol bucket (H4 sanity).
  Run it on at least 6 months of history. **Never include the LLM in a backtest.**
- [x] 🛑 **HUMAN GATE G3:** The human approves running Book A in paper for one supervised session: `uv run trader run-day --books A`. Afterwards, Claude Code reviews the journal and report with the human, and adds a golden replay test from that recorded day. **Passed 2026-10-14 on run 2.** Run 1 had a P1 (D-052, D-053); the verdict, D-053 at the open and the golden replay are in D-054.

**Done when:**

- one supervised paper session for Book A completed: correct journal, flat by close − 2 min, report generated;
- the replay of that day reproduces the same signals and decisions;
- the backtest report exists, and H4's direction is checked and noted in DECISIONS.md.

---

## Phase 4 — LLM layer and Book B

The plan approved on 2026-10-14 adds three tasks first, all due before G4b: D-054's fixes and the shadow rule the human chose. The plan is `docs/PHASE4_PLAN.md` (restored there on 2026-11-18, unchanged, after its original file outside the repository was cleaned up; D-068).

- [x] **P4.0a** D-054's fixes, part 1:
  - the stuck-exit cap times from our own send;
  - a stale symbol is marked at the broker's price;
  - `entry_delay_ms` is measured on one clock, and the clock skew is read hourly;
  - `boot.json` carries a source hash and capabilities;
  - migration 0005 adds `daily_stats.cash_residual`; each later Phase 4 part brings its own migration (D-055).

  Fees come from Alpaca's FEE activities; the human's read-only `trader fees` probe showed paper lists them (D-058). The EOD cash check counts them once booked, and never today's estimates: a day's charges post that evening, after EOD.
- [x] **P4.0b** D-054's fixes, part 2:
  - a skip names R-006 or R-007 when it also binds (labels only);
  - the order-API limiter keeps capacity in reserve for submits, cancels and sells;
  - busy polling is trimmed.
- [x] **P4.0c** Shadow outcomes (D-057; restated in D-059):
  - entry at max(trigger, the trigger minute's open), plus slippage;
  - the ambiguous trigger minutes resolved from the SIP trade tape;
  - the backtest re-run from its cache, with D-042's numbers and H4 restated.
- [x] **P4.1** Write `llm/schemas.py` (A§5), the schema generator to `schemas/*.json` (refs inlined, each file under 8 KB), and tests that the generated schemas validate the fixtures.
- [x] **P4.2** Write `llm/sanitize.py`: HTML strip, truncation, injection heuristics → `suspicious`, optional entity anonymization. Write tests with adversarial headlines.
- [x] **P4.3** Write `llm/context.py`: the premarket, vet, and review packs (A§8), plus size-cap tests.
- [x] **P4.4** Write `llm/claude_cli.py` per A§7: isolated env and cwd, exact flags, timeout handling, envelope parsing, one repair retry, artifact persistence, and `llm_calls` rows. Add `llm/budget.py`. Test everything with `scripts/fake_claude.py` scenarios.
- [x] **P4.5** Turn the `prompts/` drafts into v1. Prompts stay **static**: all dynamic data, including date and playbook, goes in the context pack. Log each prompt's SHA-256 per call; a prompt change starts a new epoch.
- [x] **P4.6** Write `trader smoke llm`: one real call per role with fixture context packs (no market impact), printing validated outputs, durations, and envelope fields.
- [x] 🛑 **HUMAN GATE G4a:** The human runs `uv run trader smoke llm --canary-control --kill-test` (it uses the Claude subscription; HANDOFF has the runbook). Then Claude Code records in DECISIONS.md the observed CLI behavior: does `--tools ""` work with `--json-schema`, what the envelope fields are, and the exit codes. If structured output fails, apply the A§7.2 fallback. **Passed 2026-11-17 on Claude Code 2.1.296, with no fallback needed (D-067).**
- [x] **P4.7** Write `books/llm_filtered.py` (Book B): the VerdictStore (pre-market + vet), day-mode multiplier, the pending policy (wait up to 60 s, re-check the chase guard), and the failure and degradation rules (S§5.4).
- [x] **P4.8** Integrate with the orchestrator: pre-market scan at 09:00, brief at 09:05 (deadline 09:28), vet at 09:35:05, review at 16:15; the `--books A,B` flag; `--no-llm` to force Book B off.
- [x] **P4.9** Write FakeLLMClient end-to-end tests of a full simulated day with A and B, including: a veto, `neutral`, a timeout, invalid output, `no_trade` mode, and an entry delayed by a pending verdict.
- [x] **P4.10** Write `memory/reviews.py` (S§6.5–6.6, A§4.8):
  - review-target selection (traded, B-vetoed, and notable untraded signals; at most 20) and their evidence for the pack;
  - the review pack's `history` section, including the factor tally;
  - persistence into `daily_reviews`, `signal_reviews`, `process_issues`, and `review_notes`, with linking of recurring issues and notes;
  - the `trader followups list|set` CLI.

  Write tests for: target selection; a linked issue bumping its count rather than duplicating; an unknown or closed `existing_issue_id` becoming a new issue; reviews for non-target signals being dropped; and a missing review recorded as `status = missing`.
- [x] 🛑 **HUMAN GATE G4b:** The human approves one supervised paper session with both books: `uv run trader run-day --books A,B`. **Passed 2026-11-20 (D-072); the day is a golden replay.**

**Done when:**

- the supervised A+B session completed;
- every LLM call is logged with its artifacts;
- B's decisions are journaled with reasons;
- that day's review is in its tables, with a signal review for every target;
- a replay of that day (with recorded LLM outputs replayed, not re-queried) reproduces the decisions.

---

## Phase 5 — Memory, statistics, lessons, weekly reporting

The plan approved on 2026-11-21 is `docs/PHASE5_PLAN.md`. It adds two tasks first, G4b's fixes (D-072), and records the human's four decisions: lessons count only later signals, the bootstrap resamples whole trading days, S§8 gains an "inconclusive" outcome, and `max_turns` rises to 4.

- [x] **P5.0a** The review pack's labels and `max_turns` (D-073):
  - after the open, the market section's `{sym}_gap_pct` is the opening gap, and a new `{sym}_change_pct` the change since the previous close;
  - trades' `gross_pnl_usd` and `fees_est_usd`, books' `net_pnl_usd`;
  - `b_vetoed_triggers` and `b_veto_verdicts` in place of `b_vetoes`;
  - one standing-verdict function for the review and the reports;
  - pack version 3; `max_turns: 4` (the human approves the `settings.yaml` edit).
- [x] **P5.0b** The foreign-order race (D-074): a stop leg on the symbol of an entry still waiting for its answer is logged as that, not as a foreign order; the resync runs either way. (The plan's wait-and-look-again would stall the stream and deadlock the SimClock drivers.)
- [x] **P5.1** Write `memory/stats.py` (S§7.3): per-book and per-epoch metrics, a seeded bootstrap, veto value V with CI, and SPY buy-and-hold comparison. Done (D-075): intervals resample whole days; V's population and the vetoed side's own mean; live R − shadow R; Book B − Book A; the epoch record (migration 0010, `trader epoch show|start`).
- [x] **P5.2** (done, D-076: typed whitelist, forward-only one-look promotion, monthly demotion, `trader lessons evaluate|list`) Write `memory/lessons.py`: the DSL evaluator (P4.10 already stores the review's proposals with status `proposed`) with a whitelist (unknown fields and ops rejected), and the promotion and demotion rules (S§6.3). Add the `trader lessons evaluate --promote` CLI. Write tests, including DSL injection attempts.
- [x] **P5.3** (done, D-077: the playbook in every pack; matches on the vet's candidates, not the brief's; `runtime/playbook.md`; `reports/render.py`) Write `memory/playbook.py`: render `runtime/playbook.md` (at most 15 lessons with evidence), plus the `matching_lessons` computation for context packs.
- [x] **P5.4** (done, D-078: `trader report weekly [--week] [--offline]`, SPY's missing closes filled first) Write `reports/weekly.py`: equity curves A vs B vs SPY, trade stats, V with CI, lessons status, the factor tally, the week's `bad_process` reviews, open process issues and notes, incidents, epoch, and the limitations footer (A§4.10).
- [x] **P5.5** (done, D-079: `trader report evaluation [--epoch] [--through]`, offline; S§8's inconclusive row and how each line is computed) Write `reports/evaluation.py`: the pre-registered evaluation memo (S§8), with every criterion shown as pass, fail, or insufficient data.

**Done when:**

- the reports render from a fixture journal;
- the DSL and promotion logic are fully tested;
- the playbook goes into the prompts within the size caps.

---

## Phase 6 — Automation and operations

The plan approved on 2026-11-23 is `docs/PHASE6_PLAN.md`. It records the human's four decisions:
- the watchdog runs every minute, not every 5 min (RISK §6);
- Windows Task Scheduler runs the jobs under S4U (whether logged on or not), and `trader schedule check` proves it at G6a;
- Windows only, with cron and launchd added if the bot moves;
- retention keeps recordings and LLM artifacts for the current epoch.

With the plan the human also approved how S§8 criterion 4 is computed.

- [x] **P6.1a** (done, D-080: the tasks checked by Task Scheduler's own validate-only call; the wrapper journals and pushes a failed job once a day) The scheduler, in `src/trader/ops/` (in place of `scripts/install_scheduler_*.py`): the task entries and their XML, `schtasks`, the scheduled wrapper (`python -m trader.ops.scheduled`), `trader schedule show|install|uninstall|check` and `trader weekly-job`.
  - **Entries** (ET, which is this PC's local time):
    - `run-day` at 08:25 on weekdays (the process exits on holidays), and since P6.5 again at 08:35–09:15 until the day has started;
    - `watchdog` every minute from 09:25 to 16:05;
    - the weekly job on Saturday at 10:00;
    - the nightly universe build at 20:00, only with `--with-universe`.
  - **DST:** the triggers follow the local wall clock; install refuses a timezone that doesn't follow US Eastern DST.
  - **Show the exact entries and ask before installing.**
- [x] **P6.1b** (done, D-081: S§8 criterion 4 now counts runs of sessions that were unattended and P1-free; run-day keeps the PC awake; doctor checks sleep and notifications) Unattended sessions:
  - the `scheduled` and `human` rows;
  - `memory/unattended.py`;
  - S§8 criterion 4;
  - the weekly report's Operations table.

  Also: keeping the PC awake while run-day runs, and doctor's `machine.sleep` and `notify` checks.
- [x] **P6.2a** (done, D-082: every minute; stale beats read again after 25 s; the engine's own coverage rule; one alert per episode; `execution/flatten.py` shared with `trader flatten`) Write `orchestrator/watchdog.py` per R§6, and `trader watchdog`, with tests using SimBroker and a stale heartbeat. Add the shared flatten (`execution/flatten.py`).
- [x] **P6.2b** (done, D-083: a heartbeat as BOOT begins; claude children die with the engine; `--hold` needs an engine running Book A; an adversarial review's 3 majors and 10 minors fixed, among them `trader flatten` halting before any network call) The engine's side:
  - the heartbeat's `pid` and each book's `flattening` flag;
  - `watchdog_silent`;
  - `claude` children in a kill-on-close job object;
  - `smoke paper --hold`, and the smoke's refusal while an engine runs.
- [x] **P6.3** (done, D-084: backups checked and self-contained, so a stray `-wal` can no longer rewrite one; an optional copy folder; `trader backup`; `trader retention`, recordings kept through the epoch; `disk_low`) Retention and backups:
  - logs kept for `storage.retention_days`; recordings and LLM artifacts also through the current epoch;
  - the daily SQLite online backup, verified and self-contained, 30 copies kept, with an optional copy folder and `trader backup`;
  - `trader retention [--apply]`;
  - a disk-space alert.
- [x] **P6.4** (done, D-085: `docs/RUNBOOK.md`, with a test that every `trader` command and option it quotes exists; `docs/HANDOFF.md` updated for G6a) Write `docs/RUNBOOK.md`. It covers:
  - the daily 2-minute check;
  - reading the reports;
  - halt, resume, and flatten;
  - common failures: Alpaca outage, WebSocket flapping, Claude usage limit or token expiry, a reconciliation mismatch, clock skew, a machine reboot;
  - token renewal (yearly) and key rotation;
  - what to do after a P1;
  - the operating rules for an unattended PC.
- [x] 🛑 **HUMAN GATE G6a:** (passed 2026-11-24, D-086: installed under S4U; the probe, run as the task, passed doctor with 0 FAIL and 0 WARN and pushed through Discord, so S4U reaches the network) The human reviews and runs `uv run trader schedule show`, then `install`, then `check`. Notifications (H0.5) must be set up first.
- [x] 🛑 **HUMAN GATE G6b:** (passed 2026-11-27, D-087: the watchdog flattened the killed engine's share and pushed the P1 about 2 minutes after the kill) A watchdog fire drill in paper, during market hours, with the human present:
  1. Open a position with `smoke paper --marketable --hold`.
  2. Kill the engine process.
  3. Confirm the watchdog flattens the position and alerts within 5 min.
- [x] **P6.5** (done 2026-12-01, D-092: 2026-12-01 had no run, because a timer woke the PC at 08:28, after the 08:25 start had passed, and Task Scheduler never started run-day) Backup starts, so that one missed start can't cost a session:
  - run-day's task gains triggers at 08:35, 08:45, 08:55, 09:05 and 09:15, each able to wake the PC. Task Scheduler ignores them while run-day runs;
  - the wrapper reads today's state before it starts run-day. A day that is DONE or running makes it stand down. A day that booted with no engine running gets a P2 and no restart;
  - doctor's `machine.sleep` reads the unattended sleep timeout and warns under 15 minutes. It also warns when wake timers are off, even on a PC that never sleeps by itself;
  - (D-093, after an audit) a run-day start on a weekend or before 07:30 ET is a catch-up and stands down; before each run-day start the wrapper waits about 3 minutes at most for Alpaca's host.
- [x] 🛑 **HUMAN:** (done 2026-12-01 at 19:43 ET: `schedule show` reads all three tasks "installed, as shown"; run-day's six starts are dated 2026-12-02, 08:25–09:15; next runs: run-day 12-02 08:25, the watchdog 12-02 09:25, weekly-job 12-05 10:00) reinstall the schedule on the evening of 2026-12-01, before midnight, with `uv run trader schedule install` (its first starts are the next day's). Then `uv run trader schedule show` should read run-day "installed, as shown", and the start dates should read 2026-12-02 (RUNBOOK §9.1).

**Done when:**

- 5 consecutive unattended paper sessions (A+B) run with no manual intervention;
- all reports were produced;
- the fire drill passed;
- the human has read the runbook.

---

## Phase 7 — Evaluation period and go-live gate (human-led)

- [ ] **P7.1** Freeze parameters, prompts, and models. Set `eval_epoch: 1` in the DB and record the frozen config hashes in DECISIONS.md.
- [ ] **P7.2** Run for at least 60 trading days. Hold a weekly review with the human (weekly report plus 15 minutes). Only bug fixes are allowed; anything else starts a new epoch (S§9).
- [ ] **P7.3** Generate the evaluation memo: `trader report evaluation` (S§8).
- [ ] 🛑 **HUMAN GATE G7 — go/no-go.** Only the human decides. If the answer is go:
  1. The human opens a separate live Alpaca **cash** account and funds it with $1,000.
  2. The human adds the live keys to `.env`.
  3. The human creates `config/LIVE_APPROVED` (R§7).
  4. Run the first 10 live sessions at `live.size_multiplier: 0.5`.
  5. The live kill criteria in R§7 apply.

  Claude Code may prepare the checklist but must not create `LIVE_APPROVED`, add live keys, or set `mode: live`.

---

## Phase 8 — Optional extensions (only after Phase 7 data exists)

- [ ] **E1** Anonymized vet (S§5.3, `anonymize_entities: true`) as a new epoch, an A/B test of prompt variants.
- [ ] **E2** Book C: Claude chooses from a fixed menu of parameterized setups (S§11), in a third paper account.
- [ ] **E3** An intraday news check for open positions that can only exit or tighten, never add.
- [ ] **E4** Evaluate SIP data ($99/mo) against IEX: compare selection overlap and trigger latency before paying.
- [ ] **E5** Pre-market brief with web research (`allow_web: true`), as a new epoch.

**Not planned, ever:** Fidelity automation (D-001), scripting claude.ai (D-002), margin or shorting with this budget, options.
