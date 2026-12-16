# M9 Telegram channel

Talk to A30 from a private Telegram chat. Code: `apps/api/app/telegram_channel.py`. Migration `0046_telegram_channel` (additive, tenant RLS). Tests: `tests/unit/test_telegram_channel_m9.py`.

## How it works

1. A signed-in user calls `POST /api/v1/channels/telegram/link-code`. The code is 8 characters, valid 10 minutes, stored only as a hash, and a new code voids the older unused one.
2. The user sends `/start CODE` to the bot. The server binds that Telegram chat id to the user (one chat per user, one user per chat). A code works once. Five attempts per chat then a rate-limit reply.
3. A linked chat goes through the same path as web chat (`_post_message`): same permissions, same usage rows, same retention. Messages land in a conversation titled "Telegram".
4. `DELETE /api/v1/channels/telegram/link` unlinks. The next message from that chat gets the refusal and nothing is stored.

An unlinked chat gets one fixed refusal and nothing is stored. Group chats, non-text updates and duplicate update ids are ignored.

## Webhook

`POST /api/v1/channels/telegram/webhook/{tenant_slug}`. The `X-Telegram-Bot-Api-Secret-Token` header is compared in constant time with `TELEGRAM_WEBHOOK_SECRET` before the body is read. A wrong or missing header is a 401. If the secret is not set, every call is rejected. After the check the endpoint always answers 200 so Telegram does not retry.

## Turning it on (owner steps, free)

1. In Telegram, ask @BotFather for a bot (`/newbot`). Keep the token private.
2. Set `TELEGRAM_BOT_TOKEN` and a long random `TELEGRAM_WEBHOOK_SECRET` as Railway variables, then deploy.
3. Register the webhook once: `setWebhook` with `url=https://<api host>/api/v1/channels/telegram/webhook/<tenant slug>` and `secret_token=<the secret>`.
4. Create a link code in the app, send `/start CODE` to the bot.

## Status

Built and unit-gated. A real Telegram round trip needs a bot token from BotFather and is NOT live-probed until that is done.
