import os, re, logging, asyncio, math
from html import escape, unescape
from telegram import Update, ChatMember
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
from telegram.error import TelegramError, RetryAfter
import psycopg

TOKEN = os.environ['BOT_TOKEN']
OWNER = int(os.environ['OWNER_ID'])
DB = os.environ['DATABASE_URL']
logging.basicConfig(level=logging.INFO)
logging.getLogger('httpx').setLevel(logging.WARNING)


def conn():
    return psycopg.connect(DB, sslmode='require')


def init():
    with conn() as c:
        c.execute('CREATE TABLE IF NOT EXISTS users (id BIGINT PRIMARY KEY, allowed BOOLEAN NOT NULL DEFAULT FALSE, chat BIGINT, username TEXT)')


def get(uid):
    with conn() as c:
        c.execute('INSERT INTO users(id) VALUES (%s) ON CONFLICT DO NOTHING', (uid,))
        return c.execute('SELECT allowed, chat, username FROM users WHERE id=%s', (uid,)).fetchone()


def allowed(uid):
    return uid == OWNER or get(uid)[0]


def query(sql, args=()):
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.fetchall() if cur.description else None


async def check_channel(bot, uid, chat):
    ch = await bot.get_chat(chat)
    if ch.type != 'channel':
        raise ValueError('Channel ID chahiye.')
    member = await bot.get_chat_member(chat, uid)
    if member.status not in (ChatMember.OWNER, ChatMember.ADMINISTRATOR) or (member.status != ChatMember.OWNER and not member.can_post_messages):
        raise ValueError('Aap channel ke posting admin hone chahiye.')
    me = await bot.get_chat_member(chat, bot.id)
    if me.status != ChatMember.ADMINISTRATOR or not me.can_post_messages:
        raise ValueError('Bot ko channel admin aur Post Messages permission dein.')


async def command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.effective_message
    uid = update.effective_user.id
    cmd = m.text.split()[0].split('@')[0].lstrip('/').lower()
    args = context.args
    if cmd == 'id':
        await m.reply_text(f'Your User ID: {uid}')
        return
    if cmd in ('auth', 'unauth', 'users'):
        if uid != OWNER:
            await m.reply_text('❌ Owner only.')
            return
        if cmd == 'users':
            rows = query('SELECT id FROM users WHERE allowed=TRUE ORDER BY id')
            await m.reply_text('Authorized IDs:\n' + ('\n'.join(str(r[0]) for r in rows) or 'None'))
            return
        if len(args) != 1 or not args[0].isdigit():
            await m.reply_text(f'Use: /{cmd} USER_ID')
            return
        target = int(args[0])
        get(target)
        query('UPDATE users SET allowed=%s WHERE id=%s', (cmd == 'auth', target))
        await m.reply_text('✅ Access granted.' if cmd == 'auth' else '✅ Access removed.')
        return
    if not allowed(uid):
        await m.reply_text(f'❌ Access Denied.\nYour ID: {uid}\nOwner se /auth karwayein.')
        return
    _, chat, name = get(uid)
    if cmd == 'start':
        await m.reply_text('Caption Changer Bot\n/setchat - channel ID connect\n/setusername - Downloaded By\n/status - settings\n\nPhoto, video ya PDF caption ke saath bhejein.')
    elif cmd == 'status':
        await m.reply_text(f'Channel: {chat or "Not set"}\nDownloaded By: {name or "Not set"}')
    elif cmd == 'setusername':
        if len(args) != 1 or not re.fullmatch(r'@?[A-Za-z0-9_]{5,32}', args[0]):
            await m.reply_text('Use: /setusername @YourUsername')
            return
        name = '@' + args[0].lstrip('@')
        query('UPDATE users SET username=%s WHERE id=%s', (name, uid))
        await m.reply_text('✅ Downloaded By: ' + name)
    elif cmd == 'setchat':
        if len(args) != 1:
            await m.reply_text('Bot ko channel admin banayein, phir /setchat -100CHANNELID bhejein. Public channel ke liye @channelusername bhi chalega.')
            return
        try:
            dest = int(args[0]) if args[0].lstrip('-').isdigit() else args[0]
            ch = await context.bot.get_chat(dest)
            await check_channel(context.bot, uid, ch.id)
            query('UPDATE users SET chat=%s WHERE id=%s', (ch.id, uid))
            await m.reply_text('✅ Channel connected: ' + ch.title)
        except (TelegramError, ValueError) as e:
            await m.reply_text('❌ Channel connect nahi hua: ' + str(e))


