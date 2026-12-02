# RUNBOOK.md — running ai-day-trader unattended

This runbook is for whoever operates the bot. It covers the daily check, what each alert means, and what to do when something breaks.

- **Paper only.** Everything here is paper trading until Phase 7's go-live gate (CLAUDE.md).
- **Where to run commands:** PowerShell 7, at the repo root.
- **Which commands need administrator rights:** they are marked *elevated*. Run those from a PowerShell started with "Run as administrator".

> **Emergency stop:** `uv run trader halt --flatten --book all`
>
> - **What it does:** it halts both books before anything else. Then it cancels every order and closes every position at Alpaca, with or without the engine running.
> - **Outside market hours** it sells nothing: open positions get stops that last until cancelled (GTC) instead.
> - **If this PC is down,** go to Alpaca's web dashboard. Close the positions and cancel the open orders in each paper account.

---

## 1. What runs, and when (ET)

| When | What | Task |
|---|---|---|
| Mon–Fri 08:25, and if the day hasn't started, 08:35, 08:45, 08:55, 09:05 and 09:15 (§6.7) | `run-day --books A,B`, the whole session (A§3), then exit at about 16:35. See the list below. | `\ai-day-trader\run-day` |
| Mon–Fri, every minute 09:25–16:05 | `watchdog`. It flattens the books of an engine that stopped beating, and any shares no stop covers (RISK §6). | `\ai-day-trader\watchdog` |
| Sat 10:00 | `weekly-job`: `lessons evaluate --promote`, then `report weekly` | `\ai-day-trader\weekly-job` |
| Mon–Fri 20:00, only if installed `--with-universe` | `universe build` | `\ai-day-trader\universe` |

**The session's times:**
- **08:30** boot;
- **09:05** Book B's brief;
- **09:35** the scan;
- **until 15:30** entries;
- **15:55** the flatten;
- **16:05** end of day (EOD): each book's reconciliation, trades, fees, daily stats and breakers;
- **16:12** the shadow outcomes;
- **16:15** Claude's review;
- **16:30** the report;
- **then** the backup, retention and one last alert push.

**Details:**
- **Holidays and early closes:** every job reads the trading calendar, so run-day exits at once on a holiday. On an early-close day the afternoon moves up with the close: the 15:55 flatten becomes close − 5 min, for example (A§3).
- **S4U logon:** the tasks run under S4U, whether you're signed in or not. Signing out is fine. Shutting down or restarting the PC during a session isn't (§8).

