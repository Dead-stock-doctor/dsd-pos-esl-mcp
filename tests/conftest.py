import pytest
from fakeredis import FakeAsyncRedis

from dsd_common import redis_client


@pytest.fixture(autouse=True)
async def redis():
    r = FakeAsyncRedis(decode_responses=True)
    redis_client.set_redis(r)
    yield r
    redis_client.set_redis(None)
    await r.aclose()
