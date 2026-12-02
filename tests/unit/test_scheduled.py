"""The scheduled-job wrapper, `python -m trader.ops.scheduled` (P6.1a; DECISIONS D-080)."""

import asyncio
import json
import socket
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.fixtures.simtime import JumpClock
from tests.helpers import FAKE_SECRETS
from trader.config import ConfigError
from trader.core.clock import ET, RealClock, fmt_iso
from trader.memory.journal import open_database
from trader.ops import scheduled
from trader.ops.scheduled import (
    FAILED,
    NETWORK_POLL_S,
    NETWORK_WAIT_S,
    DayState,
    JournalAlert,
    Scheduled,
    broker_reachable,
    day_state,
    invoke_cli,
    job_name,
    last_error,
    split_root,
    stray_start,
)
from trader.orchestrator.lock import LOCK_NAME, RunLock

MORNING = datetime(2026, 11, 24, 8, 25, tzinfo=ET)  # a Tuesday


@pytest.mark.parametrize(
    ("args", "name"),
    [
        (["run-day", "--books", "A,B", "--scheduled"], "run-day"),
        (["universe", "build"], "universe-build"),
        (["schedule", "probe"], "schedule-probe"),
        (["watchdog"], "watchdog"),
        (["--version"], "trader"),
        (["Odd Name!"], "odd_name_"),
    ],
)
def test_job_name(args: list[str], name: str) -> None:
    assert job_name(args) == name


def test_split_root() -> None:
    root, args = split_root(["--root", ".", "watchdog"])
    assert root == Path(".").resolve()
    assert args == ["watchdog"]
    for bad in (["watchdog"], ["--root", "."], []):
        with pytest.raises(SystemExit, match="usage"):
            split_root(bad)


# ---------------------------------------------------------------- the run's rules


class Calls:
    def __init__(
        self,
        codes: list[int],
        states: list[DayState] | None = None,
        *,
        stray: str | None = None,
        net_down: int = 0,
    ) -> None:
        self.codes, self.states = list(codes), list(states or [])
        self.stray = stray  # the catch-up's reason, or None: one of today's starts
        self.net_down = net_down  # the broker's host answers after this many probes
        self.invoked: list[list[str]] = []
        self.alerts: list[tuple[str, int]] = []
        self.slept: list[float] = []
        self.probes = 0

    def run(self, args: list[str], at: datetime = MORNING) -> int:
        clock = JumpClock(at)

        def sleep(seconds: float) -> None:
            self.slept.append(seconds)
            asyncio.run(clock.advance(timedelta(seconds=seconds)))

        def network_up() -> bool:
            self.probes += 1
            return self.probes > self.net_down

        return Scheduled(
            root=Path("R").resolve(),
            args=args,
            clock=clock,
            invoke=lambda argv: self.invoked.append(argv) or self.codes.pop(0),
            sleep=sleep,
            alert=lambda job, code: self.alerts.append((job, code)),
            day_state=lambda: self.states.pop(0),
            stray=lambda: self.stray,
            network_up=network_up,
        ).run()


def test_success_is_quiet() -> None:
    calls = Calls([0])
    assert calls.run(["watchdog"]) == 0
    assert calls.alerts == []
    assert calls.invoked == [["--root", str(Path("R").resolve()), "watchdog"]]


def test_a_failed_job_is_alerted() -> None:
    calls = Calls([1])
    assert calls.run(["weekly-job"]) == 1
    assert calls.alerts == [("weekly-job", 1)]
    assert calls.slept == []


def test_run_day_starts_when_the_day_has_not() -> None:
    calls = Calls([0], ["not_booted"])
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert len(calls.invoked) == 1
    assert calls.alerts == []


@pytest.mark.parametrize("state", ["done", "locked"])
def test_a_start_stands_down_quietly_when_the_day_is_running_or_over(state: DayState) -> None:
    """D-092: Task Scheduler starts run-day again at 08:35-09:15. While one runs, Task Scheduler
    ignores those starts itself; past that, one finds the day running (the lock: a hand-run one)
    or over, and does nothing."""
    calls = Calls([], [state])
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert calls.invoked == []
    assert calls.alerts == []


def test_a_start_never_restarts_a_day_that_booted() -> None:
    """D-092: a backup start finding the session booted, and no engine running, means the
    engine died. It isn't restarted automatically (RUNBOOK §6.6): a P2 tells the human."""
    calls = Calls([], ["booted"])
    assert calls.run(["run-day", "--scheduled"]) == 1
    assert calls.invoked == []
    assert calls.alerts == [("run-day", 1)]
    assert calls.slept == []


