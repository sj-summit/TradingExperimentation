"""What every scheduled task runs: ``python -m trader.ops.scheduled --root <root> <command...>``
(P6.1a; the Phase 6 plan's decision 3; DECISIONS D-080).

- **Output first.** Under the scheduler nobody sees a console, so before trader's CLI is imported
  (``configure_logging`` binds ``sys.stderr`` when its module loads), file descriptors 1 and 2 and
  ``sys.stdout``/``sys.stderr`` go to ``runtime/logs/scheduled/<job>-<date>.log``, between a
  header (the arguments, the process id) and a footer (the exit code). A process with no console
  at all (``pythonw.exe``, the interactive logon) first gets a hidden one, so console children get
  one too and an interrupt can still reach them.
- **A failure** is a non-zero exit or an exception: ``cli._run`` turns most failures into an exit
  1, which no exception handler would see. It is journaled once per job per day as a P2
  ``scheduled_job_failed`` naming the log and its last error line, redacted, and pushed at once
  unless an engine is running to pump it.
- **run-day** reads today's state before it starts the day, and again after a failure. A
  session already DONE, or another engine holding the lock, is a quiet skip. A failure before
  BOOT is retried every 2 minutes until 09:20 ET. After BOOT it isn't: a crashed engine is not
  restarted automatically (RUNBOOK §6.6).
- **Backup starts** (D-092): Task Scheduler starts run-day again at 08:35-09:15, in case the
  08:25 start was missed. While run-day runs, Task Scheduler ignores those starts itself (one
  instance at a time). Past that, a start that finds the day DONE or running stands down
  quietly, and one that finds it booted with no engine running stands down with the P2: the
  engine died, and only a human restarts it. A state that can't be read starts the day anyway.
- **Catch-ups** (D-093): Task Scheduler runs a start it missed (the PC was off, or asleep with
  no wake) at its next chance, which can be a Saturday or the small hours. A run-day start on a
  weekend, or before 07:30 ET, stands down quietly before it reads anything: run then, a session
  would boot hours early and meet the task's 10-hour limit before DONE, and a weekend start's
  failure would count against Monday's session.
- **The network** (D-093): right after a timer wake it takes a few seconds to come back, and
  run-day's first call (the calendar) gives up after about 4-10 s. Before each run-day start the
  wrapper waits, up to 3 minutes, for the broker's host to answer, then starts whatever it found.
"""

import asyncio
import json
import os
import re
import sqlite3
import sys
import time
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import time as clock_time
from datetime import timedelta
from pathlib import Path
from subprocess import list2cmdline
from typing import Literal
from urllib.parse import urlsplit

# Nothing that configures logging may be imported before the output is redirected (above).
from trader.core.clock import Clock, RealClock, fmt_iso

LOGS = Path("runtime") / "logs" / "scheduled"
FAILED = "scheduled_job_failed"
RETRY_S = 120.0
RETRY_UNTIL = clock_time(9, 20)  # ET: the brief's last attempt starts at 09:27
NETWORK_WAIT_S = 180.0  # D-093: after a wake the network was back within 11 s on every resume
NETWORK_POLL_S = 2.0
CONNECT_TIMEOUT_S = 3.0
TAIL_CHARS = 300
DayState = Literal["done", "locked", "booted", "not_booted"]
Invoke = Callable[[list[str]], int]
STAND_DOWN: Mapping[DayState, str] = {  # quiet: nothing is wrong
    "done": "run-day: this session already ran to the end; nothing to do",
    "locked": "run-day: another run-day is running; this one stands down",
}
BOOTED = (
    "run-day: today's session already booted, but no engine is running: a crashed engine isn't "
    "restarted automatically (RUNBOOK §6.6)"
)


def job_name(args: Sequence[str]) -> str:
    """``run-day``, ``universe-build``, ``schedule-probe``...: the command's words, before its
    first option."""
    words: list[str] = []
    for arg in args:
        if arg.startswith("-"):
            break
        words.append(arg)
    return re.sub(r"[^a-z0-9-]", "_", "-".join(words).lower()) or "trader"


