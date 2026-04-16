# Product Requirements Document (PRD)

## Scalable Proxy-Enabled Scraper Service (v2.0)

---

## Document Information

| Field                 | Value                                                                                                                                                             |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Project Name**      | Scalable Proxy Scraper API                                                                                                                                        |
| **Version**           | 2.0                                                                                                                                                               |
| **Date**              | 2026-04-16                                                                                                                                                        |
| **Status**            | Ready for Development                                                                                                                                             |
| **Changes from v1.0** | Migrated from standalone script to **FastAPI Service**; Added parallel proxy health checks; Fixed Docker security context; Implemented non-blocking architecture. |

---

## 1. Executive Summary

### 1.1 Purpose

Develop a production-ready, containerized Python microservice capable of performing web scraping tasks via a REST API. The service must route traffic through a managed pool of SOCKS5 proxies, handle rotation/failover transparently, and run as a non-root user for security.

### 1.2 Key Improvements (v2.0)

- **Service Architecture:** Transitioned from a run-once script to a **FastAPI** application to support health checks and on-demand scraping.
- **Performance:** Implemented **Parallel Health Checks** using `ThreadPoolExecutor` to prevent startup bottlenecks.
- **Security:** Enforced **Non-Root User** execution within Docker and removed credential leakage risks.
- **Robustness:** Fixed response handling to avoid library monkey-patching and integrated actual HTML parsing logic.

### 1.3 Success Metrics

- API startup time < 5 seconds (regardless of proxy pool size).
- 100% of requests honor proxy configuration.
- Zero vulnerabilities related to running as root.
- Scraper returns structured JSON data, not raw HTML.

---

## 2. Technical Requirements

### 2.1 Core Dependencies

```txt
# requirements.txt
fastapi>=0.109.0
uvicorn[standard]>=0.27.0
requests>=2.31.0
PySocks>=1.7.1
beautifulsoup4>=4.12.0
python-dotenv>=1.0.0
```

### 2.2 Environment Variables

| Variable                   | Required | Default  | Description                                     |
| -------------------------- | -------- | -------- | ----------------------------------------------- |
| `PROXY_ENABLED`            | No       | `true`   | Master toggle                                   |
| `PROXY_LIST`               | No       | None     | Semicolon-separated list: `host:port:user:pass` |
| `PROXY_ROTATION`           | No       | `random` | Strategy: `random`, `round_robin`               |
| `PROXY_TIMEOUT`            | No       | `15`     | Request timeout in seconds                      |
| `MAX_HEALTH_CHECK_WORKERS` | No       | `10`     | Parallel threads for proxy validation           |

---

## 3. Architecture

### 3.1 Component Structure

```
scraper_service/
├── app/
│   ├── __init__.py
│   ├── main.py             # FastAPI app entry point & lifecycle
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py       # Endpoint definitions (/scrape, /health)
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py       # Env var management
│   │   ├── client.py       # HTTP Session wrapper
│   │   ├── rotator.py      # Proxy rotation & parallel health checks
│   │   └── parser.py       # BeautifulSoup logic
│   └── models.py           # Pydantic models (Request/Response)
├── Dockerfile
├── docker-compose.yml
└── .env
```

### 3.2 Data Flow

```
[Client] -> [FastAPI Endpoint] -> [Scraper Logic] -> [Proxy Rotator] -> [Proxy Client] -> [Target]
                                     ↓                      ↓
                               [BS4 Parser]          [SOCKS5 Pool]
```

---

## 4. Implementation Steps

### Phase 1: Secure Docker Configuration (Day 1)

#### Step 1.1: Dockerfile (v2.0)

_Improvements: Runs as non-root user `appuser`, optimizes layer caching, exposes port 8000._

```dockerfile
FROM python:3.12-slim

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN groupadd -g 1000 appuser && \
    useradd -r -u 1000 -g appuser appuser

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency definitions
COPY requirements.txt .

# Install python dependencies into a virtual environment
RUN uv venv /opt/venv && \
    . /opt/venv/bin/activate && \
    uv pip install --no-cache -r requirements.txt

# Copy application code with correct ownership
COPY --chown=appuser:appuser app/ ./app/

# Switch to non-root user
USER appuser

# Set environment variables
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# Expose API port
EXPOSE 8000

# Healthcheck hits the actual API
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')" || exit 1

# Run the API server
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Phase 2: Core Logic & Fixes (Day 2)

#### Step 2.1: Parallel Proxy Health Check (Rotator)

_Fix: Replaces sequential checks with ThreadPoolExecutor to prevent blocking startup on large proxy lists._

```python
# app/core/rotator.py
import random
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional
from .client import ProxyClient
from .config import ProxyConfig

