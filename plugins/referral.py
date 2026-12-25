import datetime
import urllib.parse
from pyrogram import Client, filters, enums, StopPropagation, ContinuePropagation
from pyrogram.errors import MessageNotModified
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from info import ADMINS
from database import referral_db as rdb

WAIT = {}  # admin user_id -> "add" (গ্রুপ ID এর অপেক্ষায়)
BDT = datetime.timedelta(hours=6)
MEMBER_STATUSES = (enums.ChatMemberStatus.MEMBER, enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER)
ADMIN_STATUSES = (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER)


def is_admin(uid):
    return str(uid) in [str(a) for a in ADMINS]


def fmt(dt):
    return (dt + BDT).strftime("%d %b %Y")


async def is_member(client, group_id, uid):
    try:
        m = await client.get_chat_member(group_id, uid)
        return m.status in MEMBER_STATUSES
    except Exception:
        return False


async def all_joined(client, uid):
    for g in rdb.get_groups():
        if not await is_member(client, g["group_id"], uid):
            return False
    return True


async def refresh(client, referred_id):
    """জয়েন অবস্থা অনুযায়ী রেফার সক্রিয় বা বাতিল করে।"""
    rec = rdb.get_record(referred_id)
    if not rec or rec["status"] == "cancelled":
        return
    joined = await all_joined(client, referred_id)
    if rec["status"] == "pending" and joined:
        rdb.activate(referred_id)
    elif rec["status"] == "active" and not joined:
        rdb.cancel(referred_id)


async def has_referral(client, user_id):
    for r in rdb.get_referrals_of(user_id):
        await refresh(client, r["referred_id"])
    return rdb.active_expiry(user_id) is not None


async def can_get_files(client, user_id):
    if is_admin(user_id) or not rdb.is_enabled():
        return True
    return await has_referral(client, user_id)


async def my_view(client, uid):
    if not rdb.is_enabled():
        return "ℹ️ রেফার সিস্টেম এখন বন্ধ আছে।", None
    me = await client.get_me()
    link = f"https://t.me/{me.username}?start=reff_{uid}"
    has = await has_referral(client, uid)
    status = "✅ রেফার আছে" if has else "❌ রেফার নেই"
    text = f"{status}\n\n🔗 আপনার রেফার লিংক (ট্যাপ করলে কপি হবে):\n<code>{link}</code>"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📤 ফরওয়ার্ড করুন", url=f"https://t.me/share/url?url={urllib.parse.quote(link, safe='')}")],
        [InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="rf_my")],
    ])
    return text, kb


async def send_refer_prompt(client, uid):
    text, kb = await my_view(client, uid)
    me = await client.get_me()
    link = f"https://t.me/{me.username}?start=reff_{uid}"
    text = (
        "📁 ফাইলটি পেতে আপনাকে আগে একজন বন্ধুকে রেফার করুন এবং আনলিমিটেড আমাদের বট ব্যাবহার করুন।\n\n"
        f"🔗 আপনার রেফার লিংক (ট্যাপ করলে কপি হবে):\n<code>{link}</code>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📤 ফরওয়ার্ড করুন", url=f"https://t.me/share/url?url={urllib.parse.quote(link, safe='')}")],
        [InlineKeyboardButton("📋 কপি করুন", callback_data="rf_copy"),
         InlineKeyboardButton("📊 আমার রেফার", callback_data="rf_my")],
    ])
    await client.send_message(uid, text, parse_mode=enums.ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)


async def handle_start(client, message):
    """True ফেরত দিলে /start-এর বাকি লজিক বাদ যাবে।"""
    param = message.command[1]
    uid = message.from_user.id
    rdb.save_name(uid, message.from_user.first_name or str(uid))

    if param.startswith("reff_") and rdb.is_enabled():
        try:
            referrer = int(param.split("_", 1)[1])
        except ValueError:
            await message.reply_text("Invalid refer!")
            return True
        if referrer == uid:
            await message.reply_text("আপনি নিজেকে রেফার করতে পারবেন না।")
            return True
        if rdb.get_record(uid):
            await message.reply_text("আপনি আগেই একটি রেফারে যুক্ত আছেন।")
            return True
        rdb.create_referral(referrer, uid)
        await refresh(client, uid)
        await message.reply_text(
            "✅ রেফার নিবন্ধিত হয়েছে। নির্ধারিত সব গ্রুপে জয়েন করলে রেফার সক্রিয় হবে।"
        )
        return True

    if rdb.is_enabled() and param.startswith(("file_", "allfiles_", "allsend_", "sendfiles")):
        if not await can_get_files(client, uid):
            await send_refer_prompt(client, uid)
            return True
    return False


async def safe_edit(msg, text, kb):
    try:
        await msg.edit_text(text, reply_markup=kb, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)
    except MessageNotModified:
        pass


def admin_view():
    st = "✔ Oɴ" if rdb.is_enabled() else "✘ Oғғ"
    text = f"⚙️ <b>রেফার সিস্টেম (অ্যাডমিন)</b>\n\nস্ট্যাটাস: {st}"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"রেফার সিস্টেম: {st}", callback_data="rf_toggle")],
        [InlineKeyboardButton("📋 গ্রুপ তালিকা", callback_data="rf_groups"),
         InlineKeyboardButton("👥 ইউজার তালিকা", callback_data="rf_users")],
        [InlineKeyboardButton("❌ বন্ধ করুন", callback_data="rf_close")],
    ])
    return text, kb


