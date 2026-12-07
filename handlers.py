import asyncio, logging, uuid
from urllib.parse import urlparse
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from database import channels, sessions, albums
router=Router()
log=logging.getLogger(__name__)
def kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=d) for t,d in row] for row in rows])
def buttons(doc):
    rows={}
    for b in doc.get('buttons',[]):
        args=dict(text=b['name'],url=b['url'])
        if b['style']!='blue': args['style']={'green':'success','red':'danger'}[b['style']]
        else: args['style']='primary'
        rows.setdefault(b['row'],[]).append(InlineKeyboardButton(**args))
    return [rows[k] for k in sorted(rows)]
async def allowed(bot,chat,user):
    try:
        m=await bot.get_chat_member(chat,user)
        return m.status in ('creator','administrator')
    except TelegramAPIError: return False
async def ready(bot,chat):
    m=await bot.get_chat_member(chat,bot.id)
    return m.status=='administrator' and m.can_edit_messages
async def home(message):
    await message.answer('Auto Button Bot',reply_markup=kb([[('➕ Add Channel','add'),('📢 My Channels','list')]]))
@router.message(CommandStart(), F.chat.type=='private')
async def start(m):
    await sessions.delete_one({'_id':m.from_user.id}); await home(m)
@router.my_chat_member(F.chat.type=='channel')
async def joined(e):
    if e.new_chat_member.status=='administrator':
        await channels.update_one({'_id':e.chat.id},{'$set':{'title':e.chat.title},'$setOnInsert':{'buttons':[],'enabled':True}},upsert=True)
async def panel(m,doc):
    c=doc['_id']; n=len(doc.get('buttons',[]))
    await m.answer(f'🔘 AUTO BUTTONS\n\nIndependent buttons for this channel.\nThey are automatically attached to every new eligible channel post.\n\nButtons: {n}\n🔵 Blue • 🟢 Green • 🔴 Red',reply_markup=kb([[('➕ Add Button',f'new:{c}'),('✏️ Edit Button',f'edit:{c}')],[('🗑 Delete Button',f'del:{c}'),('👁 Preview Buttons',f'preview:{c}')],[('⚙️ '+('Enabled' if doc['enabled'] else 'Disabled'),f'toggle:{c}'),('🔙 Back','list')]]))
@router.callback_query(F.message.chat.type=='private')
async def callback(q,bot:Bot):
    await q.answer(); u=q.from_user.id; m=q.message
    parts=q.data.split(':'); action=parts[0]
    if action=='add':
        await sessions.replace_one({'_id':u},{'_id':u,'action':'channel'},upsert=True)
        await m.answer('Add bot as channel admin with Edit Messages permission. Send @channelusername or numeric channel ID (-100...).'); return
    if action=='list':
        await sessions.delete_one({'_id':u}); rows=[]
        async for d in channels.find():
            if await allowed(bot,d['_id'],u): rows.append([(d.get('title') or str(d['_id']),f'open:{d["_id"]}')])
        await m.answer('My Channels',reply_markup=kb(rows+[[('➕ Add Channel','add')]])); return
    if len(parts)<2: return
    c=int(parts[1]); d=await channels.find_one({'_id':c})
    if not d or not await allowed(bot,c,u): await m.answer('Access denied.'); return
    if action=='toggle':
        await channels.update_one({'_id':c},{'$set':{'enabled':not d['enabled']}}); d=await channels.find_one({'_id':c})
    elif action=='preview':
        r=buttons(d); await m.answer('Preview',reply_markup=InlineKeyboardMarkup(inline_keyboard=r) if r else None); return
    elif action in ('edit','del') and len(parts)==2:
        await m.answer('Choose button',reply_markup=kb([[(b['name'],f'{action}:{c}:{b["id"]}')] for b in d['buttons']]+[[('Back',f'open:{c}')]])); return
    elif action=='del':
        await channels.update_one({'_id':c},{'$pull':{'buttons':{'id':parts[2]}}}); d=await channels.find_one({'_id':c})
    elif action in ('new','edit'):
        await sessions.replace_one({'_id':u},{'_id':u,'action':action,'chat':c,'id':parts[2] if action=='edit' else uuid.uuid4().hex[:12]},upsert=True)
        await m.answer('Send four lines:\nButton name\nhttps://example.com\nblue (or green/red)\n1 (row number)'); return
    await panel(m,d)
