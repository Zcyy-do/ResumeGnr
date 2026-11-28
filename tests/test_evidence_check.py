from app.services.evidence_check import check_bullet, similarity


def test_rewrite_keeps_facts_passes():
    ok, sim, invented = check_bullet(
        "主导支付核心链路重构，延迟从 800ms 降至 220ms",
        "负责支付核心链路重构，延迟从 800ms 降至 220ms",
    )
    assert ok is True
    assert sim >= 0.30
    assert invented == []


def test_invented_number_blocked():
    ok, sim, invented = check_bullet("主导支付系统，性能提升 500%", "负责支付系统重构，延迟降低 30%")
    assert ok is False
    assert "500" in invented


def test_irrelevant_text_blocked():
    ok, sim, invented = check_bullet("完全无关的市场营销增长方案", "负责支付系统重构，延迟降低 30%")
    assert ok is False
    assert invented == []


def test_best_line_selected_from_block():
    block = "负责前端页面开发\n主导支付网关重构，将延迟从 800ms 降至 220ms"
    ok, sim, invented = check_bullet("主导支付网关重构，延迟从 800ms 降至 220ms", block)
    assert ok is True
    assert invented == []
    assert sim > 0.8


def test_similarity_bounds():
    assert similarity("abc", "abc") > 0.9
    assert similarity("abc", "xyz") == 0.0


def test_substring_number_not_accepted():
    ok, _, invented = check_bullet(
        "主导支付系统，延迟从 1800ms 降至 220ms",
        "负责支付系统，延迟从 800ms 降至 220ms",
    )
    assert ok is False
    assert "1800" in invented