import asyncio
import logging
import uuid
import hashlib
import json

from urllib.parse import urlparse
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError

from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

from database import (
    channels,
    sessions,
    albums,
    saved_posts,
    original_posts
)

router = Router()
log = logging.getLogger(__name__)

DEFAULT_BUTTONS = [
    {"id": "default1", "name": "Direct File Download 🔥",
     "url": "https://t.me/SRKPrimeMax_bot?start=upgrade", "style": "blue", "row": 1},
    {"id": "default2", "name": "How To Download 📱📥",
     "url": "https://t.me/srkmax/11", "style": "red", "row": 2},
]



# =========================
# KEYBOARD FUNCTIONS
# =========================

def kb(rows):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t,
                    callback_data=d
                )
                for t, d in row
            ]
            for row in rows
        ]
    )


def buttons(doc):
    rows = {}

    for b in doc.get("buttons", []):
        args = {
            "text": b["name"],
            "url": b["url"],
            "style": {
                "blue": "primary",
                "green": "success",
                "red": "danger"
            }[b["style"]]
        }

        rows.setdefault(b["row"], []).append(
            InlineKeyboardButton(**args)
        )

    return [rows[k] for k in sorted(rows)]


# =========================
# ADMIN VERIFICATION
# =========================

async def allowed(bot, chat, user):
    try:
        m = await bot.get_chat_member(chat, user)
        return m.status in ("creator", "administrator")

    except TelegramAPIError:
        return False


async def ready(bot, chat):
    try:
        m = await bot.get_chat_member(chat, bot.id)

        return (
            m.status == "administrator"
            and m.can_edit_messages
        )

    except TelegramAPIError:
        return False


# =========================
# MAIN MENU
# =========================

async def home(message):
    await message.answer(
        "Auto Button Bot",
        reply_markup=kb([
            [("➕ Add Channel", "add")],
            [("📢 My Channels", "list")]
        ])
    )


@router.message(CommandStart(), F.chat.type == "private")
async def start(m):
    await sessions.delete_one({
        "_id": m.from_user.id
    })

    await home(m)


# =========================
# AUTO CHANNEL REGISTRATION
# =========================

@router.my_chat_member(F.chat.type == "channel")
async def joined(e):

    if e.new_chat_member.status == "administrator":

        await channels.update_one(
            {"_id": e.chat.id},
            {
                "$set": {
                    "title": e.chat.title
                },
                "$setOnInsert": {
                    "buttons": DEFAULT_BUTTONS,
                    "enabled": True,
                    "restore_from": []
                }
            },
            upsert=True
        )


# =========================
# CHANNEL PANEL
# =========================

async def panel(m, doc):

    c = doc["_id"]
    n = len(doc.get("buttons", []))

    await m.answer(
        f"🔘 AUTO BUTTONS\n\n"
        f"Independent buttons for this channel.\n\n"
        f"Buttons: {n}\n"
        f"🔵 Blue • 🟢 Green • 🔴 Red",
        reply_markup=kb([
            [
                ("➕ Add Button", f"new:{c}"),
                ("✏️ Edit Button", f"edit:{c}")
            ],
            [
                ("🗑 Delete Button", f"del:{c}"),
                ("👁 Preview Buttons", f"preview:{c}")
            ],
            [
                (
                    "⚙️ " + (
                        "Enabled"
                        if doc.get("enabled")
                        else "Disabled"
                    ),
                    f"toggle:{c}"
                )
            ],
            [("🔙 Back", "list")]
        ])
    )


# =========================
# CALLBACK HANDLER
# =========================