@router.message(F.chat.type=='private',F.text)
async def input_message(m,bot:Bot):
    u=m.from_user.id; s=await sessions.find_one({'_id':u})
    if not s: await home(m); return
    if s['action']=='channel':
        try:
            value=m.text.strip(); chat=await bot.get_chat(int(value) if value.lstrip('-').isdigit() else value)
            if chat.type!='channel' or not await allowed(bot,chat.id,u) or not await ready(bot,chat.id): raise ValueError()
        except (ValueError,TelegramAPIError): await m.answer('Cannot access channel. Check ID and admin permissions.'); return
        await channels.update_one({'_id':chat.id},{'$set':{'title':chat.title},'$setOnInsert':{'buttons':[],'enabled':True}},upsert=True); c=chat.id
    else:
        c=s['chat']
        if not await allowed(bot,c,u): await sessions.delete_one({'_id':u}); await m.answer('Access denied.'); return
        try:
            name,url,style,row=[x.strip() for x in m.text.splitlines()]; row=int(row); p=urlparse(url)
            if not 1<=len(name)<=64 or style not in ('blue','green','red') or not 1<=row<=20 or p.scheme not in ('https','http','tg') or not p.netloc: raise ValueError()
        except ValueError: await m.answer('Invalid input. Send four valid lines.'); return
        b=dict(id=s['id'],name=name,url=url,style=style,row=row)
        if s['action']=='new':
            result=await channels.update_one({'_id':c,'buttons.19':{'$exists':False},'buttons.id':{'$ne':b['id']}},{'$push':{'buttons':b}})
        else: result=await channels.update_one({'_id':c,'buttons.id':b['id']},{'$set':{'buttons.$':b}})
        if not result.matched_count: await m.answer('Button limit reached or button no longer exists.'); return
    await sessions.delete_one({'_id':u}); await panel(m,await channels.find_one({'_id':c}))
@router.channel_post()
async def post(m,bot:Bot):
    log.info("Channel post received: chat=%s message=%s", m.chat.id, m.message_id)
    if not any((m.text,m.photo,m.video,m.document,m.animation)): return
        d = await channels.find_one({'_id': m.chat.id})

    if not d:
        log.warning("Channel not registered: %s", m.chat.id)
        return

    if not d.get('enabled'):
        log.warning("Auto buttons disabled: %s", m.chat.id)
        return

    if not d.get('buttons'):
        log.warning("No buttons configured: %s", m.chat.id)
        return

    log.info("Applying buttons to channel: %s", m.chat.id)
    if m.media_group_id:
        from pymongo.errors import DuplicateKeyError
        from datetime import datetime,timezone
        try: await albums.insert_one({'_id':f'{m.chat.id}:{m.media_group_id}','created':datetime.now(timezone.utc)})
        except DuplicateKeyError: return
    rows=list(m.reply_markup.inline_keyboard) if m.reply_markup else []
    seen={(b.text,b.url) for r in rows for b in r}
    for r in buttons(d):
        fresh=[]
        for b in r:
            if (b.text,b.url) not in seen: fresh.append(b); seen.add((b.text,b.url))
        if fresh: rows.append(fresh)
    if not rows: return
    try:
        for attempt in range(3):
            try:
                await bot.edit_message_reply_markup(chat_id=m.chat.id,message_id=m.message_id,reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); return
            except TelegramRetryAfter as e: await asyncio.sleep(e.retry_after+1)
        log.warning('Rate limit exhausted for %s',m.message_id)
    except TelegramAPIError as e:
        if 'message is not modified' not in str(e).lower(): log.warning('Post edit failed: %s',e)