def split_root(args: Sequence[str]) -> tuple[Path, list[str]]:
    if len(args) < 3 or args[0] != "--root":
        raise SystemExit("usage: python -m trader.ops.scheduled --root <root> <command...>")
    return Path(args[1]).resolve(), list(args[2:])


def log_path(root: Path, args: Sequence[str], clock: Clock) -> Path:
    return root / LOGS / f"{job_name(args)}-{clock.now():%Y-%m-%d}.log"


# ---------------------------------------------------------------- the run


@dataclass(frozen=True)
class Scheduled:
    root: Path
    args: list[str]  # trader's arguments after --root
    clock: Clock
    invoke: Invoke
    sleep: Callable[[float], None]
    alert: Callable[[str, int], None]  # (job, exit code): journaled once a day, pushed
    day_state: Callable[[], DayState]  # run-day only
    stray: Callable[[], str | None]  # run-day only: why this start is a catch-up, or None
    network_up: Callable[[], bool]  # run-day only: whether the broker's host answers

    @property
    def job(self) -> str:
        return job_name(self.args)

    def run(self) -> int:
        if self.job == "run-day":  # the 08:25 start, a backup start (D-092), or a late one
            why = self._stray()
            if why is not None:
                say(
                    f"run-day: {why}: this start is Task Scheduler catching up one it missed, "
                    "and it stands down (D-093)"
                )
                return 0
            start = self._start_state()
            if start is not None and start in STAND_DOWN:
                say(STAND_DOWN[start])
                return 0
            if start == "booted":
                say(BOOTED)
                self.alert(self.job, 1)
                return 1
        while True:
            if self.job == "run-day":
                self._await_network()
            code = self.invoke(["--root", str(self.root), *self.args])
            if code == 0:
                return 0
            state: DayState | None = None
            if self.job == "run-day":
                state = self.day_state()
                if state in STAND_DOWN:
                    say(STAND_DOWN[state])
                    return 0
            self.alert(self.job, code)
            if state == "not_booted" and self.clock.now().time() < RETRY_UNTIL:
                say(f"run-day failed before BOOT: retrying in {RETRY_S:.0f} s")
                self.sleep(RETRY_S)
                continue
            return code

    def _stray(self) -> str | None:
        """Why this start is a catch-up; None (start) when that can't be told."""
        try:
            return self.stray()
        except Exception:
            say("run-day: couldn't tell whether this start is a catch-up; starting", err=True)
            traceback.print_exc()
            return None

    def _start_state(self) -> DayState | None:
        """Today's state before starting; None (start anyway) when it can't be read."""
        try:
            return self.day_state()
        except Exception:
            say("run-day: today's state couldn't be read; starting anyway", err=True)
            traceback.print_exc()
            return None

    def _await_network(self) -> None:
        """Wait up to NETWORK_WAIT_S for the broker's host to answer (D-093), then go on either
        way: run-day itself says what's wrong. A failure before BOOT is retried, but it costs the
        session its unattended count, so a start right at a timer wake shouldn't race the
        network back."""
        if self._probe():
            return
        say(f"run-day: the broker's host doesn't answer yet; waiting up to {NETWORK_WAIT_S:.0f} s")
        deadline = self.clock.now() + timedelta(seconds=NETWORK_WAIT_S)
        for _ in range(int(NETWORK_WAIT_S / NETWORK_POLL_S)):  # bounded if the clock stalls
            if self.clock.now() >= deadline:
                break
            self.sleep(NETWORK_POLL_S)
            if self._probe():
                say("run-day: the broker's host answers; starting")
                return
        say("run-day: the broker's host still doesn't answer; starting anyway")

    def _probe(self) -> bool:
        """The wait is a courtesy: a probe that breaks never holds the start back."""
        try:
            return self.network_up()
        except Exception:
            say("run-day: the network probe failed; starting", err=True)
            traceback.print_exc()
            return True


