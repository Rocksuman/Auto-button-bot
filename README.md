# Telegram Auto Button Bot
Python 3.11+, aiogram, async PyMongo, FastAPI webhook.

## Setup
1. Create a bot with @BotFather. Keep its token private.
2. Create a MongoDB Atlas free cluster, database user and network access rule for your hosting service. Copy its connection URI.
3. Copy .env.example to .env and fill values. Generate a webhook secret using `python -c "import secrets; print(secrets.token_hex(32))"`.
4. Install `pip install -r requirements.txt`. Run `uvicorn bot:app --host 0.0.0.0 --port 10000` behind a public HTTPS endpoint. Set WEBHOOK_BASE_URL to that endpoint.

## Render free web service
Upload repository contents to GitHub (never .env). Create a Web Service, connect repository, select Docker and Free instance if available. Set BOT_TOKEN, MONGO_URI, WEBHOOK_SECRET in Environment. Render's RENDER_EXTERNAL_URL is used automatically unless WEBHOOK_BASE_URL is set. Set health check path `/`. Deploy. Free services may sleep; webhook delivery can be delayed or fail during cold starts. No 24/7 guarantee. Atlas must allow the service's outbound addresses.

## Usage
Add bot as channel administrator with Edit Messages permission. Open bot privately, /start, Add Channel, send username or numeric ID. My Channels opens settings. Add/Edit button takes four lines: label, URL, blue/green/red, row number (1–20). Buttons with same row number share a row. Up to 20 configured buttons. Toggle settings to disable future edits. Preview shows actual buttons. Existing posts are not retroactively updated. Only current channel administrators may manage settings.

## Limitations
Requires aiogram release supporting InlineKeyboardButton.style and Telegram clients supporting styles. Telegram may reject edits to certain post types, including album items; first received eligible album item is attempted once, not every item. Existing markup is preserved from the incoming update, not from concurrent external edits. MongoDB deduplicates album claims; failed album edits are not retried on another item. Telegram rate limits are retried up to three times. PyMongo reconnects automatically on subsequent operations; failed startup requires service restart. No live Telegram, MongoDB or Render integration test was performed. Test in a private channel first. Use only for channels and content you are authorized to manage.
