import asyncio
import logging
from pyrogram import enums
from pyrogram.errors import (
    FloodWait, RPCError, MessageIdInvalid, MessageDeleteForbidden, PeerIdInvalid
)
from database import scheduled_deletes as sd

logger = logging.getLogger(__name__)

PERMANENT_ERRORS = (MessageIdInvalid, MessageDeleteForbidden, PeerIdInvalid)


async def run_worker(client):
    await sd.setup_indexes()
    while True:
        try:
            for job in await sd.claim_due():
                await _process(client, job)
        except Exception:
            logger.exception("deletion worker loop error")
        await asyncio.sleep(20)


async def _process(client, job):
    chat_id = job["chat_id"]
    message_id = job["message_id"]
    try:
        await client.delete_messages(chat_id, message_id)
    except PERMANENT_ERRORS:
        await sd.mark_done(job["_id"])
        return
    except FloodWait as e:
        await asyncio.sleep(e.value)
        await sd.retry_later(job["_id"], job.get("attempts", 0), seconds=10)
        return
    except RPCError:
        logger.exception("delete failed for message %s", message_id)
        await sd.retry_later(job["_id"], job.get("attempts", 0))
        return

    if job.get("notice_id"):
        try:
            await client.edit_message_text(
                chat_id,
                job["notice_id"],
                job.get("notice_text") or sd.DONE_SINGLE,
                parse_mode=enums.ParseMode.HTML,
            )
        except RPCError:
            pass
    await sd.mark_done(job["_id"])
