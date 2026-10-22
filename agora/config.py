"""Explicit application settings; importing this module reads no credentials."""
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=lambda: Path(__file__).resolve().parents[1] / 'agora.db')
    api_key: str | None = field(default=None, repr=False)
    base_url: str = 'https://ollama.com/v1'
    port: int = 8765
    call_timeout: float = 180.0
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

    @classmethod
    def from_env(cls):
        """Load the optional dotenv and environment at launch/startup only."""
        from dotenv import load_dotenv
        load_dotenv(Path.home() / '.hermes' / '.env')
        return cls(db_path=Path(os.getenv('AGORA_DB_PATH') or cls().db_path),
                   api_key=os.getenv('OLLAMA_API_KEY'),
                   base_url=os.getenv('OLLAMA_BASE_URL', 'https://ollama.com/v1'),
                   port=int(os.getenv('AGORA_PORT', '8765')),
                   call_timeout=float(os.getenv('AGORA_CALL_TIMEOUT', '180')),
                   session_timeout=float(os.getenv('AGORA_SESSION_TIMEOUT', '900')),
                   heartbeat_interval=float(os.getenv('AGORA_HEARTBEAT_INTERVAL', '10')),
                   max_active=int(os.getenv('AGORA_MAX_ACTIVE', '2')),
                   max_queued=int(os.getenv('AGORA_MAX_QUEUED', '4')))
