import hashlib
import math
import time
import uuid
from datetime import datetime, timezone

import redis
from fastapi import HTTPException

import config
from arcade import setting

def connect(url):
    """REDIS_URL=memory:// keeps the counters inside this one process (the Player build: one gateway
    process, so nothing to share). Anything else is a real Redis shared by all workers."""
    if url.strip().lower() in ("memory", "memory://"):
        import fakeredis
        return fakeredis.FakeRedis(decode_responses=True)
    return redis.Redis.from_url(url, decode_responses=True)


client = connect(setting("REDIS_URL"))
clock = time.time


def too_many(wait, message="Too many tries. Please wait a moment."):
    wait = max(1, math.ceil(wait))
    return HTTPException(429, f"{message} Try again in {wait} seconds.", headers={"Retry-After": str(wait)})


def key(rule, who):
    return f"rl:{rule}:" + hashlib.sha256(str(who).lower().encode()).hexdigest()[:32]


def wait_time(rule, who):
    size, window = config.LIMITS[rule]
    name, moment = key(rule, who), clock()
    client.zremrangebyscore(name, 0, moment - window)
    if client.zcard(name) < size:
        return 0
    oldest = client.zrange(name, 0, 0, withscores=True)
    return (oldest[0][1] + window - moment) if oldest else 1


def check(rule, who):
    wait = wait_time(rule, who)
    if wait > 0:
        raise too_many(wait)


def hit(rule, who):
    _, window = config.LIMITS[rule]
    name, moment = key(rule, who), clock()
    with client.pipeline() as pipe:
        pipe.zadd(name, {uuid.uuid4().hex: moment})
        pipe.expire(name, window)
        pipe.execute()


def take(rule, who):
    check(rule, who)
    hit(rule, who)


def clear(rule, who):
    client.delete(key(rule, who))


def deny(jti, seconds):
    if seconds > 0:
        client.setex(f"deny:{jti}", int(seconds) + 1, "1")


def is_denied(jti):
    return client.exists(f"deny:{jti}") == 1


def budget_key(player_id):
    day = datetime.fromtimestamp(clock(), timezone.utc).strftime("%Y-%m-%d")
    return f"budget:{player_id}:{day}"


def tokens_left(player_id):
    used = int(client.get(budget_key(player_id)) or 0)
    return max(0, config.DAILY_TOKEN_BUDGET - used)


def spend_tokens(player_id, tokens):
    name = budget_key(player_id)
    with client.pipeline() as pipe:
        pipe.incrby(name, int(tokens))
        pipe.expire(name, 2 * 86400)
        pipe.execute()


def check_model_budget(player_id):
    if tokens_left(player_id) <= 0:
        raise HTTPException(429, "You have used today's AI budget. Come back tomorrow.", headers={"Retry-After": str(seconds_to_midnight())})


def seconds_to_midnight():
    moment = clock()
    return max(1, 86400 - int(moment) % 86400)
