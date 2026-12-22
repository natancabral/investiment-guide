"""Cliente HTTP compartilhado, com User-Agent genérico e novas tentativas."""

from __future__ import annotations

import ssl
import time

import httpx

UA = "investiment-guide/0.1 (personal research)"


def get(url: str, *, params: dict | None = None, headers: dict | None = None, timeout: float = 30,
        retries: int = 3, verify: bool | ssl.SSLContext = True) -> httpx.Response:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = httpx.get(url, params=params, headers={"User-Agent": UA, **(headers or {})}, timeout=timeout,
                          follow_redirects=True, verify=verify)
            if r.status_code == 429 or r.status_code >= 500:
                raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
            r.raise_for_status()
            return r
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"falha ao buscar {url}: {last}")
