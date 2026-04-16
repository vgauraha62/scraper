#!/usr/bin/env python3
import sys
import argparse
import requests
def test_socks5(proxy_url, test_url="https://google.com", verify_ssl=True):
    try:
        proxies = {
            "http": proxy_url,
            "https": proxy_url,
        }
        resp = requests.get(test_url, proxies=proxies, timeout=10, verify=verify_ssl)
        print(f"Status: {resp.status_code}")
        print(f"Response: {resp.json()}")
        return True
    except Exception as e:
        print(f"Error: {e}")
        return False
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test SOCKS5 proxy")
    parser.add_argument("--proxy", "-p", required=True, help="SOCKS5 proxy URL (e.g., socks5://user:pass@host:port)")
    parser.add_argument("--url", "-u", default="https://httpbin.org/ip", help="Test URL")
    args = parser.parse_args()
    success = test_socks5(args.proxy, args.url, verify_ssl=False)
    sys.exit(0 if success else 1)