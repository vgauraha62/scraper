# Thinker

Web scraper with SOCKS5 proxy support.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure proxy in `scraper/.env`:
```bash
PROXY_ENABLED=true
PROXY_LIST=host:port:user:pass
PROXY_ROTATION=random
```

## Usage

```bash
python scraper/scraper.py
```

## Docker

```bash
cd scraper && docker-compose up --build
```