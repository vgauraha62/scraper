import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Tuple, Optional
import time
from .config import ProxyConfig


class ProxyClient:
    def __init__(self, timeout: int = 15, retry_count: int = 3):
        self.timeout = timeout
        self.session = requests.Session()
        self._current_proxy: Optional[ProxyConfig] = None
        self._setup_retry(retry_count)

    def _setup_retry(self, retry_count: int):
        retry = Retry(
            total=retry_count,
            backoff_factor=1,
            status_forcelist=[408, 429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=50,
            pool_maxsize=50
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        # Set standard headers
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        })

    def set_proxy(self, proxy: Optional[ProxyConfig]):
        """Set proxy for the session"""
        self._current_proxy = proxy
        if proxy:
            self.session.proxies = proxy.proxies_dict
        else:
            self.session.proxies = {}

    def fetch(self, url: str) -> Tuple[requests.Response, float]:
        """
        Fetches URL. Returns (response, elapsed_time_ms).
        """
        start = time.time()
        try:
            resp = self.session.get(url, timeout=self.timeout)
            elapsed_ms = (time.time() - start) * 1000
            return resp, elapsed_ms
        except Exception as e:
            raise e

    def get(self, url: str, **kwargs) -> requests.Response:
        """Simple get wrapper for health checks"""
        return self.session.get(url, **kwargs)

    def close(self):
        """Close the session"""
        self.session.close()