@router.callback_query(F.message.chat.type == "private")
async def callback(q, bot: Bot):

    await q.answer()

    u = q.from_user.id
    m = q.message

    parts = q.data.split(":")
    action = parts[0]

    if action == "add":

        await sessions.replace_one(
            {"_id": u},
            {
                "_id": u,
                "action": "channel"
            },
            upsert=True
        )

        await m.answer(
            "Add bot as channel admin with "
            "Edit Messages permission.\n\n"
            "Send @channelusername or channel ID."
        )
        return

    if action == "list":

        await sessions.delete_one({"_id": u})

        rows = []

        async for d in channels.find():

            if await allowed(bot, d["_id"], u):

                rows.append([
                    (
                        d.get("title") or str(d["_id"]),
                        f'open:{d["_id"]}'
                    )
                ])

        await m.answer(
            "My Channels",
            reply_markup=kb(
                rows + [[("➕ Add Channel", "add")]]
            )
        )
        return

    if len(parts) < 2:
        return

    c = int(parts[1])

    d = await channels.find_one({"_id": c})

    if not d or not await allowed(bot, c, u):
        await m.answer("Access denied.")
        return

    if action == "toggle":

        await channels.update_one(
            {"_id": c},
            {
                "$set": {
                    "enabled": not d.get("enabled")
                }
            }
        )

        d = await channels.find_one({"_id": c})

    elif action == "preview":

        r = buttons(d)

        await m.answer(
            "Preview",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=r
            ) if r else None
        )
        return

    elif action in ("edit", "del") and len(parts) == 2:

        await m.answer(
            "Choose button",
            reply_markup=kb([
                [
                    (
                        b["name"],
                        f'{action}:{c}:{b["id"]}'
                    )
                ]
                for b in d.get("buttons", [])
            ] + [[("Back", f"open:{c}")]])
        )
        return

    elif action == "del":

        await channels.update_one(
            {"_id": c},
            {
                "$pull": {
                    "buttons": {
                        "id": parts[2]
                    }
                }
            }
        )

        d = await channels.find_one({"_id": c})

    elif action in ("new", "edit"):

        await sessions.replace_one(
            {"_id": u},
            {
                "_id": u,
                "action": action,
                "chat": c,
                "id": (
                    parts[2]
                    if action == "edit"
                    else uuid.uuid4().hex[:12]
                )
            },
            upsert=True
        )

        await m.answer(
            "Send four lines:\n"
            "Button name\n"
            "https://example.com\n"
            "blue (or green/red)\n"
            "1"
        )
        return

    await panel(m, d)


# =========================
# POST FINGERPRINT
# =========================

def post_fingerprint(m):

    media = None

    if m.photo:
        media = m.photo[-1].file_unique_id

    elif m.animation:
        media = m.animation.file_unique_id

    elif m.video:
        media = m.video.file_unique_id

    elif m.document:
        media = m.document.file_unique_id

    data = {
        "text": m.text or m.caption or "",
        "media": media
    }

    return hashlib.sha256(
        json.dumps(
            data,
            ensure_ascii=False,
            sort_keys=True
        ).encode("utf-8")
    ).hexdigest()


# =========================
# SAVE ORIGINAL BUTTONS
# =========================

async def store_original(m, markup):

    key = f"{m.chat.id}:{m.message_id}"

    if (
        not markup
        or m.has_protected_content
        or m.media_group_id
        or not any((
            m.text,
            m.photo,
            m.video,
            m.document,
            m.animation
        ))
    ):
        await original_posts.delete_one({"_id": key})
        return

    if any(
        not b.url
        for row in markup.inline_keyboard
        for b in row
    ):
        await original_posts.delete_one({"_id": key})
        return

    await original_posts.update_one(
        {"_id": key},
        {
            "$set": {
                "fingerprint": post_fingerprint(m),
                "chat_id": m.chat.id,
                "message_id": m.message_id,
                "markup": markup.model_dump(
                    mode="json",
                    exclude_none=True
                )
            }
        },
        upsert=True
    )


async def save_post(m, markup):

    await saved_posts.update_one(
        {
            "_id": f"{m.chat.id}:{m.message_id}"
        },
        {
            "$set": {
                "markup": markup.model_dump(
                    mode="json",
                    exclude_none=True
                ) if markup else None,

                "protected": bool(
                    m.has_protected_content
                ),

                "album": bool(m.media_group_id)
            }
        },
        upsert=True
    )

    await store_original(m, markup)


@router.edited_channel_post()
async def remember_edit(m):

    await save_post(m, m.reply_markup)


# =========================
# AUTHORIZE SOURCE CHANNEL
# =========================

@router.message(
    Command("connect"),
    F.chat.type == "private"
)
async def connect_channels(m, bot: Bot):

    try:

        _, source, target = m.text.split()

        source = int(source)
        target = int(target)

        if source == target:
            raise ValueError()

    except ValueError:

        await m.answer(
            "Usage:\n"
            "/connect SOURCE_CHANNEL_ID "
            "DESTINATION_CHANNEL_ID"
        )
        return

    if not await allowed(
        bot, source, m.from_user.id
    ) or not await allowed(
        bot, target, m.from_user.id
    ):

        await m.answer(
            "You must be admin of both channels."
        )
        return

    if not await ready(bot, source) or not await ready(
        bot, target
    ):

        await m.answer(
            "Bot needs Edit Messages permission "
            "in both channels."
        )
        return

    try:

        source_chat = await bot.get_chat(source)
        target_chat = await bot.get_chat(target)

        if (
            source_chat.type != "channel"
            or target_chat.type != "channel"
        ):
            await m.answer("Both must be channels.")
            return

        await channels.update_one(
            {"_id": source},
            {
                "$set": {
                    "title": source_chat.title
                },
                "$setOnInsert": {
                    "buttons": DEFAULT_BUTTONS,
                    "enabled": True
                }
            },
            upsert=True
        )

        await channels.update_one(
            {"_id": target},
            {
                "$set": {
                    "title": target_chat.title
                },
                "$setOnInsert": {
                    "buttons": DEFAULT_BUTTONS,
                    "enabled": True
                },
                "$addToSet": {
                    "restore_from": source
                }
            },
            upsert=True
        )

        await m.answer(
            "✅ Channels connected!\n\n"
            "Manual Forward Without Tag "
            "button restoration enabled."
        )

    except TelegramAPIError as e:

        log.warning("Connect failed: %s", e)

        await m.answer(
            "Connection failed. Check channel IDs."
        )


