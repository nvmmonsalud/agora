"""Explicit application settings; importing this module reads no credentials."""
import os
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
        if min(self.call_timeout, self.session_timeout, self.heartbeat_interval) <= 0:
            raise ValueError('Agora timeouts and heartbeat interval must be positive')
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
        """Load the optional dotenv files and environment at launch/startup only.

        Nearest file wins. The repo's own ``.env`` is loaded first and the operator's
        shared Hermes credential store is a fallback, so an app that needs two provider
        keys does not drag every unrelated credential on the machine into its address
        space. ``load_dotenv`` defaults to ``override=False``, so a real environment
        variable outranks both files — which is what makes CI and one-off ``export``s
        keep working, and why this probe-free ordering needs no extra code.
        """
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parents[1] / '.env')
        load_dotenv(Path.home() / '.hermes' / '.env')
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
