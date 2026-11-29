"""docs/RUNBOOK.md's commands exist (P6.4): a renamed command or option fails here, not in the
middle of an incident."""

import re

import typer.main

from tests.helpers import REPO
from trader.cli import app

RUNBOOK = REPO / "docs" / "RUNBOOK.md"
WORD = re.compile(r"[a-z][a-z-]*")


def calls() -> list[list[str]]:
    """Every ``trader ...`` in the runbook's code: inline spans and the PowerShell blocks."""
    text = RUNBOOK.read_text(encoding="utf-8")
    blocks = re.findall(r"```powershell\n(.*?)```", text, re.S)
    code = re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", text, flags=re.S))
    code += [line for block in blocks for line in block.splitlines()]
    return [m.group(1).split() for span in code for m in re.finditer(r"\btrader ([^\n]+)", span)]


def problems(words: list[str]) -> list[str]:
    command = typer.main.get_command(app)
    path = ["trader"]
    rest = words
    while rest and hasattr(command, "commands") and WORD.fullmatch(rest[0]):
        found = command.commands.get(rest[0])
        if found is None:
            return [f"{' '.join(path)} has no command {rest[0]!r}"]
        command, path, rest = found, [*path, rest[0]], rest[1:]
    known = {opt for p in command.params for opt in (*p.opts, *p.secondary_opts)}
    flags = [w.strip("[]().,;|") for w in rest if w.lstrip("[").startswith("--")]
    return [f"{' '.join(path)} has no option {flag}" for flag in flags if flag not in known]


def test_every_command_in_the_runbook_exists() -> None:
    found = calls()
    assert len(found) > 30  # the scan finds them: not vacuous
    assert [p for words in found for p in problems(words)] == []


def test_the_check_catches_a_wrong_command_and_option() -> None:
    assert problems(["halt", "--book", "all"]) == []
    assert problems(["hlt"]) == ["trader has no command 'hlt'"]
    assert problems(["schedule", "instal"]) == ["trader schedule has no command 'instal'"]
    assert problems(["flatten", "--books", "A"]) == ["trader flatten has no option --books"]
    assert problems(["report", "daily", "[--date", "YYYY-MM-DD]"]) == []
