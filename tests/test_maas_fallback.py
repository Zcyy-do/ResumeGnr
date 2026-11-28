import asyncio

from app.services.maas import FallbackClient, MockClient


class BrokenClient:
    async def probe(self):
        return False, "boom"

    async def extract_keywords(self, jd):
        raise RuntimeError("boom")

    async def rewrite_bullet(self, raw, role, keywords):
        raise RuntimeError("boom")

    async def polish_summary(self, profile, keywords):
        raise RuntimeError("boom")

    async def extract_profile(self, text, base=None):
        raise RuntimeError("boom")


def test_fallback_extract_keywords():
    client = FallbackClient(BrokenClient(), MockClient())
    keywords = asyncio.run(client.extract_keywords("招聘后端工程师，要求 Java、微服务、Kafka"))
    assert "Java" in keywords
    assert "boom" in (client.last_error or "")


def test_fallback_rewrite_and_profile():
    client = FallbackClient(BrokenClient(), MockClient())
    bullet = asyncio.run(client.rewrite_bullet("负责支付系统重构", "后端", ["Java"]))
    assert bullet.startswith("主导")
    profile = asyncio.run(client.extract_profile("我叫赵六，7 年后端经验，负责支付系统重构，延迟降低 50%"))
    assert profile["basics"]["name"] == "赵六"
    assert profile["years"] == 7