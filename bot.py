import logging, secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from aiogram import Bot, Dispatcher
from aiogram.types import Update
from config import TOKEN, BASE, SECRET
from database import client, albums
from handlers import router
logging.basicConfig(level=logging.INFO)
bot=Bot(TOKEN); dp=Dispatcher(); dp.include_router(router)
@asynccontextmanager
async def lifespan(app):
    await client.admin.command('ping')
    await albums.create_index('created',expireAfterSeconds=604800)
    await bot.set_webhook(BASE.rstrip('/')+'/webhook',secret_token=SECRET,allowed_updates=dp.resolve_used_update_types())
    yield
    await bot.session.close(); await client.close()
app=FastAPI(lifespan=lifespan)
@app.get('/')
async def health(): return {'status':'ok'}
@app.post('/webhook')
async def webhook(request:Request):
    if not secrets.compare_digest(request.headers.get('X-Telegram-Bot-Api-Secret-Token',''),SECRET): raise HTTPException(403)
    update=Update.model_validate(await request.json(),context={'bot':bot})
    await dp.feed_update(bot,update)
    return {'ok':True}
