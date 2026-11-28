from app.services.compare import compare_resumes


def _resume(summary, bullets, skills):
    return {
        "summary": summary,
        "experiences": [{"company": "A 公司", "bullets": [{"text": b} for b in bullets]}],
        "projects": [],
        "skills": [{"name": "语言", "items": skills}],
    }


def test_compare_added_removed_and_skills():
    left = _resume("旧简介", ["负责支付重构", "主导订单改造"], ["Java", "Redis"])
    right = _resume("新简介", ["负责支付重构", "新增风控建设"], ["Java", "Kafka"])
    diff = compare_resumes(left, right)
    assert diff["summary"]["changed"] is True
    assert [b["text"] for b in diff["bullets"]["added"]] == ["新增风控建设"]
    assert [b["text"] for b in diff["bullets"]["removed"]] == ["主导订单改造"]
    assert diff["bullets"]["kept"] == 1
    assert diff["skills"]["added"] == ["Kafka"]
    assert diff["skills"]["removed"] == ["Redis"]


def test_compare_identical():
    resume = _resume("s", ["a"], ["Java"])
    diff = compare_resumes(resume, resume)
    assert diff["summary"]["changed"] is False
    assert diff["bullets"]["added"] == []
    assert diff["bullets"]["removed"] == []