def test_an_unreadable_day_still_starts(capsys: pytest.CaptureFixture[str]) -> None:
    def broken() -> DayState:
        raise OSError("the journal is locked")

    invoked: list[list[str]] = []
    code = Scheduled(
        root=Path("R").resolve(),
        args=["run-day", "--scheduled"],
        clock=JumpClock(MORNING),
        invoke=lambda argv: invoked.append(argv) or 0,
        sleep=lambda _s: None,
        alert=lambda _job, _code: None,
        day_state=broken,
        stray=lambda: None,
        network_up=lambda: True,
    ).run()
    assert (code, len(invoked)) == (0, 1)
    assert "today's state couldn't be read; starting anyway" in capsys.readouterr().err


# ---------------------------------------------------------------- catch-ups and the network (D-093)


def test_a_catch_up_stands_down_before_it_reads_anything() -> None:
    """Task Scheduler runs a start it missed at its next chance: a Saturday, or 00:36 on a
    weekday. Run then, the session would boot hours early and meet the 10-hour limit."""
    calls = Calls([], [], stray="it's Saturday", net_down=99)
    assert calls.run(["run-day", "--books", "A,B", "--scheduled"]) == 0
    assert calls.invoked == calls.alerts == calls.slept == []
    assert calls.probes == 0  # no state read (the empty list would raise), no network


@pytest.mark.parametrize("job", [["weekly-job"], ["watchdog"], ["universe", "build"]])
def test_only_run_day_stands_down_as_a_catch_up(job: list[str]) -> None:
    """The weekly job runs on Saturdays, and is caught up after a wake like any other."""
    calls = Calls([0], stray="it's Saturday", net_down=99)
    assert calls.run(job, at=datetime(2026, 12, 5, 15, 50, tzinfo=ET)) == 0
    assert len(calls.invoked) == 1
    assert (calls.probes, calls.slept) == (0, [])  # only run-day waits for the network


def test_a_start_that_cant_tell_whether_it_is_a_catch_up_starts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken() -> str | None:
        raise ConfigError("no settings")

    invoked: list[list[str]] = []
    code = Scheduled(
        root=Path("R").resolve(),
        args=["run-day", "--scheduled"],
        clock=JumpClock(MORNING),
        invoke=lambda argv: invoked.append(argv) or 0,
        sleep=lambda _s: None,
        alert=lambda _job, _code: None,
        day_state=lambda: "not_booted",
        stray=broken,
        network_up=lambda: True,
    ).run()
    assert (code, len(invoked)) == (0, 1)
    assert "couldn't tell whether this start is a catch-up; starting" in capsys.readouterr().err


def test_run_day_waits_for_the_network() -> None:
    """Right after a timer wake: the broker's host answers on the third probe."""
    calls = Calls([0], ["not_booted"], net_down=2)
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert calls.slept == [NETWORK_POLL_S, NETWORK_POLL_S]
    assert (len(calls.invoked), calls.probes, calls.alerts) == (1, 3, [])


def test_run_day_starts_anyway_when_the_network_stays_down() -> None:
    calls = Calls([0], ["not_booted"], net_down=10_000)
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert sum(calls.slept) == NETWORK_WAIT_S
    assert len(calls.invoked) == 1


def test_the_network_wait_ends_at_its_deadline_when_probes_are_slow() -> None:
    """A probe that times out takes 3 s: the clock, not the count of polls, ends the wait."""
    clock = JumpClock(MORNING)
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        asyncio.run(clock.advance(timedelta(seconds=seconds)))

    def slow_and_down() -> bool:
        asyncio.run(clock.advance(timedelta(seconds=scheduled.CONNECT_TIMEOUT_S)))
        return False

    invoked: list[datetime] = []
    Scheduled(
        root=Path("R").resolve(),
        args=["run-day", "--scheduled"],
        clock=clock,
        invoke=lambda _argv: invoked.append(clock.now()) or 0,
        sleep=sleep,
        alert=lambda _job, _code: None,
        day_state=lambda: "not_booted",
        stray=lambda: None,
        network_up=slow_and_down,
    ).run()
    assert slept == [NETWORK_POLL_S] * 36  # 3 s, then 36 rounds of 2 + 3 s: 183 s
    assert invoked == [MORNING + timedelta(seconds=183)]


