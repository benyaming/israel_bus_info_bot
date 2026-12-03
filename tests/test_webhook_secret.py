"""Webhook mode must not run without a secret, and the handler must refuse updates without it."""
import asyncio
import os

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from pydantic import ValidationError

# bus_bot.config builds Env() at import; give it the required fields.
for _key in ('TOKEN', 'DB_NAME', 'DB_COLLECTION_NAME', 'API_URL', 'MAPBOX_TOKEN'):
    os.environ.setdefault(_key, 'test')

from aiogram import Bot, Dispatcher  # noqa: E402
from aiogram.webhook.aiohttp_server import SimpleRequestHandler  # noqa: E402

from bus_bot.config import Env  # noqa: E402

SECRET = 'a' * 48
REQUIRED = dict(TOKEN='42:test', DB_NAME='x', DB_COLLECTION_NAME='x', API_URL='x', MAPBOX_TOKEN='x')


@pytest.mark.parametrize(
    ('docker_mode', 'secret', 'ok'),
    [
        (True, None, False),
        (True, '', False),
        (True, 'short', False),
        (True, 'a' * 31, False),
        (True, 'bad secret with spaces and more than 32 chars', False),
        (True, 'a' * 257, False),
        (True, 'a' * 32, True),
        (True, SECRET, True),
        (False, None, True),  # polling mode has no webhook
    ],
)
def test_webhook_secret_required_in_webhook_mode(docker_mode, secret, ok):
    kwargs = dict(REQUIRED, DOCKER_MODE=docker_mode, WEBHOOK_SECRET=secret, _env_file=None)
    if ok:
        Env(**kwargs)
    else:
        with pytest.raises(ValidationError):
            Env(**kwargs)


async def _post(headers: dict) -> tuple[int, list]:
    seen = []
    dp = Dispatcher()

    @dp.message()
    async def on_message(message):
        seen.append(message.text)

    bot = Bot('42:test')
    app = web.Application()
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=SECRET, handle_in_background=False).register(
        app, path='/bus_bot'
    )
    update = {
        'update_id': 1,
        'message': {
            'message_id': 1,
            'date': 0,
            'chat': {'id': 1, 'type': 'private'},
            'from': {'id': 1, 'is_bot': False, 'first_name': 'x'},
            'text': 'hi',
        },
    }
    try:
        async with TestClient(TestServer(app)) as client:
            resp = await client.post('/bus_bot', json=update, headers=headers)
            return resp.status, seen
    finally:
        await bot.session.close()


@pytest.mark.parametrize(
    ('headers', 'status', 'seen'),
    [
        ({}, 401, []),
        ({'X-Telegram-Bot-Api-Secret-Token': 'wrong'}, 401, []),
        ({'X-Telegram-Bot-Api-Secret-Token': SECRET}, 200, ['hi']),
    ],
)
def test_handler_refuses_updates_without_the_secret(headers, status, seen):
    assert asyncio.run(_post(headers)) == (status, seen)
