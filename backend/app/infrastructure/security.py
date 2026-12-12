import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt


def secret():
    value = os.environ.get("JWT_SECRET", "")
    if len(value.encode()) < 32:
        raise RuntimeError("Set JWT_SECRET to at least 32 bytes")
    return value


def password_hash(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64*1024*1024)
    return base64.b64encode(salt + digest).decode()


def verify(password, encoded):
    return hmac.compare_digest(password_hash(password, base64.b64decode(encoded)[:16]), encoded)


def issue(user_id):
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=12)}, secret(), algorithm="HS256")


def subject(token):
    return int(jwt.decode(token, secret(), algorithms=["HS256"], options={"require": ["exp", "iat", "sub"]})["sub"])
