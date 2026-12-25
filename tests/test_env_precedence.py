"""Credential-source precedence and template hygiene.

Agora reads two dotenv files at startup and no others, and copies only the names in
`DOTENV_ALLOWLIST` into the process environment. The order is the privacy property: the
repository's own `.env` wins, the operator's shared Hermes store is only a fallback, and
a real environment variable outranks both. If that order inverts, an app that needs two
keys starts importing every unrelated credential on the machine.
"""
import ast
import os
import pathlib
import re
import subprocess

import pytest

from agora.config import DOTENV_ALLOWLIST, PROVIDERS, Settings


ROOT = pathlib.Path(__file__).resolve().parents[1]


def _write_env(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{name}={value}\n" for name, value in entries))


def _isolate_sources(tmp_path, monkeypatch):
    """Point startup at two temporary files and record which one it reads first."""
    import dotenv
    import agora.config as config_module

    real_values = dotenv.dotenv_values
    read = []

    def values(dotenv_path=None, **kwargs):
        read.append(str(dotenv_path))
        return real_values(dotenv_path, **kwargs)

    monkeypatch.setattr(dotenv, "dotenv_values", values)
    monkeypatch.setattr(pathlib.Path, "home", staticmethod(lambda: tmp_path))
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    # from_env derives the repo file from its own module path: parents[1] / '.env'.
    monkeypatch.setattr(config_module, "__file__", str(tmp_path / "pkg" / "config.py"))
    return read


def test_repo_env_loads_before_the_hermes_fallback(tmp_path, monkeypatch):
    """Nearest source wins, the real environment outranks both, and nothing else enters.

    Both sides are real files parsed by the real loader. Only the allowlisted names may
    cross the dotenv boundary: the shared Hermes store holds dozens of unrelated
    credentials, so a file being read is not permission to import every key in it.
    """
    repo_entries = [
        ("NOUS_API_KEY", "repo-nous"),
        ("AGORA_PORT", "1111"),
        ("AGORA_MAX_ACTIVE", "3"),
        ("TELEGRAM_BOT_TOKEN", ""),
        ("GITHUB_TOKEN", "repo-secret"),
    ]
    hermes_entries = [
        ("NOUS_API_KEY", "hermes-nous"),
        ("OPENROUTER_API_KEY", "hermes-openrouter"),
        ("AGORA_PORT", "2222"),
        ("AGORA_MAX_ACTIVE", "4"),
        ("TELEGRAM_BOT_TOKEN", "hermes-token"),
        ("GITHUB_TOKEN", "hermes-secret"),
    ]
    repo = tmp_path / ".env"
    hermes = tmp_path / ".hermes" / ".env"
    _write_env(repo, repo_entries)
    _write_env(hermes, hermes_entries)
    read = _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST + ("GITHUB_TOKEN",):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AGORA_MAX_ACTIVE", "9")   # a real environment variable outranks files

    settings = Settings.from_env()
    repo_values = dict(repo_entries)
    hermes_values = dict(hermes_entries)

    assert read == [str(repo), str(hermes)], "repo file must be read first"
    # repo > hermes: the nearer file fills a name the farther one also carries…
    assert os.environ.get("NOUS_API_KEY") == "repo-nous"
    assert os.environ.get("AGORA_PORT") == "1111"
    # …hermes only supplies what the repo file omits…
    assert os.environ.get("OPENROUTER_API_KEY") == "hermes-openrouter"
    # …an explicit empty value still counts as set…
    assert os.environ.get("TELEGRAM_BOT_TOKEN") == ""
    # …and the real environment outranks both files.
    assert os.environ.get("AGORA_MAX_ACTIVE") == "9"

    assert settings.port == 1111
    assert settings.max_active == 9
    assert settings.provider_for("nous").api_key == repo_values["NOUS_API_KEY"]
    assert settings.provider_for("openrouter").api_key == hermes_values["OPENROUTER_API_KEY"]

    assert os.environ.get("GITHUB_TOKEN") is None, "an unrelated secret was imported"


@pytest.mark.parametrize(("source", "expected"), [
    ("process", "process-nous"),
    ("empty process", ""),
    ("repo", "repo-nous"),
    ("fallback", "fallback-nous"),
])
def test_dotenv_references_follow_source_precedence(tmp_path, monkeypatch, source, expected):
    """``${NAME}`` must expand to the same winning value the named setting itself gets."""
    _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)
    reference = ("OPENROUTER_API_KEY", "${NOUS_API_KEY}")
    repo = [] if source == "fallback" else [("NOUS_API_KEY", "repo-nous"), reference]
    _write_env(tmp_path / ".env", repo)
    _write_env(tmp_path / ".hermes" / ".env", [("NOUS_API_KEY", "fallback-nous"), reference])
    if source in ("process", "empty process"):
        monkeypatch.setenv("NOUS_API_KEY", expected)

    settings = Settings.from_env()

    assert settings.provider_for("nous").api_key == expected
    assert settings.provider_for("openrouter").api_key == expected


