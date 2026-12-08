"""Application composition and lifecycle, with no import-time external effects."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from agora.browser import install_browser
from agora.diagnostics import SafeErrorsMiddleware
from agora.config import Settings
from agora.routes import register_routes
from agora.records import register_record_routes
from agora.security import configure_local_security
from agora.service import Runtime
from agora.storage import Store
from agora.worksheet import register_worksheet_routes


def create_app(*, runtime=None, settings=None):
    """Create an ASGI application; initialize resources only inside its lifespan.

    Pass a Runtime with a fake client and temporary Store for offline tests.
    With no arguments, environment configuration is deferred until startup.
    """
    deferred = runtime is None and settings is None
    runtime = runtime or Runtime(settings or Settings())

    @asynccontextmanager
    async def lifespan(api):
        if deferred:
            configured = Settings.from_env()
            runtime.configure(configured)
            runtime.store = Store(configured.db_path)
            # The middleware reads the allowed hosts from application state.
            api.state.local_port = configured.port
        try:
            await runtime.startup()
            yield
        finally:
            await runtime.shutdown()

    api = FastAPI(title='Agora — Council', docs_url=None,
                  redoc_url=None, openapi_url=None, lifespan=lifespan)
    api.state.runtime = runtime
    runtime.app = api
    configure_local_security(api, runtime.settings.port)
    register_routes(api, runtime)
    register_record_routes(api, runtime)
    register_worksheet_routes(api, runtime)
    api.add_middleware(SafeErrorsMiddleware)
    install_browser(api)
    return api
