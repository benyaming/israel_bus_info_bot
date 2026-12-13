"""Every call to the transport API carries X-API-Key when TRANSPORT_API_KEY is set, and none when it is not."""
import asyncio
import os

import httpx
import pytest

# bus_bot.config builds Env() at import; give it the required fields.
for _key in ('TOKEN', 'DB_NAME', 'DB_COLLECTION_NAME', 'API_URL', 'MAPBOX_TOKEN'):
    os.environ.setdefault(_key, 'test')

from bus_bot.clients.bus_api import client  # noqa: E402
from bus_bot.clients.bus_api.exceptions import StationNonExistsError  # noqa: E402
from bus_bot.config import env  # noqa: E402

CALLS = [
    lambda s: client._get_lines_for_stop(1, s),
    lambda s: client.find_near_stops(32.0, 34.8, s),
    lambda s: client.get_stop_by_code(1, s),
    lambda s: client.get_stop_by_id(1, s),
    lambda s: client.get_stop_by_parent_id(1, s),
]


def _run(call, api_key, monkeypatch) -> httpx.Request:
    monkeypatch.setattr(env, 'API_URL', 'http://api.test')
    monkeypatch.setattr(env, 'TRANSPORT_API_KEY', api_key)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(422, json={'detail': {'code': 1}})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
            with pytest.raises(StationNonExistsError):
                await call(session)

    asyncio.run(go())
    assert len(seen) == 1
    return seen[0]


@pytest.mark.parametrize('call', CALLS)
def test_key_sent_when_set(call, monkeypatch):
    request = _run(call, 'k' * 43, monkeypatch)
    assert request.headers['x-api-key'] == 'k' * 43
    assert 'k' * 43 not in str(request.url)


@pytest.mark.parametrize('api_key', [None, ''])
@pytest.mark.parametrize('call', CALLS)
def test_no_header_without_key(call, api_key, monkeypatch):
    request = _run(call, api_key, monkeypatch)
    assert 'x-api-key' not in request.headers
