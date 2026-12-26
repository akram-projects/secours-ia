"""Per-provider HTTP connections. No shared credentials or process-wide clients."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx


class HttpAdapter:
    def __init__(self, timeout: float, transport: httpx.AsyncBaseTransport | None) -> None:
        self._timeout = timeout
        self._transport = transport
        self._pool: httpx.AsyncClient | None = None

    def _new_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=self._timeout,
            trust_env=False,
            follow_redirects=False,
        )

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """Reuse connections between requests for the lifetime of a running app."""
        async with self._new_client() as pool:
            self._pool = pool
            try:
                yield
            finally:
                self._pool = None

    @asynccontextmanager
    async def client(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._pool is not None:
            yield self._pool
        else:
            # Standalone adapter calls, e.g. the offline tests and evaluation script.
            async with self._new_client() as client:
                yield client