logger = logging.getLogger(__name__)

class ProxyRotator:
    def __init__(self, proxies: List[ProxyConfig], client: ProxyClient, max_workers: int = 10):
        self.all_proxies = proxies
        self.client = client
        self.healthy_proxies: List[ProxyConfig] = []
        self.max_workers = max_workers
        self.rotation_mode = 'random' # or round_robin
        self._current_index = 0

    def initialize_health_check(self, test_url: str = "http://httpbin.org/ip"):
        """Run health checks in parallel."""
        if not self.all_proxies:
            logger.warning("No proxies configured.")
            return

        logger.info(f"Starting parallel health check for {len(self.all_proxies)} proxies...")

        def check_single_proxy(proxy: ProxyConfig) -> Optional[ProxyConfig]:
            try:
                self.client.set_proxy(proxy)
                resp = self.client.get(test_url, timeout=5)
                if resp.status_code == 200:
                    return proxy
            except Exception as e:
                logger.debug(f"Proxy {proxy.host} failed: {e}")
            return None

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_proxy = {executor.submit(check_single_proxy, p): p for p in self.all_proxies}

            # Collect results as they complete
            for future in as_completed(future_to_proxy):
                result = future.result()
                if result:
                    self.healthy_proxies.append(result)

        logger.info(f"Health check complete. {len(self.healthy_proxies)}/{len(self.all_proxies)} proxies are healthy.")
        if not self.healthy_proxies:
            raise RuntimeError("No healthy proxies available. Service cannot start.")

    def get_proxy(self) -> Optional[ProxyConfig]:
        """Get next proxy based on strategy."""
        if not self.healthy_proxies:
            return None

        if self.rotation_mode == 'random':
            return random.choice(self.healthy_proxies)
        else:
            # Round Robin
            proxy = self.healthy_proxies[self._current_index % len(self.healthy_proxies)]
            self._current_index += 1
            return proxy
```

#### Step 2.2: Robust Client (No Monkey Patching)

_Fix: Removed `response.elapsed_ms` assignment. Returns a tuple/dict to avoid mutating standard library objects._

```python
# app/core/client.py
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Tuple, Optional, Dict
import time
from .config import ProxyConfig

class ProxyClient:
    def __init__(self, timeout: int = 15, retry_count: int = 3):
        self.timeout = timeout
        self.session = requests.Session()
        self._setup_retry(retry_count)

    def _setup_retry(self, retry_count: int):
        retry = Retry(
            total=retry_count,
            backoff_factor=1,
            status_forcelist=[408, 429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=50, pool_maxsize=50)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def set_proxy(self, proxy: Optional[ProxyConfig]):
        if proxy:
            self.session.proxies = proxy.proxies_dict
        else:
            self.session.proxies = {}

    def fetch(self, url: str) -> Tuple[requests.Response, float]:
        """
        Fetches URL. Returns (response, elapsed_time_ms).
        Fixes the monkey-patching issue from v1.0.
        """
        start = time.time()
        try:
            resp = self.session.get(url, timeout=self.timeout)
            elapsed_ms = (time.time() - start) * 1000
            return resp, elapsed_ms
        except Exception as e:
            # Re-raise to be handled by the API layer
            raise e
```

#### Step 2.3: Actual Parser Implementation

_Fix: Added BeautifulSoup logic to parse data, not just return HTML._

```python
# app/core/parser.py
from bs4 import BeautifulSoup
from typing import Dict, Any

def parse_html(html_content: str, url: str) -> Dict[str, Any]:
    """Extract meaningful data from raw HTML."""
    soup = BeautifulSoup(html_content, "html.parser")

    # Generic extraction logic (customizable per target)
    data = {
        "url": url,
        "title": soup.title.string if soup.title else "No Title",
        "links_count": len(soup.find_all("a")),
        "images_count": len(soup.find_all("img")),
        "status": "parsed"
    }

    # Example: Extract meta description
    meta_desc = soup.find("meta", attrs={"name": "description"})
    if meta_desc and meta_desc.get("content"):
        data["description"] = meta_desc.get("content")

    return data
```

### Phase 3: API Integration (Day 3)

#### Step 3.1: FastAPI Application

_Improvement: Keeps container alive, handles healthchecks, manages lifecycle._

```python
# app/main.py
import logging
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse

from app.core.config import ConfigManager
from app.core.client import ProxyClient
from app.core.rotator import ProxyRotator
from app.core.parser import parse_html
from app.models import ScrapeRequest, ScrapeResponse

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global state holder
class GlobalState:
    config: ConfigManager = None
    client: ProxyClient = None
    rotator: ProxyRotator = None

state = GlobalState()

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
            max_workers=int(state.config.max_workers)
        )
        # Run parallel health check
        state.rotator.initialize_health_check()
    else:
        logger.warning("Running without proxy.")

    yield
    # Shutdown
    logger.info("Shutting down...")
    if state.client:
        state.client.session.close()