def test_a_broken_network_probe_never_holds_the_start_back(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken() -> bool:
        raise ValueError("no probe")

    invoked: list[list[str]] = []
    code = Scheduled(
        root=Path("R").resolve(),
        args=["run-day", "--scheduled"],
        clock=JumpClock(MORNING),
        invoke=lambda argv: invoked.append(argv) or 0,
        sleep=lambda _s: pytest.fail("no wait"),
        alert=lambda _job, _code: None,
        day_state=lambda: "not_booted",
        stray=lambda: None,
        network_up=broken,
    ).run()
    assert (code, len(invoked)) == (0, 1)
    assert "the network probe failed; starting" in capsys.readouterr().err


def test_each_run_day_retry_waits_for_the_network_too() -> None:
    calls = Calls([1, 0], ["not_booted", "not_booted"])
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert calls.slept == [scheduled.RETRY_S]
    assert calls.probes == 2  # once before each start


@pytest.mark.parametrize("state", ["done", "locked", "booted"])
def test_a_start_that_stands_down_never_probes_the_network(state: DayState) -> None:
    calls = Calls([], [state], net_down=99)
    calls.run(["run-day", "--scheduled"])
    assert (calls.probes, calls.slept, calls.invoked) == (0, [], [])


WEEK = {  # Wed 12-02 .. Mon 12-07, ET
    "wed 08:25": (datetime(2026, 12, 2, 8, 25, tzinfo=ET), None),
    "wed 07:30": (datetime(2026, 12, 2, 7, 30, tzinfo=ET), None),
    "fri 09:15": (datetime(2026, 12, 4, 9, 15, tzinfo=ET), None),
    "fri 20:00": (datetime(2026, 12, 4, 20, 0, tzinfo=ET), None),  # finds the day DONE
    "mon 08:55": (datetime(2026, 12, 7, 8, 55, tzinfo=ET), None),
    "wed 07:29": (
        datetime(2026, 12, 2, 7, 29, tzinfo=ET),
        "it's 07:29 ET, and today's starts begin at 08:25",
    ),
    "thu 00:36": (
        datetime(2026, 12, 3, 0, 36, tzinfo=ET),
        "it's 00:36 ET, and today's starts begin at 08:25",
    ),
    "sat 10:06": (datetime(2026, 12, 5, 10, 6, tzinfo=ET), "it's Saturday"),
    "sun 17:37": (datetime(2026, 12, 6, 17, 37, tzinfo=ET), "it's Sunday"),
}


@pytest.mark.parametrize("when", list(WEEK))
def test_stray_start(repo: Path, when: str) -> None:
    at, why = WEEK[when]
    assert stray_start(repo, JumpClock(at)) == why


def test_stray_start_without_settings(tmp_path: Path) -> None:
    """A weekend needs no settings; a weekday's window does, and the wrapper then starts."""
    assert stray_start(tmp_path, JumpClock(datetime(2026, 12, 5, 10, 6, tzinfo=ET))) == (
        "it's Saturday"
    )
    with pytest.raises(ConfigError):
        stray_start(tmp_path, JumpClock(MORNING))


class _Conn:
    def __enter__(self) -> "_Conn":
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def test_broker_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """One connection to run-day's first host, closed at once; any OSError is 'not yet'."""
    seen: list[tuple[tuple[str, int], float]] = []
    outcome: list[BaseException | None] = [None]

    def connect(address: tuple[str, int], timeout: float) -> _Conn:
        seen.append((address, timeout))
        if outcome[0] is not None:
            raise outcome[0]
        return _Conn()

    monkeypatch.setattr(socket, "create_connection", connect)
    assert broker_reachable() is True
    assert seen == [(("paper-api.alpaca.markets", 443), scheduled.CONNECT_TIMEOUT_S)]
    for error in (socket.gaierror(11001, "getaddrinfo failed"), TimeoutError(), OSError(10051)):
        outcome[0] = error
        assert broker_reachable() is False


@pytest.mark.parametrize("state", ["done", "locked"])
def test_run_day_stands_down_quietly(state: DayState) -> None:
    calls = Calls([1], ["not_booted", state])
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert len(calls.invoked) == 1
    assert calls.alerts == []


def test_run_day_failing_before_boot_is_retried() -> None:
    calls = Calls([1, 1, 0], ["not_booted", "not_booted", "not_booted"])
    assert calls.run(["run-day", "--scheduled"]) == 0
    assert calls.slept == [scheduled.RETRY_S, scheduled.RETRY_S]
    assert calls.alerts == [("run-day", 1), ("run-day", 1)]  # the alert itself keeps one a day


def test_run_day_is_not_retried_after_0920() -> None:
    calls = Calls([1], ["not_booted", "not_booted"])
    assert calls.run(["run-day"], at=datetime(2026, 11, 24, 9, 20, tzinfo=ET)) == 1
    assert calls.slept == []
    assert calls.alerts == [("run-day", 1)]


def test_a_crashed_engine_is_not_restarted() -> None:
    calls = Calls([1], ["not_booted", "booted"])
    assert calls.run(["run-day"]) == 1
    assert calls.slept == []
    assert calls.alerts == [("run-day", 1)]


# ---------------------------------------------------------------- the CLI in-process


def test_invoke_cli_returns_the_exit_code(tmp_path: Path, repo: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    assert invoke_cli(["--version"]) == 0
    assert invoke_cli(["no-such-command"]) == 2  # a usage error, raised without standalone mode
    assert invoke_cli(["--root", str(empty), "lessons", "list"]) == 1  # no config: _run's exit
    assert invoke_cli(["--root", str(repo), "lessons", "list"]) == 0
    assert invoke_cli(["--root", str(repo), "report", "evaluation", "--through", "nope"]) == 1


# ---------------------------------------------------------------- run-day's state


def _journal(repo: Path) -> sqlite3.Connection:
    conn = open_database(repo / "runtime" / "trader.db")
    conn.isolation_level = None
    return conn


def test_day_state(repo: Path) -> None:
    clock = JumpClock(MORNING)
    assert day_state(repo, clock) == "not_booted"  # no journal yet
    conn = _journal(repo)
    conn.execute(
        "INSERT INTO day_runs (date, kind, name, at) VALUES (?, 'state', 'BOOT', ?)",
        ("2026-11-24", fmt_iso(MORNING)),
    )
    assert day_state(repo, clock) == "booted"
    lock = RunLock(repo / "runtime" / LOCK_NAME)
    lock.acquire()
    try:
        assert day_state(repo, clock) == "locked"
    finally:
        lock.release()
    conn.execute(
        "INSERT INTO trading_days (date, run_status) VALUES ('2026-11-24', 'DONE') "
        "ON CONFLICT (date) DO UPDATE SET run_status = 'DONE'"
    )
    conn.close()
    assert day_state(repo, clock) == "done"


def test_day_state_without_a_config(tmp_path: Path) -> None:
    assert day_state(tmp_path, JumpClock(MORNING)) == "not_booted"


# ---------------------------------------------------------------- the alert


def _incidents(repo: Path) -> list[sqlite3.Row]:
    conn = sqlite3.connect(repo / "runtime" / "trader.db")
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT severity, component, message, detail_json, alerted_at FROM incidents "
        "WHERE code = ?",
        (FAILED,),
    ).fetchall()
    conn.close()
    return rows


def test_the_alert_is_once_a_day_and_redacted(repo: Path) -> None:
    clock = JumpClock(MORNING)
    log = repo / "runtime" / "logs" / "scheduled" / "run-day-2026-11-24.log"
    log.parent.mkdir(parents=True)
    secret = FAKE_SECRETS["ALPACA_PAPER_A_SECRET_KEY"]
    log.write_text(f"== start\nerror: the broker said {secret}\n== exit 1\n", encoding="utf-8")
    alert = JournalAlert(repo, clock, log)
    alert("run-day", 1)
    alert("run-day", 1)
    alert("weekly-job", 1)
    rows = _incidents(repo)
    assert [json.loads(r["detail_json"])["job"] for r in rows] == ["run-day", "weekly-job"]
    first = rows[0]
    assert (first["severity"], first["component"]) == ("P2", "scheduler")
    assert secret not in first["message"]
    assert first["message"].startswith("scheduled run-day failed (exit 1): error: the broker said")
    assert "runtime/logs/scheduled/run-day-2026-11-24.log" in first["message"]
    assert first["alerted_at"] is not None  # pumped (provider none stamps it): no engine runs


def test_the_alert_leaves_pumping_to_a_running_engine(repo: Path) -> None:
    clock = JumpClock(MORNING)
    beat = repo / "runtime" / "heartbeat.json"
    beat.parent.mkdir(parents=True, exist_ok=True)
    beat.write_text(json.dumps({"ts": fmt_iso(MORNING), "state": "TRADING"}), encoding="utf-8")
    log = repo / "runtime" / "logs" / "scheduled" / "x.log"
    JournalAlert(repo, clock, log)("weekly-job", 1)
    assert [r["alerted_at"] for r in _incidents(repo)] == [None]


def test_the_alert_never_raises(tmp_path: Path) -> None:
    JournalAlert(tmp_path, JumpClock(MORNING), tmp_path / "x.log")("run-day", 1)  # no config


def test_last_error(tmp_path: Path) -> None:
    log = tmp_path / "x.log"
    assert last_error(log) == ""
    log.write_text(
        "== start\nfirst\nerror: " + "y" * 400 + "\n\nrun-day failed before BOOT: retrying\n"
        "== exit 1\n",
        encoding="utf-8",
    )
    assert last_error(log) == ("error: " + "y" * 400)[: scheduled.TAIL_CHARS]


# ---------------------------------------------------------------- the real process


def test_importing_the_wrapper_configures_no_logging() -> None:
    """configure_logging binds sys.stderr when its module loads: it must load after the redirect."""
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, trader.ops.scheduled; print('trader.core.logging' in sys.modules, "
            "'trader.cli' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert out.stdout.split() == ["False", "False"]


def _wrapper(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "trader.ops.scheduled", "--root", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def test_a_job_runs_into_its_log(repo: Path) -> None:
    done = _wrapper(repo, "lessons", "list")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == done.stderr == ""  # everything went to the log
    (log,) = (repo / "runtime" / "logs" / "scheduled").glob("lessons-list-*.log")
    lines = log.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("== ")
    assert "start pid" in lines[0]
    assert lines[0].endswith(": trader lessons list")
    assert lines[-1].startswith("== ")
    assert lines[-1].endswith(" exit 0")
    assert _incidents(repo) == []


def test_a_failing_job_is_journaled_once(repo: Path) -> None:
    for _ in range(2):
        done = _wrapper(repo, "report", "evaluation", "--through", "2026-02-31")
        assert done.returncode == 1
    (log,) = (repo / "runtime" / "logs" / "scheduled").glob("report-evaluation-*.log")
    lines = log.read_text(encoding="utf-8").splitlines()
    assert sum(line.startswith("--through takes YYYY-MM-DD") for line in lines) == 2  # both runs
    assert sum("incident" in line and FAILED in line for line in lines) == 1  # the first alerts
    assert lines[-1].endswith(" exit 1")
    rows = _incidents(repo)
    assert len(rows) == 1
    assert json.loads(rows[0]["detail_json"]) == {
        "job": "report-evaluation",
        "exit": 1,
        "log": f"runtime/logs/scheduled/{log.name}",
    }


def test_a_start_on_a_day_that_booted_runs_nothing(repo: Path) -> None:
    """D-092 end to end: the session booted earlier today, and no engine holds the lock.

    The wrapper reads the real clock. On a weekend or before 07:30 ET the same start stands down
    as a catch-up before it reads anything (D-093); BOOT is in for tomorrow too, so a run across
    midnight still never starts a day (and never touches the network)."""
    before = RealClock().now()
    conn = _journal(repo)
    for day in (before.date(), before.date() + timedelta(days=1)):
        conn.execute(
            "INSERT INTO day_runs (date, kind, name, at) VALUES (?, 'state', 'BOOT', ?)",
            (day.isoformat(), fmt_iso(before)),
        )
    conn.close()
    if stray_start(repo, JumpClock(before)) is None:
        # Only "booted" keeps the child, which pytest-socket doesn't reach, off the network: a
        # regression must fail here, in this process, before the child would start a real day.
        assert day_state(repo, RealClock()) == "booted"
    done = _wrapper(repo, "run-day", "--books", "A,B", "--scheduled")
    after = RealClock().now()
    (log,) = (repo / "runtime" / "logs" / "scheduled").glob("run-day-*.log")
    text = log.read_text(encoding="utf-8")
    assert "run-day " + before.date().isoformat() not in text  # the CLI never started the day
    assert "broker's host" not in text  # nor waited for the network
    catch_up = [stray_start(repo, JumpClock(t)) is not None for t in (before, after)]
    if catch_up == [False, False]:
        assert done.returncode == 1, done.stdout + done.stderr
        assert "today's session already booted, but no engine is running" in text
        (row,) = _incidents(repo)
        assert "today's session already booted" in row["message"]
    elif catch_up == [True, True]:
        assert done.returncode == 0, done.stdout + done.stderr
        assert "catching up one it missed, and it stands down" in text
        assert _incidents(repo) == []
    else:  # the run crossed 07:30 or midnight: either outcome is right
        assert done.returncode in (0, 1)
