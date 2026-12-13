import time
from redis.asyncio import Redis


def _quota_keys(account_id: int, now: float | None = None) -> tuple[str, str]:
    current = time.time() if now is None else now
    hour_key = f"mail-quota:v2:{account_id}:hour:{int(current // 3600)}"
    day_key = f"mail-quota:v2:{account_id}:day:{int(current // 86400)}"
    return hour_key, day_key


async def seconds_until_quota_reset(
    redis: Redis, *, account_id: int, per_hour: int, per_day: int,
    now: float | None = None,
) -> int:
    """Return the reset time for the quota window that is actually exhausted."""
    current = time.time() if now is None else now
    hour_key, day_key = _quota_keys(account_id, current)
    hour_count, day_count = await redis.mget(hour_key, day_key)
    if int(day_count or 0) >= per_day:
        reset_at = (int(current // 86400) + 1) * 86400
    else:
        reset_at = (int(current // 3600) + 1) * 3600
    return max(1, int(reset_at - current))

async def reserve_send_slot(
    redis: Redis, *, account_id: int, per_hour: int, per_day: int
) -> bool:
    """Atomically reserve one provider attempt before sending.

    Attempts (including uncertain outcomes) consume quota. This prevents
    concurrent workers from passing a check and exceeding the configured cap.
    """
    if per_hour < 1 or per_day < 1:
        return False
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