def groups_view():
    groups = rdb.get_groups()
    if groups:
        lines = [f"{i}. {g['title']}\n   ID: <code>{g['group_id']}</code>" for i, g in enumerate(groups, 1)]
        body = "\n\n".join(lines)
    else:
        body = "কোনো রেফার গ্রুপ যোগ করা নেই।"
    text = f"📋 <b>রেফার গ্রুপ তালিকা</b>\n\n{body}"
    rows = [[InlineKeyboardButton(f"🗑 ডিলিট: {g['title'][:30]}", callback_data=f"rf_del#{g['group_id']}")] for g in groups]
    rows.append([InlineKeyboardButton("➕ নতুন গ্রুপ যোগ", callback_data="rf_add")])
    rows.append([InlineKeyboardButton("⬅ ফিরে যান", callback_data="rf_back"),
                 InlineKeyboardButton("❌ বন্ধ করুন", callback_data="rf_close")])
    return text, InlineKeyboardMarkup(rows)


async def users_view(client):
    rows = []
    for uid in rdb.all_referrers()[:30]:
        for r in rdb.get_referrals_of(uid):
            await refresh(client, r["referred_id"])
        exp = rdb.active_expiry(uid)
        status = f"✅ রেফার আছে · মেয়াদ: {fmt(exp)}" if exp else "❌ রেফার নেই"
        rows.append(f"👤 {rdb.get_name(uid)}\n   ID: <code>{uid}</code>\n   {status}")
    body = "\n\n".join(rows) if rows else "কোনো রেফার রেকর্ড নেই।"
    text = f"👥 <b>ইউজার তালিকা</b>\n\n{body}"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅ ফিরে যান", callback_data="rf_back"),
         InlineKeyboardButton("❌ বন্ধ করুন", callback_data="rf_close")],
    ])
    return text, kb


@Client.on_message(filters.command("referral") & filters.private)
async def referral_admin(client, message):
    if not is_admin(message.from_user.id):
        return
    text, kb = admin_view()
    await message.reply_text(text, reply_markup=kb, parse_mode=enums.ParseMode.HTML)


@Client.on_message(filters.command("myrefer") & filters.private)
async def myrefer_cmd(client, message):
    rdb.save_name(message.from_user.id, message.from_user.first_name or str(message.from_user.id))
    text, kb = await my_view(client, message.from_user.id)
    await message.reply_text(text, reply_markup=kb, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)


@Client.on_message(filters.private & filters.text, group=-1)
async def referral_input(client, message):
    uid = message.from_user.id
    if WAIT.get(uid) != "add" or not is_admin(uid):
        raise ContinuePropagation
    text = message.text.strip()
    if text.startswith("/"):
        WAIT.pop(uid, None)
        raise ContinuePropagation
    try:
        gid = int(text)
    except ValueError:
        await message.reply_text("❗ গ্রুপ ID সংখ্যা হতে হবে। যেমন: -1001234567890")
        raise StopPropagation
    try:
        chat = await client.get_chat(gid)
        me = await client.get_me()
        m = await client.get_chat_member(gid, me.id)
        if m.status not in ADMIN_STATUSES:
            raise ValueError("not admin")
    except Exception:
        await message.reply_text("❗ গ্রুপ পাওয়া যায়নি, অথবা বট ওই গ্রুপে অ্যাডমিন নয়। বটকে অ্যাডমিন করে আবার ID দিন।")
        raise StopPropagation
    rdb.add_group(gid, chat.title or str(gid))
    WAIT.pop(uid, None)
    await message.reply_text(
        f"✅ যুক্ত হয়েছে: {chat.title}\nID: <code>{gid}</code>", parse_mode=enums.ParseMode.HTML
    )
    raise StopPropagation


async def _rf_handle(client, query):
    data = query.data
    uid = query.from_user.id

    if data == "rf_my":
        text, kb = await my_view(client, uid)
        await safe_edit(query.message, text, kb)
        return await query.answer()
    if data == "rf_copy":
        me = await client.get_me()
        link = f"https://t.me/{me.username}?start=reff_{uid}"
        await query.message.reply_text(
            f"🔗 আপনার রেফার লিংক (ট্যাপ করলে কপি হবে):\n<code>{link}</code>",
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return await query.answer("লিংক পাঠানো হয়েছে, ট্যাপ করে কপি করুন")

    if not is_admin(uid):
        return await query.answer("এটি শুধু অ্যাডমিনের জন্য।", show_alert=True)

    if data == "rf_close":
        WAIT.pop(uid, None)
        return await query.message.delete()
    if data == "rf_toggle":
        rdb.set_enabled(not rdb.is_enabled())
        text, kb = admin_view()
        await safe_edit(query.message, text, kb)
        return await query.answer("অন ✓" if rdb.is_enabled() else "অফ ✗")
    if data == "rf_back":
        WAIT.pop(uid, None)
        text, kb = admin_view()
        return await safe_edit(query.message, text, kb)
    if data == "rf_groups":
        text, kb = groups_view()
        return await safe_edit(query.message, text, kb)
    if data == "rf_users":
        text, kb = await users_view(client)
        return await safe_edit(query.message, text, kb)
    if data == "rf_add":
        WAIT[uid] = "add"
        await query.answer()
        return await query.message.reply_text("গ্রুপ ID পাঠান (যেমন -1001234567890)। বাতিল করতে যেকোনো কমান্ড দিন।")
    if data.startswith("rf_del#"):
        rdb.remove_group(int(data.split("#", 1)[1]))
        text, kb = groups_view()
        await safe_edit(query.message, text, kb)
        return await query.answer("ডিলিট হয়েছে")
    return await query.answer()


@Client.on_callback_query(filters.regex(r"^rf_"), group=-1)
async def referral_callbacks(client, query):
    await _rf_handle(client, query)
    raise StopPropagation
