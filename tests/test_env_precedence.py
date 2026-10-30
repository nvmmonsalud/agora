"""Credential-source precedence and template hygiene.

Agora loads two dotenv files at startup and no others. The order is the privacy
property: the repository's own `.env` wins, the operator's shared Hermes store is only a
fallback, and a real environment variable outranks both. If that order inverts, an app
that needs two keys starts importing every unrelated credential on the machine.
"""
import pathlib
import re
import subprocess

import pytest

from agora.config import Settings


ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_repo_env_loads_before_the_hermes_fallback(monkeypatch):
    """Order plus the default override=False is what makes the nearest file win."""
    import dotenv

    calls = []

    def record(dotenv_path=None, **kwargs):
        calls.append((str(dotenv_path), kwargs.get("override")))
        return True

    monkeypatch.setattr(dotenv, "load_dotenv", record)
    Settings.from_env()

    assert len(calls) == 2, f"expected exactly two dotenv sources, got {calls}"
    assert calls[0][0] == str(ROOT / ".env"), "the repo's own .env must load first"
    assert calls[1][0] == str(pathlib.Path.home() / ".hermes" / ".env")
    # override must stay at its default (False) or the Hermes fallback would clobber
    # the repo file instead of filling in what it omits.
    assert [override for _, override in calls] == [None, None], calls


def test_env_example_carries_names_and_no_values():
    """A value in the template would be committed, so the template must be empty.

    Commented-out assignments count: an uncommented ``NAME=`` with an empty value is
    still "set" for the dotenv loader, and with ``override=False`` it would shadow a
    populated value from the fallback store with an empty string. Every line here is
    therefore commented out, and no line may carry a value either way.
    """
    text = (ROOT / ".env.example").read_text()
    names = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        body = line[1:].strip() if line.startswith("#") else line
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", body)
        if match is None:
            continue
        name, value = match.groups()
        assert value == "", f"template line carries a value: {line}"
        names.add(name)
    assert {"NOUS_API_KEY", "OPENROUTER_API_KEY"} <= names, sorted(names)


def test_env_example_declares_every_named_assignment_commented_out():
    """Cheap guard against someone un-commenting a blank line in the template."""
    for raw in (ROOT / ".env.example").read_text().splitlines():
        line = raw.strip()
        if re.fullmatch(r"[A-Z][A-Z0-9_]*=", line):
            pytest.fail(f"uncommented empty assignment would shadow the fallback: {line}")


def test_template_is_tracked_even_though_dotenv_files_are_ignored():
    """`.env.*` swallows `.env.example`; the negation in .gitignore is load-bearing."""
    def ignored(path):
        return subprocess.run(
            ["git", "check-ignore", "--quiet", path],
            cwd=ROOT, capture_output=True,
        ).returncode == 0

    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ROOT,
                      capture_output=True).returncode != 0:
        pytest.skip("not a git checkout")

    assert ignored(".env"), "a real .env must never be committable"
    assert ignored(".env.local")
    assert not ignored(".env.example"), "the template must stay committable"
