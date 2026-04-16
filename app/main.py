import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.config import ConfigManager
from app.core.client import ProxyClient
from app.core.rotator import ProxyRotator
from app.api.routes import router
from app.state import state

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting service...")
    state.config = ConfigManager()
    state.client = ProxyClient(timeout=state.config.timeout)

    proxies = state.config.get_proxies()
    if proxies:
        state.rotator = ProxyRotator(
            proxies,
            state.client,
            max_workers=state.config.max_workers
        )
        # Run parallel health check
        state.rotator.initialize_health_check()
    else:
        logger.warning("Running without proxy.")

    yield

    # Shutdown
    logger.info("Shutting down...")
    if state.client:
        state.client.close()


app = FastAPI(title="Proxy Scraper Service", lifespan=lifespan)

# Register routes
app.include_router(router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
