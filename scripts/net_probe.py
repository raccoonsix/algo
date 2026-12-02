"""Manual connectivity probe for the exchange (T-2.11 helper).

Not a test. Run it to check whether a given network/VPN can reach Bitget's
public endpoints, independent of the test suite:

    python scripts/net_probe.py

It prints DNS resolution, a plain HTTPS GET to the server-time endpoint, and a
one-candle klines call. Exit code 0 if reachable, 1 otherwise. No secrets used.
"""

from __future__ import annotations

import socket
import sys

import httpx

BASE = "https://api.bitget.com"
TIME_PATH = "/api/v2/public/time"
CANDLES_PATH = "/api/v2/spot/market/candles"


def _dns(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        ips = sorted({i[4][0] for i in infos})
        print(f"[dns]   {host} -> {', '.join(ips)}")
        for ip in ips:
            if ip.startswith("158.140.186."):
                print("        WARNING: looks like a DNS-intercept address, not a real host.")
    except OSError as exc:
        print(f"[dns]   {host} FAILED: {exc}")


def _get(url: str, **params: object) -> bool:
    try:
        resp = httpx.get(url, params=params or None, timeout=10.0)
    except httpx.HTTPError as exc:
        print(f"[http]  {url} FAILED: {exc!r}")
        return False
    body = resp.text[:200]
    print(f"[http]  {url} -> {resp.status_code} {body}")
    return resp.status_code == 200


def main() -> int:
    print("Bitget connectivity probe")
    _dns("api.bitget.com")
    ok_time = _get(f"{BASE}{TIME_PATH}")
    ok_candles = _get(
        f"{BASE}{CANDLES_PATH}",
        symbol="SOLUSDT",
        granularity="1h",
        limit="1",
    )
    if ok_time and ok_candles:
        print("\nRESULT: reachable. You can run the network smoke test.")
        return 0
    print(
        "\nRESULT: NOT reachable. This is a network/DNS/TLS block, not an API tier "
        "issue. Try a VPN or a different network, then re-run."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