**Where things are,** under `runtime\` (never in git):

| Path | What |
|---|---|
| `reports\YYYY-MM-DD.{md,html}` | the daily report (16:30) |
| `reports\weekly-YYYY-WW.{md,html}` | the weekly report (Saturday) |
| `logs\YYYY-MM-DD.jsonl` | the engine's log, as JSON lines |
| `logs\watchdog-YYYY-MM-DD.jsonl` | the watchdog's log |
| `logs\scheduled\<job>-YYYY-MM-DD.log` | each scheduled job's console output, between a start line and `exit N` |
| `heartbeat.json` | the engine's pulse, every 10 s while it runs |
| `watchdog.json` | the watchdog's last run |
| `trader.db` | the journal. Its `-wal` and `-shm` files sit beside it while it's in use. |
| `backups\trader-YYYY-MM-DD.db` | the daily backups, 30 kept |
| `recordings\YYYY-MM-DD\` | everything a session saw, for `trader replay` |
| `KILL` | the kill switch, when the file exists (§4) |
| `schedule.json`, `schedule\` | what `trader schedule install` registered |

---

## 2. The daily check: 2 minutes, after 16:40 or the next morning

1. **Your phone.** The summary push `trader YYYY-MM-DD` arrives at about 16:30. It gives each book's P&L and trades, then `incidents P1 n, P2 n`.
   - No summary by 17:00 means the day didn't finish: see §6.7.
2. **Any P1 today?** Go to §5 before anything else.
3. **`uv run trader schedule show`** ends with the last five sessions: `unattended`, or `attended:` and why.
   - **The goals:** Phase 6 needs five unattended sessions in a row. S§8's criterion 4 counts 20 with no P1.
4. **Open `runtime\reports\YYYY-MM-DD.html`.**
   - **The header's `halts in force:`** should read `none`. A `daily_loss` or `llm_degraded` halt lifts itself at the next open.
   - **Incidents:** a P1 or P2 here whose push you never got means alerts are broken (§6.9).
   - **Book B:** its LLM attempts (ok, failed, abandoned), the day mode, and whether Claude's review came.
5. **If something looks wrong,** read the end of the run's log. A clean run ends with `exit 0`:

   ```powershell
   Get-Content runtime\logs\scheduled\run-day-YYYY-MM-DD.log -Tail 20
   ```

**Weekly, on the weekend:**
- the weekly report, `runtime\reports\weekly-YYYY-WW.html`. Its Operations table shows each session, unattended or why not;
- `uv run trader followups list`: the process issues and notes from Claude's reviews. Only you close them, with `uv run trader followups set`.

**What counts as stepping in.** Reading never does: reports, `schedule show`, `doctor`, `backup`, `retention`. Each of these does: `trader halt`, `flatten`, `resume`, `smoke paper`, and a `run-day` you start yourself. That session then counts as attended (D-081).
- **Which session it counts against:** the day you type it. In the evening, after DONE, that is the same day's session. On a weekend or holiday it is the next session's (D-093).
- **While you're counting unattended sessions,** run none of them, evenings and weekends included. A book a breaker halted at the last session's EOD can be resumed the next day (that resume counts against the next session).

---

## 3. Reading what the bot leaves

### The daily report
- **The header:** the session, each book's equity and P&L, the halts in force, Book B's LLM attempts, and the day mode.
- **The signals table:** every signal, whether it triggered, its shadow R, and what each book did. For Book B it also gives Claude's verdict and reason.
- **Then:** the trades, the incidents (P1–P3), the LLM calls, Claude's review and the follow-ups it raised, and the limitations.
- **`uv run trader report daily [--date YYYY-MM-DD]`** rebuilds the report from the journal at any time, without going online. Mid-session it shows the day so far.

### The weekly report and the memo
- **`uv run trader report weekly [--week YYYY-Www]`** gives:
  - the equity curves of A, B and SPY;
  - each book's metrics;
  - Claude's veto value V, with its interval;
  - Book B − Book A;
  - lessons and the factor tally;
  - the follow-ups, Operations, incidents and epochs.
- **`uv run trader report evaluation`** judges the epoch by S§8. Deciding anything from it stays yours.

### `heartbeat.json`, while run-day runs

```powershell
Get-Content runtime\heartbeat.json | ConvertFrom-Json
```

- **`ts`** within the last 10 s or so means the engine is alive.
- **`state`** runs from BOOT to DONE.
- **`pid`** is the engine's process.
- **Each book** shows `halted`, `halts`, `positions` and `flattening`.
- **After the day** the file stays, with `state` DONE.

### `watchdog.json`

```powershell
Get-Content runtime\watchdog.json | ConvertFrom-Json
```

- **`ts`** is its last run. From 09:25 to 16:05 on a trading day it should be under a minute old.
- **`verdict`** is one of:
  - `ok`;
  - `acted`: it alerted or flattened something;
  - `outside the window`;
  - `not a trading day`.
- **`heartbeat`** is what it read of the engine's (`status`, `age_s`, `pid`).
- **`books`** is what each account held, and any shares no stop covered.

### The logs
- **`logs\scheduled\run-day-YYYY-MM-DD.log`:** the engine's console. A failure there is also a P2 `scheduled_job_failed` push naming this file.
- **`logs\scheduled\watchdog-YYYY-MM-DD.log`:** one line per run, for example `watchdog 2026-12-01T10:14:00-05:00: ok; heartbeat ...; Book A: flat`.
- **`logs\YYYY-MM-DD.jsonl`:** the engine's own log. To find its recent errors and warnings:

  ```powershell
  Select-String -Path runtime\logs\YYYY-MM-DD.jsonl -Pattern '"level": "(error|warning)"' | Select-Object -Last 30
  ```

---

## 4. Halt, resume, flatten

| You want to | Command | What happens |
|---|---|---|
| Stop new entries, but keep managing what's open | `uv run trader halt --book A` (or `B`, or `all`) | A `manual` halt in the journal. It works without the engine, and a running engine stops entering. Its stops and 15:55 flatten go on. |
| Be flat now | `uv run trader flatten --book A` (or `B`, or `all`) | It halts first. Then it cancels every order and closes every position through Alpaca itself, for up to 60 s. Outside market hours it sells nothing and places GTC stops. A book that isn't flat makes it exit 1, with a P1 `not_flat`. |
| Both, for every book: the emergency stop | `uv run trader halt --flatten --book all` | The same as `flatten --book all`. |
| Stop everything with a file | `New-Item runtime\KILL -ItemType File` | Within a second the engine flattens every book and halts them (`kill_switch`). With the engine down, the watchdog does the same during market hours. Deleting the file resumes nothing. |
| Trade again | `uv run trader resume --book A` | It lists the book's halts, then asks you to type `RESUME A`. It refuses while `runtime\KILL` exists. A drawdown halt also needs `--ack-drawdown`. |

**What lifts each halt:**
- **`trader resume`:** `manual`, `kill_switch`, `p1_incident`, `reconcile_mismatch`, `cash_mismatch` and `losing_streak`; `drawdown` too, with `--ack-drawdown`.
- **The next session's open:** `daily_loss` and `llm_degraded`. `resume` can't lift them sooner.
- **Nothing:** `flattening` is a short-lived marker while a flatten works, and it lapses by itself.

A halted book still reports; it only doesn't enter.

---

## 5. Alerts, and what to do

### After any P1
1. **Read the push.** Whatever raised the P1 has already halted the affected book: `p1_incident`, or `manual` after your own `trader flatten`. It has also flattened the book, or after the close put GTC stops on it.
2. **Check the account,** in Alpaca's dashboard or with `uv run trader flatten --book X`, which prints anything still held.
3. **If the engine died** (`engine_down_flattened`, or `heartbeat.json`'s `ts` stopped moving), wait for the watchdog's alert before starting run-day again.
   - **Why:** that alert comes once its flatten has finished. An engine started earlier would boot into the middle of the watchdog's cancels and sells.
   - **Then** `uv run trader run-day --books A,B` finishes the day: the EOD, the review, the report and the backup.
4. **Find the cause:** the push's text, the daily report's incidents (`uv run trader report daily`), the engine's log and the scheduled log.
5. **Resume only once you understand it:** `uv run trader resume --book X`.

That session no longer counts as unattended, and the P1 restarts criterion 4's count.

### P1s: pushed at once; the book stays halted until you resume it

| Code | From | What happened | What to do |
|---|---|---|---|
| `unprotected_position` | engine | Shares were left without a working stop past R-020's limit. | Find why the stop failed (the log), then resume. |
| `reconcile_mismatch` | engine | Alpaca's positions differ from the journal. | §6.4 |
| `boot_unexplained` | engine, at boot | Positions or orders today's journal can't explain, such as a trade made by hand, or a day that never finished. They're flattened at 09:30:05. | §6.4 |
| `not_flat` | engine at close − 2 min, or `trader flatten` | A book wasn't flat when it had to be. After the close, GTC stops stand overnight. | Flatten it: `trader flatten` sells in market hours, or use the dashboard. After the close, flatten after the next open. |
| `engine_down_flattened` | watchdog | The engine's heartbeat stopped with positions open. | §6.6 |
| `watchdog_unprotected` | watchdog | Shares were still bare when it read them a second time. | As `unprotected_position`. |
| `watchdog_late` | watchdog | A position was still open at close − 2 min. | Find why the engine's 15:55 flatten didn't finish. |
| `watchdog_overnight` | watchdog | After the close, shares had no GTC stop, so it placed one. | Flatten after the next open: `uv run trader flatten --book X`. |

### P2s: pushed; most stop new entries for the day

**Book B and Claude** (Book A always trades on):
- `llm_degraded`: three failed LLM attempts today, so Book B is halted until the next open. If it recurs, check the plan's usage limit or the token (§6.3).
- `llm_unavailable`: no `claude` CLI, or no token, so Book B is off today (§6.3).
- `llm_refused`: a cause a person must fix (a dirty sandbox, a missing prompt, a pack over its cap). The message says which.
- `llm_job_failed`: read the log.

**The breakers at EOD,** each halted until `trader resume`:
- `drawdown`: needs `--ack-drawdown` once you've looked at the drawdown;
- `losing_streak`;
- `cash_mismatch`: `uv run trader fees --book X` shows what Alpaca charged and its cash.

**`daily_loss_limit`:** the book hit its daily loss limit, so it was flattened and is halted until the next open. Nothing to do.

**Reconciliation:** `reconcile_mismatch` when only orders differ, and `eod_reconcile_mismatch`. See §6.4.

**Market data:** `stream_unavailable`, `subscription_refused` and `data_stale`. See §6.2.

**The day itself:** `state_failed`, `trigger_failed`, `scan_failed`, `scan_deadline_missed`, `late_start`, `universe_unavailable`, `assets_unavailable`.
- Some or all of today's entries are off.
- Read the log; if it repeats, raise it.

**Clock:** `clock_skew`. See §6.5.

**The watchdog and the schedule:**
- `engine_down`: the engine isn't beating, and nothing is open. Is run-day running? See §6.6 and §6.7.
- `watchdog_kill_file`: with the engine down, it acted on `runtime\KILL`.
- `watchdog_blind`: it couldn't read an account. Run `uv run trader doctor` (keys, network).
- `watchdog_silent`: the watchdog hasn't run for 10 min. Is its task disabled (§9.2)? Read its scheduled log.
- `scheduled_job_failed`: see §6.7.

**The PC:**
- `disk_low` and `backup_failed`: see §6.8.
- `idle_book_not_flat`: a book kept off today holds positions or orders that nothing watches. Flatten it (`uv run trader flatten --book B` in market hours), or run it.

### P3s: not pushed; they appear in the daily and weekly reports
- **Claude and Book B:**
  - a single failed LLM call;
  - a missed brief;
  - `llm_fingerprint_changed`: expected after a change to a prompt or model;
  - `llm_cli_untested`: see §6.3.
- **The day:** a slow scan; fees not readable; cash drift.
- **Maintenance:** what retention couldn't delete (`retention_failed`).

---

## 6. Common failures

### 6.1 Alpaca is down
Alpaca posts outages at status.alpaca.markets.
- **At boot.**
  - If the calendar can't be read, run-day fails before BOOT and retries every 2 min until 09:20.
  - If boot itself can't read the accounts, it exits with a P2 `scheduled_job_failed` and isn't retried. Once Alpaca is back, start it: `uv run trader run-day --books A,B`.
- **Mid-session.**
  - The engine retries reads. It never re-sends an order blindly, and it stops entering while unsure.
  - Open positions keep their stop legs at Alpaca.
  - Expect P2s such as `reconcile_mismatch` and `data_stale`, and possibly a P1: follow §5.
- **Through the close:** a flatten that couldn't finish gives a `not_flat` and GTC stops. Flatten after the next open.

### 6.2 The market data stream drops or flaps
- **What the engine does:** it reconnects (after 1, 2, 4 … 30 s) and backfills the missing bars.
  - After 120 s without data, new entries stop (`data_stale`, a P2) until data flows again.
  - Positions stay under their stops meanwhile.
- **`subscription_refused` or `stream_unavailable`:** often another program has a market-data connection on the same keys.
  - During a session, don't run `trader stream`, `trader news`, or anything else that uses those keys (§8).
  - Otherwise, check this PC's network.

### 6.3 Claude: the usage limit, the token, CLI updates
- **A usage limit** shows as failed calls (P3) and then `llm_degraded` (P2). Book B stops entering for the day and is back at the next open.
  - **The bot's calls share your Claude subscription,** and its limits, with your own Claude use. Heavy use (long agent runs, workflows) on a session day can use up the 5-hour limit before or during the session. The session still counts as unattended, but Book B's day is lost (D-093).
  - **So on session days,** keep heavy Claude use until after 16:30.
- **The token** lasts a year.
  - `uv run trader doctor`'s `claude.token` line warns from 30 days before it expires.
  - Once it has gone, `claude.auth` fails, and run-day keeps Book B off (`llm_unavailable`).
  - To renew it: §7.1.
- **The CLI updated itself** past `llm.max_tested_cli_version`. You get a P3 `llm_cli_untested` at boot.
  - Outside session hours, rerun the smoke test, following G4a's runbook in `docs/HANDOFF.md`: `uv run trader smoke llm --canary-control --kill-test`. It uses your subscription.
  - When it passes, raise `llm.max_tested_cli_version` in `config/settings.yaml`.

### 6.4 A reconciliation mismatch
- **What it means:** Alpaca's positions or open orders differ from what the journal says the engine did.
- **The usual causes:**
  - a trade or a cancel made by hand in a paper account (don't: §8);
  - an order lost in a network failure;
  - a day that never finished.
- **What to do:**
  1. Compare the account at Alpaca with the incident's message.
  2. Make the account what it should be. For flat, use `uv run trader flatten --book X`.
  3. Then `uv run trader resume --book X`.

### 6.5 The clock is off
- **What happens:** when the PC's clock is more than 2 s off Alpaca's at boot, the engine arms no signals (P2 `clock_skew`). The day trades nothing, but it still reports. The hourly reading only alerts.
- **To fix it** (*elevated*):

  ```powershell
  Set-Service -Name w32time -StartupType Automatic
  Start-Service w32time
  w32tm /resync
  w32tm /query /status
  ```

  Then `uv run trader doctor`'s `alpaca.clock` line must PASS.

### 6.6 The engine died, or the PC restarted mid-session
- **The PC is up.** The watchdog's task needs no sign-in, and acts within about 3 minutes of the engine's last heartbeat:
  - with positions open, it flattens those books (P1 `engine_down_flattened`);
  - with nothing open, it sends a P2 `engine_down`.

  After that alert, `uv run trader run-day --books A,B` finishes the day. Resume each book once you know why the engine died (§5).

  **A restart keeps trading.** It takes the morning's scan from the journal, so `late_start` doesn't apply. It re-arms each signal that has no order yet, after a fresh arm check: one already through its trigger, but not past its chase limit, fires at once. A halted book takes no entries until you resume it.
- **The PC is down,** so nothing on it can act. The stop legs at Alpaca are day orders that lapse at 16:00, so close the positions from Alpaca's dashboard before then.
- **No automatic restart:** once run-day has booted, it is never restarted automatically.

### 6.7 A missed or failed run
- **The PC was asleep at 08:25.** The run-day task also starts at 08:35, 08:45, 08:55, 09:05 and 09:15, and each start can wake the PC (D-092).
  - **Why:** on 2026-12-01 a timer woke the PC at 08:28, but Task Scheduler never started the 08:25 run it had missed, though the PC stayed up. A start that comes while the PC is awake starts on time.
  - **While run-day runs,** Task Scheduler ignores the later starts.
  - **A later start that finds the day over, or running,** does nothing.
  - **One that finds the day booted but no engine running** raises a P2 `scheduled_job_failed`: the engine died. Nothing restarts it automatically (§6.6).
  - **The wake can be late.** The wake alarm fires late by about 0.8% of the time asleep: about 3–4 minutes after a night's sleep, and up to about 30 minutes after a weekend asleep. So Monday's run-day may start at 08:55 or 09:05. Any start up to 09:15 is normal: act only on the 09:25 P2.
  - **Right after a wake** the network takes a few seconds to come back. run-day's start waits about 3 minutes at most for Alpaca's host to answer. The scheduled log then shows "waiting up to 180 s" and "the broker's host answers" (D-093).
- **A catch-up start stands down.** Task Scheduler runs a start it missed at its next chance, which may be after midnight or on a weekend. A run-day start before 07:30 ET or on a Saturday or Sunday logs "this start is Task Scheduler catching up one it missed, and it stands down", and exits. That is normal (D-093).
- **No start worked,** and the 09:25 watchdog pushes a P2 `engine_down` ("is run-day running?"): start it yourself, `uv run trader run-day --books A,B`.
  - Started after 09:36:30, it arms nothing (P2 `late_start`).
  - It still does the EOD, the review and the report.
  - A day you start by hand doesn't count as unattended.
- **The PC was off at 08:25.** No start can wake it.
  - **Turned on by 09:15,** the next start time starts run-day.
  - **After that,** Task Scheduler may catch up the missed start a few minutes after the PC comes up, as it has after some wakes (D-088, D-090). If it doesn't, start run-day yourself.
  - **A catch-up after 09:36:30** arms nothing (`late_start`), yet the day still counts as unattended. Judge such a day yourself (D-093).
- **`scheduled_job_failed`.** The push names the log, `runtime\logs\scheduled\<job>-<date>.log`.
  - A run-day that failed before BOOT is retried every 2 min until 09:20. The retry can still run the whole day, but the session no longer counts as unattended.
  - After that, fix the cause and start it yourself: `uv run trader run-day --books A,B`.
  - A session that finished (DONE) never runs twice.
- **No summary push by 17:00.** Is run-day still running, and in what state? Read `runtime\heartbeat.json`, then the run-day log.

### 6.8 Disk space and backups
- **`disk_low`:** under 2 GiB free when run-day starts.
  - `uv run trader retention` lists what it would delete, and `--apply` deletes it.
  - It keeps recordings and LLM artifacts through the current epoch. So in epoch 0 it frees only logs and simulated or replayed days.
  - Also look at `runtime\backtest\`, and at whatever else fills the disk.
- **`backup_failed`:** its message says whether the backup failed, or only its copy.
  - A copy fails when `storage.backup_copy_dir`'s drive isn't connected or the folder has gone; `uv run trader doctor`'s `backup.copy` line says which.
  - Fix it, then `uv run trader backup`.

### 6.9 Alerts don't arrive
- `uv run trader notify test` sends one. `uv run trader doctor`'s `notify` line shows the provider.
- An alert that couldn't be sent stays unsent, and the next pump tries again. While the engine runs, that is every 5 s.
- **With Discord,** which this bot uses (D-086):
  - **Set the server to All Messages:** long-press its icon → Notifications → All Messages. The bot's messages mention no one, so "Only @mentions" brings no pushes.
  - **Discord holds back phone pushes while you're active in Discord on a computer.** On the desktop app, User Settings → Notifications → Push Notification Inactive Timeout sets how long.
  - **Every alert arrives the same way.** ntfy would mark a P1 urgent, so read each message's first word: `P1` or `P2`.

### 6.10 Restoring the journal from a backup
Do this when `runtime\trader.db` is damaged: `uv run trader doctor`'s `journal` line fails.
1. **Pick a quiet time.** Work after 16:40 or before 08:20, with no run-day running. If 08:25 is close, disable the tasks first (§9.2).
2. **Restore,** moving the damaged journal *and the files beside it* out of the way.

   ```powershell
   New-Item -ItemType Directory runtime\damaged -Force
   Move-Item runtime\trader.db* runtime\damaged\
   Copy-Item runtime\backups\trader-YYYY-MM-DD.db runtime\trader.db
   uv run trader doctor
   ```

   **Why the side files too:** SQLite applies a `-wal` file it finds beside a database to that database, even one another file left there (D-084).
3. **Nothing is lost** unless a session ran after the backup: the newest backup is taken after each finished session. The copy in `storage.backup_copy_dir`, if you set one, is the same file.

---

## 7. Renewals and key rotation

**When:** outside session hours.

**No reinstalling:** each scheduled job reads `.env` when it starts.

### 7.1 The Claude token (yearly)
1. In your own terminal, `claude setup-token`. It prints a token that lasts a year.
2. In `.env`, set `CLAUDE_CODE_OAUTH_TOKEN` to it, and `CLAUDE_TOKEN_CREATED` to today, as `YYYY-MM-DD`.
3. Run `uv run trader doctor`: `claude.auth` and `claude.token` must PASS.

**Where the token goes:** in `.env` only. Never put it in another file, on a command line, or in another tool.

### 7.2 Alpaca keys
1. In Alpaca's dashboard, regenerate the paper account's API keys. The old ones stop working.
2. In `.env`, update the account's keys:
   - Book A: `ALPACA_PAPER_A_KEY_ID` and `ALPACA_PAPER_A_SECRET_KEY`;
   - Book B: `ALPACA_PAPER_B_KEY_ID` and `ALPACA_PAPER_B_SECRET_KEY`.

   Market data uses `ALPACA_DATA_KEY_ID` and `ALPACA_DATA_SECRET_KEY` if you set them, and Book B's keys if not.
3. Run `uv run trader doctor`: `alpaca.A`, `alpaca.B` and the `data.` lines must PASS.

### 7.3 Notifications and EDGAR
- **Notifications:** set `NTFY_TOPIC` or `DISCORD_WEBHOOK_URL` in `.env`, then run `uv run trader notify test`.
- **EDGAR:** `SEC_EDGAR_USER_AGENT` holds your name and email, as the SEC asks.

---

## 8. Operating rules for the unattended PC
- **Change nothing on a trading day** from 08:25 until run-day exits at about 16:35, when `heartbeat.json`'s `state` reads DONE:
  - no edits under `src\`, `prompts\` or `config\`;
  - no `uv sync`;
  - no `git pull` or `git checkout`;
  - no `trader schedule install` or `uninstall`, from midnight: an install's first start is the next day, and re-registering the tasks mid-session ends that day's watchdog runs (D-093).

  **Why:** the engine and each watchdog run load their code from this folder. A replay also checks the source against the hash in each day's `boot.json`.
- **Run one engine, and nothing else that trades or streams:**
  - no `trader run-day` by hand while the scheduled one runs (its lock refuses anyway);
  - during a session, no `trader stream`, `trader news`, `trader scan` or `trader backtest`: they share the accounts' market-data connections and rate limits;
  - no `trader smoke …`. `smoke paper` refuses beside a running engine anyway, except for the fire drill's `--hold`.
- **Never trade by hand** in the paper accounts. The engine reads anything it didn't do as a mismatch.
- **Windows Update:** set active hours to 08:00–17:00 (Settings → Windows Update → Advanced options → Active hours, set manually). An update then restarts the PC outside them.
- **The clock:** keep the Windows Time service on automatic (§6.5).
- **Sleep:**
  - **The rule:** on AC power, allow wake timers, and keep the unattended sleep timeout (set below) at 30 minutes, never under 15, even if the PC never sleeps by itself: anyone can still choose Sleep. run-day keeps the PC awake while it runs.
  - **The safest setting: no Sleep at all** (D-093). With the idle timer off, a PC nobody puts to sleep is simply awake at 08:25, and run-day starts on time with no wake timer involved. Three settings do it, all elevated:
    - **Hide Sleep from the power menu:** `reg add HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\FlyoutMenuSettings /v ShowSleepOption /t REG_DWORD /d 0 /f`. Start → Power then lists no Sleep; sign out and in if it still does. To undo it: `reg delete HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\FlyoutMenuSettings /v ShowSleepOption /f`.
    - **Set the power button to turn off the display, and the sleep button to do nothing:** `powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 4`, then `powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS SBUTTONACTION 0`, then `powercfg /setactive SCHEME_CURRENT`. To undo them, use 3 and 1 instead.
    - **Then don't shut down on a night before a session:** a PC that's off can't be woken. If you find it off on a session morning, switch it on before 09:10. No sign-in is needed.
    - **If you find it asleep during a session,** wake it at once, and don't start run-day by hand.
  - **Putting it to sleep** (Start → Power → Sleep) is fine overnight.
    - **How it wakes:** the run-day task's wake timer wakes the PC a few minutes after 08:25.
    - **If run-day doesn't start then** (2026-11-30 and 2026-12-01), the next start, 10 minutes on, finds the PC still awake and starts it (§6.7, D-092).
    - **Never put it to sleep from 08:25 until run-day exits.** While it sleeps, neither the engine nor the watchdog runs, and only the stop legs at Alpaca protect the positions.
    - **Who put it to sleep:** Event Viewer → Windows Logs → System, Kernel-Power event 187, names the program that asked. `StartMenuExperienceHost.exe` is the Start menu.
    - run-day's keep-awake only stops the idle timer, not a sleep you ask for.
    - The watchdog's every-minute runs don't wake the PC, and its window counts only time awake. After a sleep in the window, its runs carry on past 16:05 for as long as the PC slept, and each exits at once (D-088).
  - **The unattended sleep timeout:** after a timer wake with no keyboard or mouse, Windows sleeps again after this timeout. It defaults to 2 minutes.
    - **It must be at least 15 minutes,** so that a PC a timer woke is still up for run-day's next start. Doctor's `machine.sleep` warns under that (D-092).
    - On 2026-11-30 the PC woke at 08:28, but run-day hadn't started by 08:30, so Windows put it back to sleep. An unexplained wake at 08:35 let run-day start at 08:41 (D-090).
    - It has been 30 minutes since 2026-11-30. To set it again, in PowerShell (as administrator if refused): `powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP 7bc4a2f9-d8fc-4469-b07b-33eb785aaca0 1800`, then `powercfg /setactive SCHEME_CURRENT`.
    - To check it: `powercfg /qh SCHEME_CURRENT SUB_SLEEP 7bc4a2f9-d8fc-4469-b07b-33eb785aaca0` shows `Current AC Power Setting Index: 0x00000708`.
  - **The Saturday job doesn't wake the PC.** If the PC sleeps through 10:00, the job runs a few minutes after you next wake it. On 2026-11-28 it ran at 15:50, 6 minutes after the wake. If the PC sleeps all weekend, it runs beside Monday's run-day, which is harmless.
  - **Wake timers:** Control Panel → Power Options → Change plan settings → Change advanced power settings → Sleep → Allow wake timers → Plugged in: Enable.
  - **The check:** `uv run trader doctor`'s `machine.sleep` line must PASS. It reads the idle timer, the wake timers and the unattended sleep timeout.
  - **Task Scheduler's history** is on since 2026-12-01: Event Viewer → Applications and Services Logs → Microsoft → Windows → TaskScheduler → Operational. If a start is ever missed, it says why.
  - **Modern Standby:** this PC sleeps in S3. A PC whose `powercfg /a` lists "Standby (S0 Low Power Idle)" should simply never sleep on AC.
- **Power and network:** keep the PC plugged in and on a stable connection. A laptop needs its lid open, or set to do nothing when closed.
- **Don't move the repo:** the tasks hold the full path of this folder and of its `.venv`. If either moves, run `uv run trader schedule uninstall`, then `install` again (§9).
- **The journal:** don't keep `runtime\trader.db` open in a database browser during a session.
- **Paper only:** no `mode: live`, live keys or `config\LIVE_APPROVED` before Phase 7's gate.

---

## 9. The schedule

### 9.1 Install and check (HUMAN GATE G6a)
- **`uv run trader schedule show`** changes nothing. It shows:
  - the tasks, their command lines and logon;
  - each task's state: "installed, as shown", "installed, but differs: …" or "not installed";
  - anything that would make install refuse;
  - the last five sessions.
- **`uv run trader schedule install`** asks you to type `INSTALL`, then registers the tasks.
  - **It refuses** while notifications are off, outside a US time zone that keeps Eastern's DST, or without `.venv`.
  - **On "Access is denied",** run it again *elevated*.
  - **Its first starts are the next day's,** counted from when you type `INSTALL`. So install the evening before, never after midnight on a session day (D-093).
  - **`show` doesn't compare dates.** To check them, in PowerShell: `(Get-ScheduledTask -TaskPath '\ai-day-trader\' -TaskName run-day).Triggers.StartBoundary` lists the next session's date at 08:25, 08:35, 08:45, 08:55, 09:05 and 09:15. `Get-ScheduledTask -TaskPath '\ai-day-trader\' | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime` shows each task's next run.
- **`uv run trader schedule check`** proves the tasks work where they run.
  - **How:** a one-off task under the same account runs `trader doctor` and a test push. It prints that task's log, then deletes the task.
  - **The result:** it exits 1 on any FAIL.
  - **If its network checks fail** under S4U, reinstall with `--logon interactive` and check again. The tasks then run only while you're signed in.
- **Reinstall after changing `schedule.boot`** in `config\settings.yaml`. The run-day task's times are set at install, and `show` then reports it as differing.
- **Reinstall after an update that changes the tasks,** such as D-092's backup starts. Until you do, `show` reports the task as "installed, but differs".

### 9.2 Pausing, and removing
- **To skip a day or more,** disable the tasks.
  - **Either** in Task Scheduler: `taskschd.msc`, then Task Scheduler Library → ai-day-trader → right-click each task → Disable.
  - **Or** *elevated*:

    ```powershell
    schtasks /Change /TN "\ai-day-trader\run-day" /DISABLE
    schtasks /Change /TN "\ai-day-trader\watchdog" /DISABLE
    ```

  - **To turn them back on,** use `/ENABLE`.
  - **A session with no run** breaks the unattended streak.
- **To remove the tasks:** `uv run trader schedule uninstall`, which asks first.

---

## 10. The fire drill (HUMAN GATE G6b)
The drill proves that the watchdog flattens a dead engine's position and alerts you.
- **When:** on a scheduled trading day, with you at the PC, early in the session: once `heartbeat.json`'s `state` reads `TRADING` (about 09:35 ET; §3 shows how to read it), and before Book A has filled its two entries for the day.
  - **The share is one of Book A's entries,** and the risk gate checks it like any other. Once Book A has filled 2 entries that day (R-007), or has 2 positions open (R-006), step 1 prints `risk gate: rejected R-007` (or `R-006`) and sends nothing. Try again at the next session.
  - **If Book A has already traded F that day** (R-008), name another liquid stock under $50: `uv run trader smoke paper --marketable --hold --symbol SYMBOL`.
  - **The entry window** is 09:35:03 to 15:30 ET, or to 12:30 before a 13:00 early close.
- **This day doesn't count** toward the unattended sessions. `smoke paper` marks the day as a human's before the gate checks, so a refused attempt also takes the day out of the count.

1. **Buy one share:**

   ```powershell
   uv run trader smoke paper --marketable --hold
   ```

   It buys one share in Book A, under its stop leg, and leaves it for the running engine to own. It needs the scheduled engine running Book A.
2. **Kill the engine:**

   ```powershell
   Stop-Process -Id (Get-Content runtime\heartbeat.json | ConvertFrom-Json).pid -Force
   ```

3. **Pass:** within 5 minutes all three hold:
   - the P1 push, `engine_down_flattened`, arrives;
   - Book A is flat at Alpaca;
   - Book A is halted `p1_incident`.
4. **Then:**
   - `uv run trader run-day --books A,B` finishes the day;
   - `uv run trader resume --book A` lets Book A trade again.

---

## 11. Backups and retention
- **After each finished day:**
  - a backup, checked and self-contained: `runtime\backups\trader-YYYY-MM-DD.db`, with 30 kept;
  - a copy of it in `storage.backup_copy_dir`, if you set one;
  - then retention.
- **`uv run trader backup`** takes a backup now. `--to DIR` writes it into an existing folder instead.
- **An off-disk copy:** set `storage.backup_copy_dir` in `config\settings.yaml` to an existing local folder off this disk, such as a OneDrive or USB folder.
  - **No network shares:** the tasks can't reach one.
  - **The folder is never created for you:** a missing folder means its drive isn't connected.
- **Retention:** `uv run trader retention` lists what goes, and `--apply` deletes it.
  - Logs, simulated days and replays go after `storage.retention_days` (60).
  - Recordings and LLM artifacts also stay through the current epoch, so epoch 0 keeps them all.
  - Reports and backups stay.
- **Restoring:** §6.10.
