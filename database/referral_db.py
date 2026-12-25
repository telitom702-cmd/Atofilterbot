import datetime
import pymongo
from info import DATABASE_URI, DATABASE_NAME

_client = pymongo.MongoClient(DATABASE_URI)
_db = _client[DATABASE_NAME]
settings_col = _db["referral_settings"]
groups_col = _db["referral_groups"]
records_col = _db["referral_records"]
names_col = _db["referral_names"]

EXPIRY = datetime.timedelta(days=30)


def is_enabled():
    doc = settings_col.find_one({"_id": "config"})
    return bool(doc and doc.get("enabled"))


def set_enabled(value):
    settings_col.update_one({"_id": "config"}, {"$set": {"enabled": bool(value)}}, upsert=True)


def get_groups():
    return list(groups_col.find({}, {"_id": 0}))


def add_group(group_id, title):
    groups_col.update_one({"group_id": group_id}, {"$set": {"title": title}}, upsert=True)


def remove_group(group_id):
    groups_col.delete_one({"group_id": group_id})


def save_name(user_id, name):
    names_col.update_one({"user_id": user_id}, {"$set": {"name": name}}, upsert=True)


def get_name(user_id):
    doc = names_col.find_one({"user_id": user_id})
    return doc["name"] if doc else str(user_id)


def get_record(referred_id):
    return records_col.find_one({"referred_id": referred_id})


def create_referral(referrer_id, referred_id):
    if get_record(referred_id):
        return False
    records_col.insert_one({
        "referrer_id": referrer_id,
        "referred_id": referred_id,
        "status": "pending",
        "activated_at": None,
    })
    return True


def activate(referred_id):
    records_col.update_one(
        {"referred_id": referred_id, "status": "pending"},
        {"$set": {"status": "active", "activated_at": datetime.datetime.utcnow()}},
    )


def cancel(referred_id):
    records_col.update_one({"referred_id": referred_id}, {"$set": {"status": "cancelled"}})


def get_referrals_of(referrer_id):
    return list(records_col.find({"referrer_id": referrer_id}))


def all_referrers():
    return records_col.distinct("referrer_id")


def active_expiry(referrer_id):
    """সক্রিয় রেফারগুলোর মধ্যে সবচেয়ে দেরির মেয়াদ শেষের তারিখ, না থাকলে None।"""
    now = datetime.datetime.utcnow()
    best = None
    for rec in records_col.find({"referrer_id": referrer_id, "status": "active"}):
        activated = rec.get("activated_at")
        if not activated:
            continue
        expires = activated + EXPIRY
        if expires > now and (best is None or expires > best):
            best = expires
    return best
