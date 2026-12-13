import time
from redis.asyncio import Redis


async def allow_send(redis: Redis, *, account_id: int, per_hour: int, per_day: int) -> bool:
    """Atomic app-level quota guard; provider-side limits always take precedence."""
    now = time.time()
    hour_key = f"mail-quota:{account_id}:hour:{int(now // 3600)}"
    day_key = f"mail-quota:{account_id}:day:{int(now // 86400)}"
    script = """
    local h = redis.call('INCR', KEYS[1])
    if h == 1 then redis.call('EXPIRE', KEYS[1], 3700) end
    if h > tonumber(ARGV[1]) then redis.call('DECR', KEYS[1]); return 0 end
    local d = redis.call('INCR', KEYS[2])
    if d == 1 then redis.call('EXPIRE', KEYS[2], 87000) end
    if d > tonumber(ARGV[2]) then
      redis.call('DECR', KEYS[1]); redis.call('DECR', KEYS[2]); return 0
    end
    return 1
    """
    return bool(await redis.eval(script, 2, hour_key, day_key, per_hour, per_day))
