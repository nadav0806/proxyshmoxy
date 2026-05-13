import json
import random
import httpx
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Any

app = FastAPI(title="Country Proxy Gateway")

PROXIES_FILE = Path(__file__).parent / "proxies.json"


def load_proxies() -> dict[str, list[str]]:
    with open(PROXIES_FILE) as f:
        return json.load(f)


class ProxyRequest(BaseModel):
    method: str          # GET, POST, PUT, DELETE, etc.
    url: str             # Target URL to fetch
    country: str         # ISO 3166-1 alpha-2 country code (e.g. "US", "DE")
    data: Any = None     # Request body (JSON-serializable)
    headers: dict[str, str] = {}


@app.post("/request")
async def proxy_request(req: ProxyRequest):
    proxies = load_proxies()

    country = req.country.upper()
    proxy_list = proxies.get(country)

    if not proxy_list:
        raise HTTPException(
            status_code=404,
            detail=f"No proxy configured for country '{country}'",
        )

    proxy_url = random.choice(proxy_list)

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
        raise HTTPException(
            status_code=502,
            detail=f"Proxy for country '{country}' is unavailable: {e}",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail=f"Request timed out through proxy for country '{country}'",
        )
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Request error: {e}")

    # Try to return JSON body, fall back to plain text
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