app = FastAPI(title="Proxy Scraper Service", lifespan=lifespan)

@app.get("/health")
def health_check():
    """Health check endpoint for Docker/Orchestrator."""
    return {
        "status": "healthy",
        "proxies_active": len(state.rotator.healthy_proxies) if state.rotator else 0
    }

@app.post("/scrape", response_model=ScrapeResponse)
def scrape_endpoint(request: ScrapeRequest):
    """Main scraping endpoint."""
    if not state.client:
        raise HTTPException(status_code=503, detail="Service not initialized")

    proxy = None
    if state.rotator:
        proxy = state.rotator.get_proxy()
        state.client.set_proxy(proxy)
    else:
        state.client.set_proxy(None)

    try:
        response, elapsed_ms = state.client.fetch(request.url)

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Target returned status {response.status_code}"
            )

        # Parse the content
        parsed_data = parse_html(response.text, request.url)

        return ScrapeResponse(
            success=True,
            data=parsed_data,
            proxy_used=f"{proxy.host}:{proxy.port}" if proxy else "None",
            elapsed_ms=elapsed_ms
        )

    except Exception as e:
        logger.error(f"Scraping failed: {e}")
        # If proxy failed, mark bad? (Optional logic here)
        if state.rotator and proxy:
            state.rotator.healthy_proxies.remove(proxy)
            logger.warning(f"Removed failed proxy: {proxy.host}")

        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

#### Step 3.2: Pydantic Models

```python
# app/models.py
from pydantic import BaseModel, HttpUrl
from typing import Optional, Dict, Any

class ScrapeRequest(BaseModel):
    url: HttpUrl
    wait: Optional[int] = 0  # future use

class ScrapeResponse(BaseModel):
    success: bool
    data: Dict[str, Any]
    proxy_used: Optional[str]
    elapsed_ms: float
```

### Phase 4: Deployment & Operations

#### Step 4.1: Docker Compose

```yaml
version: "3.8"

services:
  scraper-api:
    build: .
    container_name: proxy-scraper-v2
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      - PROXY_ENABLED=true
      # Example format: host:port:user:pass;host2:port2:user2:pass2
      - PROXY_LIST=${PROXY_LIST}
      - MAX_HEALTH_CHECK_WORKERS=20
    volumes:
      - ./logs:/app/logs
    networks:
      - scraper-net

networks:
  scraper-net:
    driver: bridge
```

#### Step 4.2: Usage Examples

**Start the service:**

```bash
docker-compose up -d
```

**Check Health:**

```bash
curl http://localhost:8000/health
# Response: {"status":"healthy","proxies_active":5}
```

**Scrape a URL (via API):**

```bash
curl -X POST "http://localhost:8000/scrape" \
     -H "Content-Type: application/json" \
     -d '{"url": "https://books.toscrape.com/"}'
```

---

## 5. Testing & Validation

### 5.1 Load Testing

Since the API is now non-blocking, we can send concurrent requests.

```bash
# Install apache bench
sudo apt-get install apache2-utils

# Send 100 concurrent requests
ab -n 100 -c 10 -p scrape_payload.json -T application/json http://localhost:8000/scrape
```

### 5.2 Validation Checklist

- [ ] Container runs as user `appuser` (verify with `ps aux` inside container).
- [ ] Startup completes in < 10s even with 50 proxies.
- [ ] `/health` returns `200 OK`.
- [ ] `POST /scrape` returns JSON with parsed fields (`title`, `links_count`), not raw HTML.
- [ ] If a proxy dies mid-scrape, the next request uses a different proxy.

---

## 6. Security & Compliance

1.  **Non-Root Execution:** Enforced via `USER appuser` in Dockerfile. Prevents privilege escalation vulnerabilities.
2.  **Input Validation:** FastAPI `HttpUrl` ensures only valid URLs are scraped.
3.  **Secrets Management:** Proxy credentials are passed strictly via Environment Variables (`PROXY_LIST`), never committed to code.

---

## 7. Migration Guide (v1 -> v2)

1.  **Codebase:** Delete old `main.py` and `scraper/` folder. Adopt new `app/` structure.
2.  **Docker:** Rebuild image (`docker-compose build --no-cache`).
3.  **Invocation:**
    - _Old:_ Run script, it exits.
    - _New:_ Run service, it stays alive. Trigger jobs via HTTP POST.