def invoke_cli(args: list[str]) -> int:
    """Run trader's CLI in this process and return its exit code, however it ends. Without
    standalone mode typer returns an Exit's code, and raises the rest."""
    import typer

    from trader.cli import app

    try:
        result = app(args=args, prog_name="trader", standalone_mode=False)
    except typer.Abort:
        say("aborted", err=True)
        return 1
    except typer.TyperException as exc:  # a usage error and the like
        say(f"Error: {exc.format_message()}", err=True)
        return exc.exit_code or 1
    except SystemExit as exc:
        return _code(exc.code)
    except Exception:
        traceback.print_exc()
        return 1
    return _code(result)


def _code(value: object) -> int:
    if value is None:
        return 0
    return value if isinstance(value, int) else 1


# ---------------------------------------------------------------- run-day's state


def day_state(root: Path, clock: Clock) -> DayState:
    """Where today's session stands, read with sqlite3 alone (the engine may hold the journal)."""
    from trader.config import ConfigError, load_config
    from trader.orchestrator.lock import LOCK_NAME, RunLock, RunLockError

    try:
        cfg = load_config(root)
    except ConfigError:
        return "not_booted"
    db = cfg.path(cfg.settings.storage.db_path)
    today = clock.now().date().isoformat()
    status, booted = None, False
    if db.exists():
        conn = sqlite3.connect(db)
        try:
            conn.execute("PRAGMA query_only = 1")
            row = conn.execute(
                "SELECT run_status FROM trading_days WHERE date = ?", (today,)
            ).fetchone()
            status = row[0] if row else None
            booted = (
                conn.execute(
                    "SELECT 1 FROM day_runs WHERE date = ? AND kind = 'state' AND name = 'BOOT'",
                    (today,),
                ).fetchone()
                is not None
            )
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    if status == "DONE":
        return "done"
    lock = RunLock(db.parent / LOCK_NAME)
    try:
        lock.acquire()  # before our run-day starts, or after it failed: none of ours holds it
    except RunLockError:
        return "locked"
    lock.release()
    return "booted" if booted else "not_booted"


def stray_start(root: Path, clock: Clock) -> str | None:
    """Why a run-day start now can only be Task Scheduler catching up one it missed, or None
    (D-093): a weekend, or earlier than ``catch_up_before`` (07:30 ET). Raises when the settings
    can't be read (the wrapper then starts: run-day says what's wrong)."""
    now = clock.now()
    if now.weekday() >= 5:  # Monday is 0
        return f"it's {now:%A}"
    from trader.config import load_config
    from trader.ops.scheduler import catch_up_before, run_day_start

    settings = load_config(root).settings
    if now.time() < catch_up_before(settings):
        return f"it's {now:%H:%M} ET, and today's starts begin at {run_day_start(settings):%H:%M}"
    return None


def broker_reachable() -> bool:
    """Whether a connection to the broker's API host opens (its name resolves, then TCP), closed
    at once. run-day's first call, the calendar, goes there."""
    import socket

    from trader.data.alpaca_rest import TRADING_PAPER_URL

    url = urlsplit(TRADING_PAPER_URL)
    try:
        with socket.create_connection(
            (url.hostname or "", url.port or 443), timeout=CONNECT_TIMEOUT_S
        ):
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- the alert


class JournalAlert:
    """One P2 ``scheduled_job_failed`` per job per day, pushed at once unless an engine is
    running: then its own pump sends it, so two pumps never race."""

    def __init__(self, root: Path, clock: Clock, log: Path) -> None:
        self._root, self._clock, self._log = root, clock, log

    def __call__(self, job: str, code: int) -> None:
        try:
            asyncio.run(self._alert(job, code))
        except Exception:  # the job's own failure is already in the log; so is this
            say("could not journal or push the failure:", err=True)
            traceback.print_exc()

    async def _alert(self, job: str, code: int) -> None:
        from trader.config import load_config
        from trader.core.redact import redact_text
        from trader.memory.incidents import record_incident
        from trader.memory.journal import Journal
        from trader.notify import notifier_from_config, pump_alerts
        from trader.orchestrator.heartbeat import heartbeat_path, read_heartbeat

        cfg = load_config(self._root)
        db = cfg.path(cfg.settings.storage.db_path)
        now = self._clock.now()
        last = redact_text(last_error(self._log), cfg.secrets.redaction_map())
        where = self._log.relative_to(self._root).as_posix()
        async with await Journal.open(db) as journal:
            rows = await journal.fetch_all(
                "SELECT detail_json FROM incidents WHERE code = ? AND ts LIKE ?",
                (FAILED, f"{now.date().isoformat()}T%"),
            )
            if not any(json.loads(r["detail_json"] or "{}").get("job") == job for r in rows):
                await record_incident(
                    journal,
                    at=now,
                    severity="P2",
                    component="scheduler",
                    code=FAILED,
                    message=f"scheduled {job} failed (exit {code}): {last or 'no error line'}; "
                    f"see {where}",
                    detail={"job": job, "exit": code, "log": where},
                )
            if not read_heartbeat(heartbeat_path(db), self._clock.now()).fresh:
                await pump_alerts(journal, notifier_from_config(cfg), self._clock)