def test_fallback_references_use_the_value_the_repo_file_supplied(tmp_path, monkeypatch):
    """A reference in the farther file must not resurrect the value it lost to."""
    _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)
    _write_env(tmp_path / ".env", [("NOUS_API_KEY", "repo-nous")])
    _write_env(tmp_path / ".hermes" / ".env", [
        ("NOUS_API_KEY", "fallback-nous"),
        ("OPENROUTER_API_KEY", "${NOUS_API_KEY}"),
    ])

    settings = Settings.from_env()

    expected = "repo-nous"
    assert settings.provider_for("openrouter").api_key == expected


def test_bare_allowlisted_name_does_not_shadow_the_hermes_fallback(tmp_path, monkeypatch):
    """A parsed None from a bare name is skipped; explicit ``NAME=`` stays distinct."""
    (tmp_path / ".env").write_text("NOUS_API_KEY\n")
    _write_env(tmp_path / ".hermes" / ".env", [("NOUS_API_KEY", "hermes-nous")])
    _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env()

    assert os.environ.get("NOUS_API_KEY") == "hermes-nous"
    assert settings.provider_for("nous").api_key == os.environ["NOUS_API_KEY"]


@pytest.mark.parametrize("disabled_value", ["1", "TRUE", "t", "Yes", "Y"])
def test_truthy_dotenv_disabled_skips_opening_both_sources(
    tmp_path, monkeypatch, disabled_value,
):
    """Mirror python-dotenv's truthy disable switch before either file is read."""
    repo = tmp_path / ".env"
    hermes = tmp_path / ".hermes" / ".env"
    _write_env(repo, [("NOUS_API_KEY", "repo-nous")])
    _write_env(hermes, [("OPENROUTER_API_KEY", "hermes-openrouter")])
    read = _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", disabled_value)

    Settings.from_env()

    assert read == [], "disabled dotenv loading must not open either source"
    assert "NOUS_API_KEY" not in os.environ
    assert "OPENROUTER_API_KEY" not in os.environ


def test_env_example_carries_names_and_no_values():
    """A value in the template would be committed, so the template must be empty.

    Commented-out assignments count: an uncommented ``NAME=`` with an empty value is
    still "set", and because startup copies allowlisted names into an otherwise unset
    environment it would shadow a populated value from the fallback store. Every line
    here is therefore commented out, and no line may carry a value either way.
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


def _read_env_names(path):
    """Literal names passed to ``os.getenv`` or ``os.environ.get`` in one module."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or not isinstance(node.args[0], ast.Constant):
            continue
        name = node.args[0].value
        if not isinstance(name, str):
            continue
        owner = func.value
        if func.attr == "getenv" and isinstance(owner, ast.Name) and owner.id == "os":
            names.add(name)
        elif (func.attr == "get" and isinstance(owner, ast.Attribute)
              and owner.attr == "environ"):
            names.add(name)
    return names


def test_every_environment_name_the_code_reads_is_allowlisted():
    """Dotenv-imported names are allowlisted; the process-only disable switch is exempt."""
    read = _read_env_names(ROOT / "agora" / "config.py")
    read |= _read_env_names(ROOT / "notify.py")
    # Provider keys are read through `provider.api_key_env`, so the AST cannot see them.
    read |= {provider.api_key_env for provider in PROVIDERS}
    # This bootstrap control is intentionally read only from the real process env,
    # before dotenv is imported or either file is read.
    read.discard("PYTHON_DOTENV_DISABLED")
    missing = read - set(DOTENV_ALLOWLIST)
    assert not missing, f"read but not allowlisted: {sorted(missing)}"


def test_the_template_only_names_allowlisted_variables():
    """A template key the loader ignores would be a documented knob that does nothing."""
    names = set()
    for raw in (ROOT / ".env.example").read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        body = line[1:].strip() if line.startswith("#") else line
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)(?:=.*)?", body)
        if match:
            names.add(match.group(1))
    missing = names - set(DOTENV_ALLOWLIST)
    assert not missing, f"template names not allowlisted: {sorted(missing)}"


@pytest.mark.parametrize("field", ["call_timeout", "session_timeout", "heartbeat_interval"])
@pytest.mark.parametrize("value", [float("inf"), float("nan"), 0.0, -1.0])
def test_a_duration_must_be_a_positive_finite_number(field, value):
    """inf and nan are not <= 0, so both passed as deadlines that never arrive."""
    with pytest.raises(ValueError):
        Settings(**{field: value})


# --- References may see allowlisted names only (issue #49) ---

from agora.config import DotenvReferenceError  # noqa: E402

CANARY = "canary-value-not-a-credential"


def _fresh_sources(tmp_path, monkeypatch, repo=(), fallback=()):
    _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)
    _write_env(tmp_path / ".env", list(repo))
    _write_env(tmp_path / ".hermes" / ".env", list(fallback))


