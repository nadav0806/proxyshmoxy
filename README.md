# proxyshmoxy

A proxy gateway that routes HTTP requests through country-specific proxies. Send a request to the API with a target URL and country code, and the gateway will forward it through one of the configured proxies for that country.

## How it works

1. You send a `POST /request` with a method, target URL, and country code.
2. The server looks up the proxy list for that country in `proxies.json`.
3. It picks one at random and forwards your request through it.
4. The upstream response (status, headers, body) is returned to you.

If no proxy is configured for the requested country, or the proxy is unreachable, an error is returned.

---

## Running with Docker (recommended)

### Prerequisites
- Docker + Docker Compose installed

### Steps

```bash
# Clone the repo
git clone https://github.com/nadav0806/proxyshmoxy.git
cd proxyshmoxy

# Configure your proxies (see section below)
nano proxies.json

# Build and run
docker compose up --build -d
```

The API will be available at `http://localhost:8000`.

To stop:
```bash
docker compose down
```

---

## Running without Docker

### Prerequisites
- Python 3.12+

### Steps

```bash
pip install -r requirements.txt
python proxy_server.py
```

---

## Configuring proxies

Edit `proxies.json` to define your proxies per country (ISO 3166-1 alpha-2 codes).
Each country maps to a list of one or more proxy URLs. A random one is chosen per request.

```json
{
  "US": [
    "http://user:pass@us-proxy1.example.com:8080",
    "http://user:pass@us-proxy2.example.com:8080"
  ],
  "DE": [
    "http://user:pass@de-proxy1.example.com:8080"
  ]
}
```

Supported proxy schemes: `http://`, `https://`, `socks5://`

> **Note:** Changes to `proxies.json` take effect immediately — no restart needed.

---

## API reference

### `POST /request`

Forward an HTTP request through a country proxy.

**Request body:**

| Field | Type | Required | Description |
|---|---|---|---|
| `method` | string | yes | HTTP method (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, etc.) |
| `url` | string | yes | The target URL to fetch |
| `country` | string | yes | Country code (e.g. `"US"`, `"DE"`) |
| `data` | any | no | JSON body to send with the request |
| `headers` | object | no | Additional request headers |

**Example:**

```bash
curl -X POST http://localhost:8000/request \
  -H "Content-Type: application/json" \
  -d '{
    "method": "GET",
    "url": "https://httpbin.org/ip",
    "country": "US"
  }'
```

**Response:**

```json
{
  "status_code": 200,
  "headers": { "content-type": "application/json", "...": "..." },
  "body": { "origin": "1.2.3.4" }
}
```

---

### `GET /countries`

Returns the list of countries that have at least one proxy configured.

**Example:**

```bash
curl http://localhost:8000/countries
```

**Response:**

```json
{
  "countries": ["US", "GB", "DE", "IL"]
}
```

---

## Error responses

| Status | Reason |
|---|---|
| `400` | Unsupported HTTP method |
| `404` | No proxy configured for the requested country |
| `502` | Proxy is unreachable or returned a connection error |
| `504` | Request timed out through the proxy |
