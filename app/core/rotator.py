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
        self.rotation_mode = "random"
        self._current_index = 0

    def initialize_health_check(self, test_url: str = "http://httpbin.org/ip"):
        """Run health checks in parallel using ThreadPoolExecutor."""
        if not self.all_proxies:
            logger.warning("No proxies configured.")
            return

        logger.info(f"Starting parallel health check for {len(self.all_proxies)} proxies...")

        def check_single_proxy(proxy: ProxyConfig) -> Optional[ProxyConfig]:
            try:
                temp_client = ProxyClient(timeout=5)
                temp_client.set_proxy(proxy)
                resp = temp_client.get(test_url, timeout=5)
                temp_client.close()
                if resp.status_code == 200:
                    return proxy
            except Exception as e:
                logger.debug(f"Proxy {proxy.identifier} failed: {e}")
            return None

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_proxy = {
                executor.submit(check_single_proxy, p): p for p in self.all_proxies
            }

            for future in as_completed(future_to_proxy):
                result = future.result()
                if result:
                    self.healthy_proxies.append(result)

        logger.info(
            f"Health check complete. "
            f"{len(self.healthy_proxies)}/{len(self.all_proxies)} proxies are healthy."
        )

    def get_proxy(self) -> Optional[ProxyConfig]:
        """Get next proxy based on rotation strategy."""
        if not self.healthy_proxies:
            return None

        if self.rotation_mode == "random":
            return random.choice(self.healthy_proxies)
        else:
            # Round Robin
            proxy = self.healthy_proxies[self._current_index % len(self.healthy_proxies)]
            self._current_index += 1
            return proxy

    def remove_proxy(self, proxy: ProxyConfig):
        """Remove a failed proxy from the healthy pool."""
        if proxy in self.healthy_proxies:
            self.healthy_proxies.remove(proxy)
            logger.warning(f"Removed failed proxy: {proxy.identifier}")
