import asyncio

from app.agent import nodes


def _resume(bullets):
    return {
        "basics": {"name": "李明", "title": "后端工程师"},
        "summary": "7 年后端经验，专注高并发与分布式。",
        "experiences": [
            {"company": "A 公司", "role": "后端工程师", "start": "2021", "end": "至今", "evidence_id": "exp-0", "bullets": bullets}
        ],
        "projects": [],
        "educations": [{"school": "某大学", "major": "计算机", "degree": "本科", "start": "2014", "end": "2018"}],
        "skills": [{"name": "语言", "items": ["Java", "Kafka"]}],
        "evidence": {"exp-0": "负责支付核心链路重构，将延迟从 800ms 降至 220ms"},
    }


def _score(bullets, keywords):
    state = {"resume": _resume(bullets), "keywords": keywords}
    return asyncio.run(nodes.score(state))["score"]


def test_traceable_bullets_pass():
    result = _score(
        [{"text": "主导支付核心链路重构，将延迟从 800ms 降至 220ms", "evidence_id": "exp-0"}],
        ["Java", "Kafka", "支付"],
    )
    assert result["trace_ok"] is True
    assert result["unsupported"] == []
    assert result["min_similarity"] >= 0.30
    assert result["ats_score"] > 0


def test_invented_bullet_flagged():
    result = _score(
        [
            {"text": "主导支付核心链路重构，将延迟从 800ms 降至 220ms", "evidence_id": "exp-0"},
            {"text": "主导支付系统，性能提升 900%", "evidence_id": "exp-0"},
        ],
        ["支付"],
    )
    assert result["trace_ok"] is False
    assert len(result["unsupported"]) == 1
    assert result["trace_details"][0]["invented_numbers"] == ["900"]


def test_missing_evidence_id_flagged():
    result = _score([{"text": "主导支付核心链路重构，延迟 800ms", "evidence_id": "exp-404"}], ["支付"])
    assert result["trace_ok"] is False
    assert result["min_similarity"] == 0.0


def test_untraceable_bullets_removed_on_export(tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "output_dir", tmp_path)
    bad = "主导支付系统，性能提升 900%"
    state = {
        "resume": _resume([
            {"text": "主导支付核心链路重构，将延迟从 800ms 降至 220ms", "evidence_id": "exp-0"},
            {"text": bad, "evidence_id": "exp-0"},
        ]),
        "score": {"trace_ok": False, "unsupported": [bad], "ats_score": 50},
        "session_id": "export-test",
        "template": "modern",
    }
    result = asyncio.run(nodes.export(state))
    html = (tmp_path / result["files"]["html"]).read_text(encoding="utf-8")
    assert bad not in html
    assert any("剔除" in event["message"] for event in result["events"])