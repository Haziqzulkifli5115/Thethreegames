import hashlib
import re
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

import config
from db import RefreshToken, ResetToken, Result, User, aware, now

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))
LOGIN_FAILED = "Email or password is wrong."
RESET_FAILED = "This reset link is invalid or has expired. Ask for a new one."


class AccountError(Exception):
    def __init__(self, message, status=400, code="bad_input"):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def clean_email(email):
    try:
        return validate_email((email or "").strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise AccountError("Type a real email address.")


def check_username(username):
    username = (username or "").strip()
    if not re.fullmatch(config.USERNAME_PATTERN, username):
        raise AccountError("Usernames are 3 to 20 characters: letters, numbers and underscore only.")
    lowered = username.lower()
    if lowered in config.RESERVED_NAMES:
        raise AccountError("That username is reserved. Pick another.")
    if any(part in lowered for part in config.OFFENSIVE_PARTS):
        raise AccountError("Pick a different username.")
    return username


def check_password(password, email, username):
    password = password or ""
    if len(password) < config.MIN_PASSWORD:
        raise AccountError(f"Passwords need at least {config.MIN_PASSWORD} characters.")
    if len(password) > config.MAX_PASSWORD:
        raise AccountError(f"Passwords can have at most {config.MAX_PASSWORD} characters.")
    if password.lower() in config.COMMON_PASSWORDS:
        raise AccountError("That password is too common. Pick something harder to guess.")
    if password.lower() in {(email or "").lower(), (username or "").lower()}:
        raise AccountError("Your password cannot be the same as your email or username.")
    return password


def check_again(password, again):
    if not secrets.compare_digest((password or "").encode(), (again or "").encode()):
        raise AccountError("The two passwords do not match.")


def verify(stored_hash, password):
    try:
        return hasher.verify(stored_hash, password or "")
    except (VerificationError, InvalidHashError):
        return False


def find_by_email(db, email):
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def register(db, email, username, password, again):
    email = clean_email(email)
    username = check_username(username)
    check_password(password, email, username)
    check_again(password, again)
    user = User(email=email, username=username, password_hash=hasher.hash(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError("That email or username is taken.", 409, "taken")
    db.refresh(user)
    return user


def login(db, email, password):
    try:
        email = clean_email(email)
    except AccountError:
        verify(DUMMY_HASH, password)
        raise AccountError(LOGIN_FAILED, 401, "login_failed")
    user = find_by_email(db, email)
    if user is None:
        verify(DUMMY_HASH, password)
        raise AccountError(LOGIN_FAILED, 401, "login_failed")
    if not verify(user.password_hash, password):
        raise AccountError(LOGIN_FAILED, 401, "login_failed")
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(password)
        db.commit()
    return user


def request_reset(db, email):
    try:
        email = clean_email(email)
    except AccountError:
        return None
    user = find_by_email(db, email)
    if user is None:
        return None
    db.execute(delete(ResetToken).where(ResetToken.user_id == user.id, ResetToken.used_at.is_(None)))
    token = secrets.token_urlsafe(32)
    db.add(ResetToken(token_hash=digest(token), user_id=user.id, expires_at=now() + timedelta(minutes=config.RESET_MINUTES)))
    db.commit()
    return user.email, token


def reset_password(db, token, new_password, again):
    row = db.get(ResetToken, digest(token or ""))
    if row is None or row.used_at is not None or aware(row.expires_at) <= now():
        raise AccountError(RESET_FAILED, 400, "reset_failed")
    user = db.get(User, row.user_id)
    if user is None:
        raise AccountError(RESET_FAILED, 400, "reset_failed")
    check_password(new_password, user.email, user.username)
    check_again(new_password, again)
    user.password_hash = hasher.hash(new_password)
    user.token_version += 1
    row.used_at = now()
    db.commit()
    return user


def change_password(db, user, current, new_password, again):
    if not verify(user.password_hash, current):
        raise AccountError("Your current password is wrong.", 403, "wrong_password")
    check_password(new_password, user.email, user.username)
    check_again(new_password, again)
    user.password_hash = hasher.hash(new_password)
    user.token_version += 1
    db.commit()
    return user


def change_username(db, user, current, new_username):
    if not verify(user.password_hash, current):
        raise AccountError("Your current password is wrong.", 403, "wrong_password")
    user.username = check_username(new_username)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError("That username is taken.", 409, "taken")
    return user


def delete_account(db, user, password):
    if not verify(user.password_hash, password):
        raise AccountError("Your password is wrong.", 403, "wrong_password")
    db.execute(delete(ResetToken).where(ResetToken.user_id == user.id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.execute(delete(Result).where(Result.user_id == user.id))
    db.delete(user)
    db.commit()


def public(user):
    return {"username": user.username, "game_id": user.game_id, "role": user.role}
