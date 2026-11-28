import asyncio

from app.config import settings
from app.services.maas import FallbackClient, MaasClient, MockClient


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


def test_mock_extract_profile_parses_structured_sections():
    text = """我叫李明，住在杭州，目标职位是高级后端工程师，有 7 年后端开发经验。
教育背景：2015 年至 2019 年在江城大学读计算机科学与技术本科。
工作经历：
2021 年至今在星河科技担任后端工程师，负责支付系统重构。将延迟从 800ms 降到 220ms。
2019 年至 2021 年在云图网络担任 Java 开发工程师，参与订单系统开发。
项目经历：
2023 年主导消息队列改造，引入 Kafka 削峰填谷。
技能：
后端：Java、Spring Boot、MySQL、Redis
中间件：Kafka、RocketMQ
"""
    profile = asyncio.run(MockClient().extract_profile(text))

    assert profile["basics"]["name"] == "李明"
    assert profile["basics"]["title"] == "高级后端工程师"
    assert profile["years"] == 7
    assert profile["educations"] == [
        {
            "school": "江城大学",
            "major": "计算机科学与技术",
            "degree": "本科",
            "start": "2015",
            "end": "2019",
        }
    ]
    assert [e["company"] for e in profile["experiences"]] == ["星河科技", "云图网络"]
    assert profile["experiences"][0]["end"] == "至今"
    assert profile["projects"][0]["name"] == "消息队列改造"
    assert [g["name"] for g in profile["skills"]] == ["后端", "中间件"]


def test_json_completion_prefers_json_mode_and_unwraps(monkeypatch):
    monkeypatch.setattr(settings, "maas_base_url", "http://example.com/v1")
    monkeypatch.setattr(settings, "maas_api_key", "test-key")
    client = MaasClient()
    calls = []

    async def fake_chat(prompt, system="", json_mode=False):
        calls.append(json_mode)
        if json_mode:
            raise RuntimeError("unsupported response_format")
        return '{"keywords":["Java","Kafka"]}'

    monkeypatch.setattr(client, "_chat", fake_chat)
    data = asyncio.run(client._json_completion("提取关键词"))
    asyncio.run(client._client.aclose())
    assert data == ["Java", "Kafka"]
    assert calls == [True, False]