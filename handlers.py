import os
import asyncio
import logging

from urllib.parse import urlparse
from aiogram import Router, F, Bot
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramRetryAfter
)
from database import channels, global_settings

router = Router()
log = logging.getLogger(__name__)

OWNER_ID = int(os.getenv("OWNER_ID", "0"))

DEFAULT_BUTTONS = [
    {
        "name": "Direct File Download 🔥",
        "url": "https://t.me/meMax_bot?star",
        "style": "primary"
    },
    {
        "name": "How To Download 📱📥",
        "url": "https://t.me/meMax_bot",
        "style": "danger"
    }
]


async def get_global():

    doc = await global_settings.find_one({
        "_id": "global"
    })

    if doc is None:
        return {
            "enabled": True,
            "buttons": DEFAULT_BUTTONS
        }

    return doc


def make_markup(items):

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=b["name"],
                url=b["url"],
                style=b["style"]
            )]
            for b in items
        ]
    )


async def is_admin(bot, chat_id, user_id):

    try:
        member = await bot.get_chat_member(
            chat_id, user_id
        )

        return member.status in (
            "creator",
            "administrator"
        )

    except TelegramAPIError:
        return False


@router.message(
    CommandStart(),
    F.chat.type == "private"
)
async def start(m):

    if m.from_user.id != OWNER_ID:
        await m.answer(
            "Auto Button Bot\n"
            "Contact the bot owner for setup."
        )
        return

    await m.answer(
        "🌐 GLOBAL AUTO BUTTONS\n\n"
        "/preview - Preview buttons\n"
        "/setbutton - Edit global button\n"
        "/global_on - Enable global buttons\n"
        "/global_off - Disable global buttons\n"
        "/channels - My Channels\n"
        "/enable - Enable a channel\n"
        "/disable - Disable a channel\n"
        "/reset - Reset default buttons"
    )


@router.my_chat_member(F.chat.type == "channel")
async def joined(e, bot: Bot):

    if e.new_chat_member.status != "administrator":

        await channels.update_one(
            {"_id": e.chat.id},
            {"$set": {"active": False}}
        )
        return

    if not await is_admin(
        bot, e.chat.id, OWNER_ID
    ):
        return

    await channels.update_one(
        {"_id": e.chat.id},
        {
            "$set": {
                "title": e.chat.title,
                "active": True
            },
            "$setOnInsert": {
                "enabled": True
            }
        },
        upsert=True
    )

    log.info(
        "Channel registered: %s",
        e.chat.id
    )


@router.message(
    Command("preview"),
    F.chat.type == "private"
)
async def preview(m):

    if m.from_user.id != OWNER_ID:
        return

    doc = await get_global()

    await m.answer(
        "👁 Global Buttons Preview",
        reply_markup=make_markup(
            doc["buttons"]
        )
    )


@router.message(
    Command("setbutton"),
    F.chat.type == "private"
)
async def setbutton(m):

    if m.from_user.id != OWNER_ID:
        return

    try:
        parts = m.text.splitlines()

        number = int(parts[0].split()[1])
        name = parts[1].strip()
        url = parts[2].strip()
        color = parts[3].strip().lower()

        styles = {
            "blue": "primary",
            "green": "success",
            "red": "danger"
        }

        parsed = urlparse(url)

        if (
            number not in (1, 2)
            or not 1 <= len(name) <= 64
            or color not in styles
            or parsed.scheme not in (
                "https", "http", "tg"
            )
            or not parsed.netloc
        ):
            raise ValueError()

    except (ValueError, IndexError):

        await m.answer(
            "Send four lines:\n\n"
            "/setbutton 1\n"
            "Button name\n"
            "https://example.com\n"
            "blue"
        )
        return

    doc = await get_global()
    items = list(doc["buttons"])

    items[number - 1] = {
        "name": name,
        "url": url,
        "style": styles[color]
    }

    await global_settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "buttons": items
            },
            "$setOnInsert": {
                "enabled": True
            }
        },
        upsert=True
    )

    await m.answer(
        "✅ Global button updated!",
        reply_markup=make_markup(items)
    )


@router.message(
    Command("global_on", "global_off"),
    F.chat.type == "private"
)
async def global_toggle(m):

    if m.from_user.id != OWNER_ID:
        return

    command = m.text.split()[0].split("@")[0]
    enabled = command == "/global_on"

    await global_settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "enabled": enabled
            },
            "$setOnInsert": {
                "buttons": DEFAULT_BUTTONS
            }
        },
        upsert=True
    )

    await m.answer(
        "Global buttons enabled."
        if enabled
        else "Global buttons disabled."
    )