def parse_caption(caption, filename, video, username):
    fields = {}
    for line in (caption or '').splitlines():
        line = re.sub(r'^[\s➭➪➤►•●\-]+', '', line).strip().replace('*', '')
        line = line.replace('𝐁𝐚𝐭𝐜𝐡', 'Batch')
        m = re.match(r'^(index|title|batch|quality|topic)\s*[:»|=\-]\s*(.+)$', line, re.I)
        if m:
            fields[m.group(1).lower()] = m.group(2).strip()
    title = fields.get('title') or filename
    if not title and caption:
        for line in caption.splitlines():
            s = line.strip()
            if s and not re.search(r'(@|downloaded|extracted|https?://|━)', s, re.I) and not re.match(r'^(index|batch|quality|topic)\s*[:»|=\-]', s, re.I):
                title = s
                break
    lines = []
    def field(label, value):
        styled = '𝐁𝐚𝐭𝐜𝐡' if label == 'Batch' else label
        lines.append('<b>➭ ' + styled + ' » ' + escape(str(value)) + '</b>')
    if fields.get('index'): field('Index', fields['index'])
    if title: field('Title', title)
    if fields.get('batch'): field('Batch', fields['batch'])
    quality = fields.get('quality')
    if not quality and video: quality = f'{video.width}x{video.height}'
    if quality: field('Quality', quality)
    lines += ['', '<b>➭ 𝐃𝐎𝐖𝐍𝐋𝐎𝐀𝐃𝐄𝐃 𝐁𝐘 : ' + escape(username) + '</b>', '', '<pre><code>━━━━━✦𝗭𝗫✦━━━━━</code></pre>']
    return '\n'.join(lines)


async def media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.effective_message
    uid = update.effective_user.id
    if not allowed(uid):
        await m.reply_text('❌ Access Denied. Owner se auth karwayein.')
        return
    _, chat, name = get(uid)
    if not chat or not name:
        await m.reply_text('Pehle /setchat aur /setusername set karein.')
        return
    file = m.video or m.document or m.animation
    filename = getattr(file, 'file_name', None)
    caption = parse_caption(m.caption, filename, m.video, name)
    if len(unescape(re.sub(r'<[^>]+>', '', caption)).encode('utf-16-le')) // 2 > 1024:
        await m.reply_text('❌ Caption too long (max 1024).')
        return
    # Sequential updates: wait for this post before processing the next one.
    try:
        while True:
            try:
                await check_channel(context.bot, uid, chat)
                await context.bot.copy_message(chat_id=chat, from_chat_id=m.chat_id, message_id=m.message_id, caption=caption, parse_mode='HTML')
                break
            except RetryAfter as e:
                delay = e.retry_after
                seconds = delay.total_seconds() if hasattr(delay, 'total_seconds') else float(delay)
                logging.warning('Flood control: waiting %.1f seconds', seconds)
                wait = max(1, math.ceil(seconds)) + 2
                notice = None
                try:
                    notice = await m.reply_text(f'⏳ Flood control!\nWait {wait} seconds.\nPost automatically send hogi, dobara mat bhejna.')
                except TelegramError:
                    logging.warning('Could not send flood wait notice')
                # Wait for Telegram's requested delay, plus a small safety margin.
                await asyncio.sleep(wait)
                if notice:
                    try:
                        await notice.edit_text('🔄 Wait complete. Post retry ho rahi hai...')
                    except TelegramError:
                        pass
        # Small gap between successful posts; Telegram can still impose limits.
        await asyncio.sleep(4)
    except (TelegramError, ValueError) as e:
        await m.reply_text('❌ Post failed: ' + str(e))
        return
    await m.reply_text('✅ Channel mein post ho gaya.')


async def error(update, context):
    logging.error('Update failed: %s', context.error)


if __name__ == '__main__':
    init()
    app = Application.builder().token(TOKEN).concurrent_updates(False).build()
    app.add_handler(CommandHandler(['start','id','auth','unauth','users','setchat','setusername','status'], command, filters=filters.ChatType.PRIVATE))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & (filters.PHOTO | filters.VIDEO | filters.Document.ALL | filters.ANIMATION), media))
    app.add_error_handler(error)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    app.run_polling(allowed_updates=['message'])
