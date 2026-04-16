import os
from typing import List, Optional
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class ProxyConfig:
    host: str
    port: str
    username: Optional[str] = None
    password: Optional[str] = None

    @property
    def proxies_dict(self) -> dict:
        """Return proxies dict in requests format"""
        if self.username and self.password:
            proxy_url = f"socks5://{self.username}:{self.password}@{self.host}:{self.port}"
        else:
            proxy_url = f"socks5://{self.host}:{self.port}"
        
        return {
            "http": proxy_url,
            "https": proxy_url
        }

    @property
    def identifier(self) -> str:
        return f"{self.host}:{self.port}"


class ConfigManager:
    def __init__(self):
        self.proxy_enabled = os.getenv("PROXY_ENABLED", "true").lower() == "true"
        self.proxy_list_raw = os.getenv("PROXY_LIST", "")
        self.rotation_strategy = os.getenv("PROXY_ROTATION", "random")
        self.timeout = int(os.getenv("PROXY_TIMEOUT", "15"))
        self.max_workers = int(os.getenv("MAX_HEALTH_CHECK_WORKERS", "10"))

    def get_proxies(self) -> List[ProxyConfig]:
        """Parse PROXY_LIST env var into ProxyConfig objects.
        
        Format: host:port:user:pass;host2:port2;host3:port3:user3:pass3
        """
        if not self.proxy_enabled or not self.proxy_list_raw.strip():
            return []

        proxies = []
        for entry in self.proxy_list_raw.split(";"):
            entry = entry.strip()
            if not entry:
                continue

            parts = entry.split(":")
            if len(parts) == 2:
                # host:port
                proxies.append(ProxyConfig(host=parts[0], port=parts[1]))
            elif len(parts) == 4:
                # host:port:user:pass
                proxies.append(ProxyConfig(
                    host=parts[0], port=parts[1],
                    username=parts[2], password=parts[3]
                ))
            else:
                print(f"⚠ Invalid proxy format, skipping: {entry}")

        return proxies
