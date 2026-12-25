"""Explicit application settings; importing this module reads no credentials."""
import math
import os
import re
from dataclasses import dataclass, field, replace
from pathlib import Path


@dataclass(frozen=True)
class Provider:
    """One OpenAI-compatible endpoint the council may call."""

    name: str
    base_url: str
    api_key_env: str
    api_key: str | None = field(default=None, repr=False)


# Endpoints the roster resolves against. Keys are read once, at explicit startup, from
# the configured environment; importing this module or constructing Settings() never
# reads a credential.
PROVIDERS = (
    Provider("nous", "https://inference-api.nousresearch.com/v1", "NOUS_API_KEY"),
    Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
)

# The only names the dotenv files may put into the process environment. The operator's
# shared Hermes store holds dozens of unrelated credentials; a key read added to
# ``from_env`` or ``notify.py`` without a line here is a visible omission, not a silent
# widening of what startup imports.
DOTENV_ALLOWLIST = (
    "OLLAMA_API_KEY",
    "OLLAMA_BASE_URL",
    "AGORA_DB_PATH",
    "AGORA_PORT",
    "AGORA_CALL_TIMEOUT",
    "AGORA_SESSION_TIMEOUT",
    "AGORA_HEARTBEAT_INTERVAL",
    "AGORA_MAX_ACTIVE",
    "AGORA_MAX_QUEUED",
    "AGORA_TELEGRAM_ENABLED",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_HOME_CHANNEL",
) + tuple(provider.api_key_env for provider in PROVIDERS)


# The reference syntax python-dotenv expands: ${NAME} and ${NAME:-default}.
_REFERENCE = re.compile(r"\$\{(?P<name>[^}:]*)(?::-(?P<default>[^}]*))?\}")


class DotenvReferenceError(ValueError):
    """A dotenv value refers to a name the dotenv files may not read."""


def _allowlisted_values(entries, source):
    """Resolve one parsed dotenv file to the allowlisted values it would actually supply.

    The allowlist used to filter names only. A reference was expanded against the whole
    process environment and every line of the file, so ``ALLOWED=${ANYTHING}`` carried an
    unrelated credential in under an allowlisted name. References now see allowlisted names
    and nothing else: the environment first, which already holds whatever a nearer source
    supplied, then earlier lines of this file.

    Lines for other names are never resolved, so the shared store may refer to itself
    freely. A line whose name is already set is skipped as well: its value is not used, so
    it cannot refuse a startup.
    """
    resolved = {}
    for name, value in entries:
        if name not in DOTENV_ALLOWLIST or name in os.environ:
            continue
        if value is not None:
            def expand(match, setting=name):
                target = match["name"]
                if target not in DOTENV_ALLOWLIST:
                    # Names only: the point is that the value must not travel, here either.
                    raise DotenvReferenceError(
                        f"{source} sets {setting} from ${{{target}}}, which is not a name "
                        "Agora reads from dotenv files. Write the value out, or export "
                        f"{setting} in the environment."
                    )
                if target in os.environ:
                    return os.environ[target]
                found = resolved.get(target, match["default"])
                return found if found is not None else ""

            value = _REFERENCE.sub(expand, value)
        resolved[name] = value
    return resolved


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=lambda: Path(__file__).resolve().parents[1] / 'agora.db')
    api_key: str | None = field(default=None, repr=False)
    base_url: str = 'https://ollama.com/v1'
    providers: tuple = PROVIDERS
    port: int = 8765
    call_timeout: float = 300.0
    session_timeout: float = 900.0
    heartbeat_interval: float = 10.0
    max_active: int = 2
    max_queued: int = 4

    def __post_init__(self):
        durations = (self.call_timeout, self.session_timeout, self.heartbeat_interval)
        # inf and nan compare as "not <= 0": a deadline of either is no deadline at all.
        if not all(math.isfinite(value) and value > 0 for value in durations):
            raise ValueError('Agora timeouts and heartbeat interval must be positive and finite')
        if not 1 <= self.port <= 65535:
            raise ValueError('Agora port must be between 1 and 65535')
        if self.max_active < 1 or self.max_queued < 0:
            raise ValueError('Invalid scheduler capacity')
        names = [p.name for p in self.providers]
        if len(names) != len(set(names)):
            raise ValueError('Duplicate provider name in settings')
        for provider in self.providers:
            if not provider.base_url.startswith('https://'):
                raise ValueError(f'Provider {provider.name} must use an https endpoint')

    def provider(self, name: str):
        """Return the configured endpoint for ``name``, or None when absent."""
        for provider in self.providers:
            if provider.name == name:
                return provider
        return None

    def provider_for(self, name: str):
        """Return ``name``'s endpoint with its key resolved from the environment."""
        provider = self.provider(name)
        if provider is None:
            return None
        if provider.api_key is not None:
            return provider
        return replace(provider, api_key=os.getenv(provider.api_key_env))

    @classmethod
    def from_env(cls):
        """Load the allowlisted dotenv names and the environment at launch/startup only.

        Only :data:`DOTENV_ALLOWLIST` enters the process environment: the operator's shared
        Hermes store holds dozens of unrelated credentials, and an app that needs two provider
        keys must not drag the rest into its address space. The repository's own ``.env`` is
        read first and the shared store is a fallback, and neither overwrites a name the real
        environment already set — so an ``export`` outranks both files, a nearer file still
        wins over the farther one, and an explicitly empty value counts as set.

        A value may refer to another allowlisted name as ``${NAME}`` and gets the value that
        name itself resolved to. A reference to any other name raises
        :class:`DotenvReferenceError` before anything from that file is imported.
        """
        # Match python-dotenv 1.2.3's disable switch before opening either source.
        # This preserves its case-insensitive truthy vocabulary without routing
        # dotenv file values through the process environment when loading is off.
        dotenv_disabled = os.environ.get("PYTHON_DOTENV_DISABLED", "").casefold() in {
            "1", "true", "t", "yes", "y",
        }
        if not dotenv_disabled:
            from dotenv import dotenv_values

            for label, source in (
                ("The repository .env", Path(__file__).resolve().parents[1] / '.env'),
                ("~/.hermes/.env", Path.home() / '.hermes' / '.env'),
            ):
                # Expand ${NAME} only after parsing: dotenv_values would prefer this
                # file's own value even when a higher-precedence source already won.
                raw = dotenv_values(source, interpolate=False)
                # The whole file is resolved before any of it is imported, so a refused
                # reference leaves the environment as it found it.
                for name, value in _allowlisted_values(raw.items(), label).items():
                    if value is not None:
                        os.environ[name] = value
        default = cls()
        return cls(db_path=Path(os.getenv('AGORA_DB_PATH') or default.db_path),
                   api_key=os.getenv('OLLAMA_API_KEY'),
                   base_url=os.getenv('OLLAMA_BASE_URL', 'https://ollama.com/v1'),
                   providers=PROVIDERS,
                   port=int(os.getenv('AGORA_PORT', '8765')),
                   call_timeout=float(os.getenv('AGORA_CALL_TIMEOUT', '300')),
                   session_timeout=float(os.getenv('AGORA_SESSION_TIMEOUT', '900')),
                   heartbeat_interval=float(os.getenv('AGORA_HEARTBEAT_INTERVAL', '10')),
                   max_active=int(os.getenv('AGORA_MAX_ACTIVE', '2')),
                   max_queued=int(os.getenv('AGORA_MAX_QUEUED', '4')))
