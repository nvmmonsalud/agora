"""Agora ASGI entry point and loopback-only development launcher."""
from agora.application import create_app
from agora.config import Settings
from agora.ui import HTML, PAGE_CSS, SESSIONS_HTML, STATS_HTML

# Safe for `uvicorn app:app`: resources are created by the application lifespan.
app = create_app()


if __name__ == '__main__':
    import uvicorn
    settings = Settings.from_env()
    uvicorn.run(create_app(settings=settings), host='127.0.0.1', port=settings.port, access_log=False)
