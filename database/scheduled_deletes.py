from datetime import datetime, timedelta, timezone
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from info import DATABASE_URI, DATABASE_NAME

_client = AsyncIOMotorClient(DATABASE_URI)
col = _client[DATABASE_NAME]["scheduled_deletes"]

MAX_ATTEMPTS = 5
STALE_AFTER = timedelta(minutes=10)

DONE_SINGLE = "<b>ʏᴏᴜʀ ᴠɪᴅᴇᴏ / ꜰɪʟᴇ ɪꜱ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴅᴇʟᴇᴛᴇᴅ !!</b>"
DONE_BATCH = "<b>ʏᴏᴜʀ ᴀʟʟ ᴠɪᴅᴇᴏꜱ/ꜰɪʟᴇꜱ ᴀʀᴇ ᴅᴇʟᴇᴛᴇᴅ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ !\nᴋɪɴᴅʟʏ ꜱᴇᴀʀᴄʜ ᴀɢᴀɪɴ</b>"


async def setup_indexes():
    await col.create_index([("status", 1), ("delete_at", 1)])


async def schedule(chat_id, message_id, delay_seconds, notice_id=None, notice_text=None):
    await col.insert_one({
        "chat_id": chat_id,
        "message_id": message_id,
        "notice_id": notice_id,
        "notice_text": notice_text,
        "delete_at": datetime.now(timezone.utc) + timedelta(seconds=delay_seconds),
        "status": "pending",
        "attempts": 0,
        "claimed_at": None,
    })


async def claim_due(limit=50):
    now = datetime.now(timezone.utc)
    stale = now - STALE_AFTER
    jobs = []
    for _ in range(limit):
        doc = await col.find_one_and_update(
            {
                "delete_at": {"$lte": now},
                "$or": [
                    {"status": "pending"},
                    {"status": "processing", "claimed_at": {"$lt": stale}},
                ],
            },
            {"$set": {"status": "processing", "claimed_at": now}},
            return_document=ReturnDocument.AFTER,
        )
        if not doc:
            break
        jobs.append(doc)
    return jobs


async def mark_done(job_id):
    await col.delete_one({"_id": job_id})


async def retry_later(job_id, attempts, seconds=60):
    if attempts + 1 >= MAX_ATTEMPTS:
        await col.delete_one({"_id": job_id})
        return
    await col.update_one(
        {"_id": job_id},
        {"$set": {
            "status": "pending",
            "delete_at": datetime.now(timezone.utc) + timedelta(seconds=seconds),
        },
         "$inc": {"attempts": 1}},
    )
