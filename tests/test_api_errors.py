"""Any error response from the transport API becomes a BotError, whatever the body looks like."""
import asyncio
import os

import httpx
import pytest

# bus_bot.config builds Env() at import; give it the required fields.
for _key in ('TOKEN', 'DB_NAME', 'DB_COLLECTION_NAME', 'API_URL', 'MAPBOX_TOKEN'):
    os.environ.setdefault(_key, 'test')

from bus_bot.clients.bus_api import client  # noqa: E402
from bus_bot.clients.bus_api.exceptions import (  # noqa: E402
    ApiNotRespondingError,
    ApiTimeoutError,
    StationNonExistsError,
)
from bus_bot.config import env  # noqa: E402

CALLS = {
    'lines': lambda s: client._get_lines_for_stop(1, s),
    'near': lambda s: client.find_near_stops(32.0, 34.8, s),
    'by_code': lambda s: client.get_stop_by_code(1, s),
    'by_id': lambda s: client.get_stop_by_id(1, s),
    'by_parent_id': lambda s: client.get_stop_by_parent_id(1, s),
}

# (status, json body or None for html, expected exception)
JSON_CASES = [
    (401, {'detail': 'Invalid or missing API key'}, ApiNotRespondingError),
    (429, {'detail': 'Rate limit exceeded: 30 requests per minute without an API key.'}, ApiNotRespondingError),
    (503, {'detail': 'Auth unavailable'}, ApiNotRespondingError),
    (422, {'detail': [{'loc': ['path', 'stop_id'], 'msg': 'x', 'type': 'int_parsing'}]}, ApiNotRespondingError),
    # GTFS: the only real "no such stop" answer.
    (422, {'detail': {'message': 'Stop with code [1] not found!', 'code': 1}}, StationNonExistsError),
    (422, {'detail': {'message': 'Route with id [1] not found!', 'code': 2}}, ApiNotRespondingError),
    (422, {'detail': {'code': True}}, ApiNotRespondingError),
    (422, {'detail': {'code': [1]}}, ApiNotRespondingError),
    (422, {'detail': {'code': {'x': 1}}}, ApiNotRespondingError),
    # SIRI: 400 with code 3 ("No data received") or code 1 (upstream status) is not a missing stop.
    (400, {'detail': {'message': 'No data received', 'code': 3}}, ApiNotRespondingError),
    (400, {'detail': {'message': 'upstream said no', 'code': 1}}, ApiNotRespondingError),
    (502, {'detail': {'message': 'Siri API is not responding', 'code': 2}}, ApiNotRespondingError),
    (404, {'detail': {'code': 1}}, ApiNotRespondingError),
    (500, {'detail': {'code': 3}}, ApiNotRespondingError),
    (500, {'detail': {'code': 99}}, ApiNotRespondingError),
]


def _run(call, response: httpx.Response, expected, monkeypatch) -> None:
    monkeypatch.setattr(env, 'API_URL', 'http://api.test')

    async def go():
        transport = httpx.MockTransport(lambda request: response)
        async with httpx.AsyncClient(transport=transport) as session:
            with pytest.raises(expected):
                await call(session)

    asyncio.run(go())


@pytest.mark.parametrize('name', CALLS)
@pytest.mark.parametrize('status,body,expected', JSON_CASES)
def test_json_error(name, status, body, expected, monkeypatch):
    _run(CALLS[name], httpx.Response(status, json=body), expected, monkeypatch)


@pytest.mark.parametrize('name', CALLS)
@pytest.mark.parametrize('response', [
    httpx.Response(502, text='<html>bad gateway</html>', headers={'content-type': 'text/html'}),
    # The shared client does not follow redirects; an empty 307 (trailing-slash redirect) is no JSON.
    httpx.Response(307, headers={'location': 'http://api.test/x/'}),
], ids=['502-html', '307-empty'])
def test_non_json_error(name, response, monkeypatch):
    expected = ApiTimeoutError if name == 'lines' else ApiNotRespondingError
    _run(CALLS[name], response, expected, monkeypatch)