def last_error(log: Path) -> str:
    """The log's last line that isn't the wrapper's own, cut short."""
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        text = line.strip()
        if text and not text.startswith("== ") and not text.startswith("run-day failed before"):
            return text[:TAIL_CHARS]
    return ""


# ---------------------------------------------------------------- the process


def say(text: str, *, err: bool = False) -> None:
    """One line to the log (the redirected stdout, or stderr), flushed at once."""
    stream = sys.stderr if err else sys.stdout
    if stream is not None:  # pythonw before the redirect
        stream.write(text + "\n")
        stream.flush()


@contextmanager
def output_to(log: Path) -> Iterator[None]:
    """Send this process's output, its children's included, to ``log``."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8", errors="backslashreplace", buffering=1) as stream:
        saved = [_dup(fd) for fd in (1, 2)]
        old = sys.stdout, sys.stderr
        try:
            for fd in (1, 2):
                os.dup2(stream.fileno(), fd)
            _std_handles()
            sys.stdout = sys.stderr = stream
            yield
        finally:
            with suppress(Exception):
                stream.flush()
            sys.stdout, sys.stderr = old
            for fd, copy in zip((1, 2), saved, strict=True):
                if copy is not None:
                    os.dup2(copy, fd)
                    os.close(copy)
            _std_handles()


def _dup(fd: int) -> int | None:
    try:
        return os.dup(fd)
    except OSError:  # pythonw: no stdout or stderr at all
        return None


def _std_handles() -> None:
    """Point Windows' standard handles at file descriptors 1 and 2, for child processes."""
    if sys.platform != "win32":
        return
    import ctypes
    import msvcrt

    kernel32 = ctypes.windll.kernel32
    for fd, which in ((1, -11), (2, -12)):  # STD_OUTPUT_HANDLE, STD_ERROR_HANDLE
        with suppress(OSError):
            kernel32.SetStdHandle(which, msvcrt.get_osfhandle(fd))


def hidden_console() -> None:
    """pythonw has no console: give it a hidden one, so console children (claude, taskkill) don't
    each open a window, and CTRL_BREAK can reach them."""
    if sys.platform != "win32":
        return
    import ctypes

    kernel32 = ctypes.windll.kernel32
    if kernel32.GetConsoleWindow():
        return
    if kernel32.AllocConsole():
        window = kernel32.GetConsoleWindow()
        if window:
            ctypes.windll.user32.ShowWindow(window, 0)  # SW_HIDE


def main(argv: Sequence[str] | None = None) -> int:
    root, args = split_root(list(sys.argv[1:] if argv is None else argv))
    clock = RealClock()
    log = log_path(root, args, clock)
    hidden_console()  # before the redirect: a new console resets the standard handles
    with output_to(log):
        say(f"== {fmt_iso(clock.now())} start pid {os.getpid()}: trader {list2cmdline(args)}")
        try:
            code = Scheduled(
                root=root,
                args=args,
                clock=clock,
                invoke=invoke_cli,
                sleep=time.sleep,
                alert=JournalAlert(root, clock, log),
                day_state=lambda: day_state(root, clock),
                stray=lambda: stray_start(root, clock),
                network_up=broker_reachable,
            ).run()
        except BaseException:  # the wrapper itself must never die without a word
            traceback.print_exc()
            code = 1
        say(f"== {fmt_iso(clock.now())} exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
