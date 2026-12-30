import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.api_key import ApiKey
from app.models.user import User

KEY_PREFIX = "scr_"
DISPLAY_LENGTH = 10
LAST_USED_INTERVAL = timedelta(minutes=1)


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    # Keys are long random strings, so a fast unsalted hash is enough.
    return hashlib.sha256(key.encode()).hexdigest()


def get_user_for_key(key: str, db: Session) -> User | None:
    api_key = db.query(ApiKey).filter(ApiKey.key_hash == hash_key(key)).first()
    if api_key is None:
        return None

    user = db.query(User).filter(User.id == api_key.user_id).first()
    now = datetime.utcnow()
    if user and (api_key.last_used_at is None or now - api_key.last_used_at >= LAST_USED_INTERVAL):
        # An UPDATE by id is harmless if the key is revoked at the same moment.
        db.query(ApiKey).filter(ApiKey.id == api_key.id).update(
            {ApiKey.last_used_at: now}, synchronize_session=False
        )
        db.commit()
    return user