@router.message(
    Command("reset"),
    F.chat.type == "private"
)
async def reset(m):

    if m.from_user.id != OWNER_ID:
        return

    await global_settings.update_one(
        {"_id": "global"},
        {
            "$set": {
                "buttons": DEFAULT_BUTTONS
            },
            "$setOnInsert": {
                "enabled": True
            }
        },
        upsert=True
    )

    await m.answer(
        "Default buttons restored.",
        reply_markup=make_markup(
            DEFAULT_BUTTONS
        )
    )


@router.message(
    Command("channels"),
    F.chat.type == "private"
)
async def list_channels(m, bot: Bot):

    if m.from_user.id != OWNER_ID:
        return

    lines = []

    async for d in channels.find():

        if not await is_admin(
            bot, d["_id"], OWNER_ID
        ):
            continue

        status = (
            "🟢 Enabled"
            if d.get("enabled", True)
            else "🔴 Disabled"
        )

        lines.append(
            f'{d.get("title", "Channel")}\n'
            f'ID: {d["_id"]}\n'
            f'{status}'
        )

    if not lines:
        await m.answer("No channels found.")
        return

    for line in lines:
        await m.answer(line)


@router.message(
    Command("enable", "disable"),
    F.chat.type == "private"
)
async def channel_toggle(m, bot: Bot):

    if m.from_user.id != OWNER_ID:
        return

    try:
        command, chat_id = m.text.split()
        chat_id = int(chat_id)

    except ValueError:
        await m.answer(
            "Usage: /enable CHANNEL_ID"
        )
        return

    if not await is_admin(
        bot, chat_id, OWNER_ID
    ):
        await m.answer("Access denied.")
        return

    enabled = (
        command.split("@")[0] == "/enable"
    )

    await channels.update_one(
        {"_id": chat_id},
        {
            "$set": {
                "enabled": enabled
            }
        },
        upsert=True
    )

    await m.answer(
        "Channel enabled."
        if enabled
        else "Channel disabled."
    )


@router.channel_post()
async def post(m, bot: Bot):

    if not OWNER_ID:
        log.warning("OWNER_ID not configured")
        return

    if not any((
        m.text,
        m.photo,
        m.video,
        m.document,
        m.animation
    )):
        return

    if m.media_group_id:
        return

    if not await is_admin(
        bot, m.chat.id, OWNER_ID
    ):
        return

    doc = await get_global()

    if not doc.get("enabled", True):
        return

    channel = await channels.find_one({
        "_id": m.chat.id
    })

    if channel and not channel.get(
        "enabled", True
    ):
        return

    try:

        member = await bot.get_chat_member(
            m.chat.id, bot.id
        )

        if (
            member.status != "administrator"
            or not member.can_edit_messages
        ):
            return

        await channels.update_one(
            {"_id": m.chat.id},
            {
                "$set": {
                    "title": m.chat.title,
                    "active": True
                },
                "$setOnInsert": {
                    "enabled": True
                }
            },
            upsert=True
        )

        rows = (
            list(m.reply_markup.inline_keyboard)
            if m.reply_markup
            else []
        )

        seen = {
            (b.text, b.url)
            for row in rows
            for b in row
        }

        changed = False

        for b in doc["buttons"]:

            key = (b["name"], b["url"])

            if key in seen:
                continue

            rows.append([
                InlineKeyboardButton(
                    text=b["name"],
                    url=b["url"],
                    style=b["style"]
                )
            ])

            seen.add(key)
            changed = True

        if not changed:
            return

        markup = InlineKeyboardMarkup(
            inline_keyboard=rows
        )

        for attempt in range(3):

            try:

                await bot.edit_message_reply_markup(
                    chat_id=m.chat.id,
                    message_id=m.message_id,
                    reply_markup=markup
                )

                log.info(
                    "Global buttons added: %s:%s",
                    m.chat.id,
                    m.message_id
                )
                return

            except TelegramRetryAfter as e:

                await asyncio.sleep(
                    e.retry_after + 1
                )

        log.warning("Rate limit exhausted")

    except TelegramAPIError as e:

        if "message is not modified" not in str(e).lower():

            log.warning(
                "Button edit failed: %s",
                e
            )
