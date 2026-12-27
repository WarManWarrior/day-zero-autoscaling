"""Calls from one service to another. They all pass through HAProxy, which counts them for the autoscalers."""
import os

import httpx
from fastapi.responses import JSONResponse

_client = httpx.AsyncClient(
    base_url=os.getenv("SHOP_URL", "http://haproxy:8081"), timeout=15,
    limits=httpx.Limits(max_connections=500, max_keepalive_connections=100),
)


async def call(method, path, **params):
    """Return the response, or fail the whole request. Nothing is retried or hidden, so a shortage always shows."""
    response = await _client.request(method, path, params=params)
    response.raise_for_status()
    return response


def report_failed_calls(app):
    @app.exception_handler(httpx.HTTPError)
    async def failed(_request, error):
        # A refusal such as a wrong password goes back to the shopper as it is. Anything else means the shop couldn't cope.
        refused = isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500
        return JSONResponse({"error": f"{type(error).__name__}: {error.request.url.path}"},
                            status_code=error.response.status_code if refused else 503)
