import ipaddress
import secrets
import socket
import time
import uuid
from datetime import timedelta

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import select, update

import config
import limits
from accounts import digest
from arcade import setting
from db import RefreshToken, User, aware, now

SIGNED_OUT = "Please sign in again."


def signing_secret():
    secret = setting("JWT_SECRET")
    if len(secret.encode()) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 random characters. Add a longer one to .env")
    return secret


SECRET = signing_secret()


def unauthorized(message=SIGNED_OUT):
    return HTTPException(401, message)


def make_access_token(user):
    issued = int(time.time())
    claims = {
        "sub": str(user.id),
        "iat": issued,
        "exp": issued + config.ACCESS_MINUTES * 60,
        "jti": uuid.uuid4().hex,
        "role": user.role,
        "ver": user.token_version,
    }
    return jwt.encode(claims, SECRET, algorithm=config.JWT_ALGORITHM)


def read_token(token):
    if not token:
        raise unauthorized()
    try:
        return jwt.decode(
            token,
            SECRET,
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized()


def make_refresh_token(db, user, family=None):
    token = secrets.token_urlsafe(48)
    db.add(RefreshToken(
        token_hash=digest(token),
        user_id=user.id,
        family_id=family or uuid.uuid4().hex,
        token_version=user.token_version,
        expires_at=now() + timedelta(days=config.REFRESH_DAYS),
    ))
    db.commit()
    return token


def revoke_family(db, family_id):
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)).values(revoked_at=now()))
    db.commit()


def rotate_refresh_token(db, token):
    row = db.get(RefreshToken, digest(token or ""))
    if row is None or row.revoked_at is not None or aware(row.expires_at) <= now():
        raise unauthorized()
    if row.used_at is not None:
        revoke_family(db, row.family_id)
        raise unauthorized("This session was ended for your safety. Please sign in again.")
    user = db.get(User, row.user_id)
    if user is None or user.token_version != row.token_version:
        raise unauthorized()
    row.used_at = now()
    db.commit()
    return user, make_refresh_token(db, user, row.family_id)


def end_refresh_session(db, token):
    row = db.get(RefreshToken, digest(token or ""))
    if row is not None:
        revoke_family(db, row.family_id)


def revoke_player(db, user):
    user.token_version += 1
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=now()))
    db.commit()


def revoke_access_token(token):
    try:
        claims = read_token(token)
    except HTTPException:
        return
    limits.deny(claims["jti"], claims["exp"] - int(time.time()))


def player_from_token(db, token):
    claims = read_token(token)
    if limits.is_denied(claims["jti"]):
        raise unauthorized()
    user = db.get(User, int(claims["sub"])) if claims["sub"].isdigit() else None
    if user is None or claims.get("ver") != user.token_version:
        raise unauthorized()
    return user


def current_player(request: Request, db):
    return player_from_token(db, request.cookies.get(config.ACCESS_COOKIE))


_resolved = {}


def trusted_proxy(peer):
    """TRUSTED_PROXIES entries may be an IP, a network (172.16.0.0/12) or a host name (web), so the
    Docker page container can be trusted even though its IP changes on every start."""
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for entry in config.TRUSTED_PROXIES:
        try:
            if address in ipaddress.ip_network(entry, strict=False):
                return True
            continue
        except ValueError:
            pass
        cached = _resolved.get(entry)
        if cached is None or time.time() - cached[0] > 60:
            try:
                cached = (time.time(), set(socket.gethostbyname_ex(entry)[2]))
            except OSError:
                cached = (time.time(), set())
            _resolved[entry] = cached
        if peer in cached[1]:
            return True
    return False


def client_ip(request: Request):
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for", "")
    if trusted_proxy(peer) and forwarded:
        return forwarded.split(",")[-1].strip()
    return peer
