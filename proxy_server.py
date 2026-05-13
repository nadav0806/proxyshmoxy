import asyncio
import json
import random
import httpx
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Any

PROXIES_FILE = Path(__file__).parent / "proxies.json"
HEALTH_CHECK_URL = "https://httpbin.org/ip"
HEALTH_CHECK_INTERVAL = 60   # seconds between health check rounds
HEALTH_CHECK_TIMEOUT = 10    # seconds before a proxy is considered dead

# country -> set of healthy proxy URLs
healthy_proxies: dict[str, set[str]] = {}


def load_proxies() -> dict[str, list[str]]:
    with open(PROXIES_FILE) as f:
        return json.load(f)


async def check_proxy(proxy_url: str) -> bool:
    try:
        async with httpx.AsyncClient(proxy=proxy_url, timeout=HEALTH_CHECK_TIMEOUT) as client:
            response = await client.get(HEALTH_CHECK_URL)
            return response.status_code == 200
    except Exception:
        return False


async def health_check_loop():
    while True:
        proxies = load_proxies()
        for country, proxy_list in proxies.items():
            results = await asyncio.gather(*[check_proxy(p) for p in proxy_list])
            healthy_proxies[country] = {p for p, ok in zip(proxy_list, results) if ok}
        await asyncio.sleep(HEALTH_CHECK_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Run one immediate health check before accepting traffic, then keep looping
    proxies = load_proxies()
    for country, proxy_list in proxies.items():
        results = await asyncio.gather(*[check_proxy(p) for p in proxy_list])
        healthy_proxies[country] = {p for p, ok in zip(proxy_list, results) if ok}

    task = asyncio.create_task(health_check_loop())
    yield
    task.cancel()


app = FastAPI(title="Country Proxy Gateway", lifespan=lifespan)


class ProxyRequest(BaseModel):
    method: str          # GET, POST, PUT, DELETE, etc.
    url: str             # Target URL to fetch
    country: str         # ISO 3166-1 alpha-2 country code (e.g. "US", "DE")
    data: Any = None     # Request body (JSON-serializable)
    headers: dict[str, str] = {}


@app.post("/request")
async def proxy_request(req: ProxyRequest):
    country = req.country.upper()

    if country not in load_proxies():
        raise HTTPException(status_code=404, detail=f"No proxy configured for country '{country}'")

    available = healthy_proxies.get(country, set())
    if not available:
        raise HTTPException(status_code=503, detail=f"No healthy proxy available for country '{country}'")

    proxy_url = random.choice(list(available))

    method = req.method.upper()
    allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
    if method not in allowed_methods:
        raise HTTPException(status_code=400, detail=f"Unsupported HTTP method '{method}'")

    try:
        async with httpx.AsyncClient(proxy=proxy_url, timeout=30.0) as client:
            response = await client.request(
                method=method,
                url=req.url,
                json=req.data if req.data is not None else None,
                headers=req.headers,
            )
    except httpx.ProxyError as e:
        raise HTTPException(status_code=502, detail=f"Proxy for country '{country}' is unavailable: {e}")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail=f"Request timed out through proxy for country '{country}'")
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Request error: {e}")

    try:
        body = response.json()
    except Exception:
        body = response.text

    return {
        "status_code": response.status_code,
        "headers": dict(response.headers),
        "body": body,
    }


@app.get("/countries")
def list_countries():
    """List all countries that have a configured proxy."""
    return {"countries": list(load_proxies().keys())}


@app.get("/health")
def health_status():
    """Show healthy proxy count per country."""
    return {
        country: {"healthy": len(proxies), "urls": list(proxies)}
        for country, proxies in healthy_proxies.items()
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