# =========================
# DISCONNECT CHANNELS
# =========================

@router.message(
    Command("disconnect"),
    F.chat.type == "private"
)
async def disconnect_channels(m, bot: Bot):

    try:

        _, source, target = m.text.split()
        source = int(source)
        target = int(target)

    except ValueError:

        await m.answer(
            "Usage: /disconnect SOURCE_ID TARGET_ID"
        )
        return

    if not await allowed(
        bot, target, m.from_user.id
    ):
        await m.answer("Access denied.")
        return

    await channels.update_one(
        {"_id": target},
        {
            "$pull": {
                "restore_from": source
            }
        }
    )

    await m.answer("Channels disconnected.")


# =========================
# RESTORE ORIGINAL BUTTONS
# =========================

async def restore_original_buttons(m, bot):

    if (
        m.reply_markup
        or m.media_group_id
        or m.has_protected_content
    ):
        return False

    d = await channels.find_one({
        "_id": m.chat.id
    })

    if not d or not d.get("enabled"):
        return False

    source_ids = d.get("restore_from", [])

    if not source_ids:
        return False

    matches = await original_posts.find({
        "fingerprint": post_fingerprint(m),
        "chat_id": {
            "$in": source_ids,
            "$ne": m.chat.id
        }
    }).limit(2).to_list(length=2)

    if len(matches) != 1:
        return False

    original = matches[0]

    if not await ready(
        bot, original["chat_id"]
    ):
        return False

    if not await ready(bot, m.chat.id):
        return False

    markup = InlineKeyboardMarkup.model_validate(
        original["markup"]
    )

    try:

        for attempt in range(3):

            try:

                await bot.edit_message_reply_markup(
                    chat_id=m.chat.id,
                    message_id=m.message_id,
                    reply_markup=markup
                )

                await save_post(m, markup)

                log.info(
                    "Original buttons restored: %s",
                    m.message_id
                )

                return True

            except TelegramRetryAfter as e:

                await asyncio.sleep(
                    e.retry_after + 1
                )

    except TelegramAPIError as e:

        log.warning(
            "Button restoration failed: %s",
            e
        )

    return False


# =========================
# MANUAL COPY COMMAND
# =========================

@router.message(
    Command("copy"),
    F.chat.type == "private"
)
async def copy_without_tag(m, bot: Bot):

    try:

        _, source, mid, target = m.text.split()

        source = int(source)
        mid = int(mid)
        target = int(target)

        if source == target or mid <= 0:
            raise ValueError()

    except ValueError:

        await m.answer(
            "Usage:\n"
            "/copy SOURCE_ID MESSAGE_ID TARGET_ID"
        )
        return

    try:

        if not await allowed(
            bot, source, m.from_user.id
        ) or not await allowed(
            bot, target, m.from_user.id
        ):

            await m.answer(
                "You must be admin of both channels."
            )
            return

        member = await bot.get_chat_member(
            target, bot.id
        )

        if (
            member.status != "administrator"
            or not member.can_post_messages
        ):

            await m.answer(
                "Bot needs Post Messages permission."
            )
            return

        record = await saved_posts.find_one({
            "_id": f"{source}:{mid}"
        })

        if (
            not record
            or record.get("protected")
            or record.get("album")
        ):

            await m.answer(
                "Use a new saved single post."
            )
            return

        markup = (
            InlineKeyboardMarkup.model_validate(
                record["markup"]
            )
            if record.get("markup")
            else None
        )

        if markup and any(
            not b.url
            for row in markup.inline_keyboard
            for b in row
        ):

            await m.answer(
                "Only URL buttons are supported."
            )
            return

        result = await bot.copy_message(
            chat_id=target,
            from_chat_id=source,
            message_id=mid,
            reply_markup=markup
        )

        await saved_posts.update_one(
            {
                "_id": f"{target}:{result.message_id}"
            },
            {
                "$set": {
                    "markup": record.get("markup"),
                    "protected": False,
                    "album": False
                }
            },
            upsert=True
        )

        await m.answer(
            f"Copied without tag.\n"
            f"Message ID: {result.message_id}"
        )

    except TelegramAPIError as e:

        log.warning("Copy failed: %s", e)

        await m.answer(
            "Copy failed. Check permissions "
            "and content restrictions."
        )