@pytest.mark.parametrize(("where", "repo", "fallback"), [
    # The unlisted name lives only in the process environment.
    ("process", [("TELEGRAM_HOME_CHANNEL", "${UNLISTED_CANARY}")], []),
    ("process, fallback file", [], [("TELEGRAM_HOME_CHANNEL", "${UNLISTED_CANARY}")]),
    # The unlisted name is an earlier line of the same file: the shared store's usual shape.
    ("same file", [], [("OTHER_SERVICE_KEY", CANARY), ("NOUS_API_KEY", "${OTHER_SERVICE_KEY}")]),
    ("same file, embedded", [("OTHER_SERVICE_KEY", CANARY),
                             ("AGORA_DB_PATH", "/tmp/x-${OTHER_SERVICE_KEY}.db")], []),
    # A default does not make an unlisted name readable.
    ("with default", [("NOUS_API_KEY", "${UNLISTED_CANARY:-fallback}")], []),
])
def test_a_reference_to_an_unlisted_name_refuses_startup(tmp_path, monkeypatch, where, repo, fallback):
    """The allowlist filtered names, not values: ALLOWED=${ANYTHING} imported ANYTHING's value."""
    _fresh_sources(tmp_path, monkeypatch, repo, fallback)
    monkeypatch.setenv("UNLISTED_CANARY", CANARY)
    before = dict(os.environ)

    with pytest.raises(DotenvReferenceError) as refusal:
        Settings.from_env()

    message = str(refusal.value)
    setting = (repo or fallback)[-1][0]
    assert setting in message, "the operator must be told which setting to fix"
    assert CANARY not in message, "the refusal must not carry the value it refused to import"
    assert dict(os.environ) == before, "a refused file imports nothing"


def test_a_refused_fallback_file_does_not_undo_the_repo_file(tmp_path, monkeypatch):
    _fresh_sources(tmp_path, monkeypatch,
                   repo=[("NOUS_API_KEY", "repo-nous")],
                   fallback=[("OPENROUTER_API_KEY", "${UNLISTED_CANARY}")])
    monkeypatch.setenv("UNLISTED_CANARY", CANARY)
    with pytest.raises(DotenvReferenceError):
        Settings.from_env()
    assert CANARY not in os.environ.get("OPENROUTER_API_KEY", "")


def test_lines_agora_does_not_use_cannot_refuse_a_startup(tmp_path, monkeypatch):
    """The shared store refers to itself freely, and a value that lost is never read."""
    _fresh_sources(
        tmp_path, monkeypatch,
        repo=[("NOUS_API_KEY", "repo-nous")],
        fallback=[
            ("OTHER_SERVICE_KEY", CANARY),
            ("OTHER_SERVICE_URL", "https://example.invalid/${OTHER_SERVICE_KEY}"),
            # Already supplied by the repository file and by the environment below.
            ("NOUS_API_KEY", "${OTHER_SERVICE_KEY}"),
            ("OPENROUTER_API_KEY", "${OTHER_SERVICE_KEY}"),
        ],
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "process-openrouter")

    settings = Settings.from_env()

    winners = {"nous": "repo-nous", "openrouter": "process-openrouter"}
    assert {name: settings.provider_for(name).api_key for name in winners} == winners
    assert CANARY not in "".join(os.environ.get(name, "") for name in DOTENV_ALLOWLIST)
    assert "OTHER_SERVICE_KEY" not in os.environ


@pytest.mark.parametrize(("value", "expected"), [
    ("${NOUS_API_KEY}", "listed"),
    ("pre-${NOUS_API_KEY}-post", "pre-listed-post"),
    ("${NOUS_API_KEY:-unused}", "listed"),
    # Undefined, a forward reference, and a bare earlier name resolve as python-dotenv does.
    ("${TELEGRAM_HOME_CHANNEL:-fallback}", "fallback"),
    ("${TELEGRAM_HOME_CHANNEL}", ""),
    ("${OLLAMA_API_KEY}", ""),
    ("${AGORA_PORT:-default-ignored-for-a-bare-name}", ""),
    ("no reference $NOUS_API_KEY", "no reference $NOUS_API_KEY"),
])
def test_references_between_allowlisted_names_still_resolve(tmp_path, monkeypatch, value, expected):
    _isolate_sources(tmp_path, monkeypatch)
    for name in DOTENV_ALLOWLIST:
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        "NOUS_API_KEY=listed\nAGORA_PORT\n"
        f"OPENROUTER_API_KEY={value}\n"
        "OLLAMA_API_KEY=defined-after-its-reference\n"
    )

    Settings.from_env()

    assert os.environ["OPENROUTER_API_KEY"] == expected


def test_the_loader_uses_only_the_public_dotenv_interface():
    """``dotenv.main.resolve_variables`` was a private import that a version bump could move."""
    source = (ROOT / "agora" / "config.py").read_text(encoding="utf-8")
    assert "dotenv.main" not in source and "dotenv.variables" not in source
