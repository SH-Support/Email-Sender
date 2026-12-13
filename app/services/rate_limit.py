import time
from redis.asyncio import Redis


def _quota_keys(account_id: int, now: float | None = None) -> tuple[str, str]:
    current = time.time() if now is None else now
    hour_key = f"mail-quota:v2:{account_id}:hour:{int(current // 3600)}"
    day_key = f"mail-quota:v2:{account_id}:day:{int(current // 86400)}"
    return hour_key, day_key


async def allow_send(redis: Redis, *, account_id: int, per_hour: int, per_day: int) -> bool:
    """Check successful-send counters without consuming quota for an attempt."""
    hour_key, day_key = _quota_keys(account_id)
    hour_count, day_count = await redis.mget(hour_key, day_key)
    return int(hour_count or 0) < per_hour and int(day_count or 0) < per_day


async def record_send_success(
    redis: Redis, *, account_id: int, per_hour: int, per_day: int
) -> bool:
    """Atomically count a confirmed successful delivery."""
    hour_key, day_key = _quota_keys(account_id)
    script = """
    local h = tonumber(redis.call('GET', KEYS[1]) or '0')
    local d = tonumber(redis.call('GET', KEYS[2]) or '0')
    if h >= tonumber(ARGV[1]) or d >= tonumber(ARGV[2]) then
      return 0
    end
    h = redis.call('INCR', KEYS[1])
    if h == 1 then redis.call('EXPIRE', KEYS[1], 3700) end
    d = redis.call('INCR', KEYS[2])
    if d == 1 then redis.call('EXPIRE', KEYS[2], 87000) end
    return 1
    """
    return bool(await redis.eval(script, 2, hour_key, day_key, per_hour, per_day))