# =========================
# PRIVATE MESSAGE INPUT
# =========================

@router.message(
    F.chat.type == "private",
    F.text
)
async def input_message(m, bot: Bot):

    u = m.from_user.id

    s = await sessions.find_one({
        "_id": u
    })

    if not s:
        await home(m)
        return

    if s["action"] == "channel":

        try:

            value = m.text.strip()

            chat = await bot.get_chat(
                int(value)
                if value.lstrip("-").isdigit()
                else value
            )

            if (
                chat.type != "channel"
                or not await allowed(
                    bot, chat.id, u
                )
                or not await ready(bot, chat.id)
            ):
                raise ValueError()

        except (ValueError, TelegramAPIError):

            await m.answer(
                "Cannot access channel. "
                "Check admin permissions."
            )
            return

        await channels.update_one(
            {"_id": chat.id},
            {
                "$set": {
                    "title": chat.title
                },
                "$setOnInsert": {
                    "buttons": DEFAULT_BUTTONS,
                    "enabled": True,
                    "restore_from": []
                }
            },
            upsert=True
        )

        c = chat.id

    else:

        c = s["chat"]

        if not await allowed(bot, c, u):

            await sessions.delete_one({"_id": u})

            await m.answer("Access denied.")
            return

        try:

            name, url, style, row = [
                x.strip()
                for x in m.text.splitlines()
            ]

            row = int(row)

            p = urlparse(url)

            if (
                not 1 <= len(name) <= 64
                or style not in (
                    "blue", "green", "red"
                )
                or not 1 <= row <= 20
                or p.scheme not in (
                    "https", "http", "tg"
                )
                or not p.netloc
            ):
                raise ValueError()

        except ValueError:

            await m.answer(
                "Invalid input. Send four valid lines."
            )
            return

        b = {
            "id": s["id"],
            "name": name,
            "url": url,
            "style": style,
            "row": row
        }

        if s["action"] == "new":

            result = await channels.update_one(
                {
                    "_id": c,
                    "buttons.19": {
                        "$exists": False
                    },
                    "buttons.id": {
                        "$ne": b["id"]
                    }
                },
                {
                    "$push": {
                        "buttons": b
                    }
                }
            )

        else:

            result = await channels.update_one(
                {
                    "_id": c,
                    "buttons.id": b["id"]
                },
                {
                    "$set": {
                        "buttons.$": b
                    }
                }
            )

        if not result.matched_count:

            await m.answer(
                "Button limit reached or "
                "button no longer exists."
            )
            return

    await sessions.delete_one({"_id": u})

    await panel(
        m,
        await channels.find_one({"_id": c})
    )


# =========================
# CHANNEL POST HANDLER
# =========================

@router.channel_post()
async def post(m, bot: Bot):

    log.info(
        "Channel post received: chat=%s message=%s",
        m.chat.id,
        m.message_id
    )

    await save_post(m, m.reply_markup)

    if not any((
        m.text,
        m.photo,
        m.video,
        m.document,
        m.animation
    )):
        return

    # Restore original buttons first.
    # Never edit text or caption.

    if await restore_original_buttons(m, bot):
        return

    # Existing auto button system.

    d = await channels.find_one({
        "_id": m.chat.id
    })
    if not d:
        return

    d = dict(d)

    if not d.get("buttons"):
        d["buttons"] = DEFAULT_BUTTONS

    if m.media_group_id:

        try:

            await albums.insert_one({
                "_id": (
                    f"{m.chat.id}:{m.media_group_id}"
                ),
                "created": datetime.now(
                    timezone.utc
                )
            })

        except DuplicateKeyError:
            return

    rows = (
        list(m.reply_markup.inline_keyboard)
        if m.reply_markup
        else []
    )

    seen = {
        (b.text, b.url)
        for r in rows
        for b in r
    }

    for r in buttons(d):

        fresh = []

        for b in r:

            if (b.text, b.url) not in seen:

                fresh.append(b)
                seen.add((b.text, b.url))

        if fresh:
            rows.append(fresh)

    if not rows:
        return

    markup = InlineKeyboardMarkup(
        inline_keyboard=rows
    )

    try:

        for attempt in range(3):

            try:

                await bot.edit_message_reply_markup(
                    chat_id=m.chat.id,
                    message_id=m.message_id,
                    reply_markup=markup
                )

                await save_post(m, markup)

                log.info(
                    "Auto buttons applied: %s",
                    m.message_id
                )

                return

            except TelegramRetryAfter as e:

                await asyncio.sleep(
                    e.retry_after + 1
                )

        log.warning("Rate limit exhausted.")

    except TelegramAPIError as e:

        if "message is not modified" in str(e).lower():

            await save_post(m, markup)

        else:

            log.warning(
                "Post edit failed: %s",
                e
            )
