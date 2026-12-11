import json

import pytest

ENV_NAMES = (
    "MAAS_BASE_URL",
    "HUAWEI_MAAS_BASE_URL",
    "HUAWEI_MAAS_URL",
    "MAAS_API_URL",
    "MAAS_API_KEY",
    "HUAWEI_MAAS_API_KEY",
    "MAAS_MODEL",
    "HUAWEI_MAAS_MODEL",
    "MAAS_MODEL_ID",
)


def _clear_maas(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_maas_not_configured(monkeypatch):
    _clear_maas(monkeypatch)
    from app.config import maas_config_status, maas_configured

    assert maas_configured() is False
    assert maas_config_status() == {"base_url": False, "api_key": False, "model": False}


def test_sample_mode_has_no_biology_nodes():
    from app.mapgen import extract_candidates

    nodes, edges = extract_candidates(
        [
            "第1页：蒸腾作用是指水分以水蒸气形式从植物体散失到大气中的过程。",
            "第2页：气孔是植物蒸腾失水的门户，也是气体交换的窗口。",
        ]
    )
    assert nodes == []
    assert edges == []


def test_verify_candidates_drops_bad_page_and_quote():
    from app.mapgen import verify_candidates

    pages = [
        "苹果富含维生素。",
        "蒸腾作用通过气孔散失水分。",
    ]
    raw_nodes = [
        {"title": "蒸腾作用", "ability_goal": "能说明蒸腾作用的过程", "page_no": 2, "evidence_quote": "蒸腾作用通过气孔散失水分"},
        {"title": "页码越界", "ability_goal": "能说明", "page_no": 9, "evidence_quote": "随便一句"},
        {"title": "引文不符", "ability_goal": "能说明", "page_no": 1, "evidence_quote": "这句话不在第一页"},
    ]
    raw_edges = [
        {"from_title": "蒸腾作用", "to_title": "页码越界"},
        {"from_title": "蒸腾作用", "to_title": "引文不符"},
    ]

    nodes, edges, stats = verify_candidates(pages, raw_nodes, raw_edges)

    assert [n["title"] for n in nodes] == ["蒸腾作用"]
    assert nodes[0]["evidence_verified"] is True
    assert nodes[0]["page_no"] == 2
    assert stats["verified"] == 1
    assert stats["dropped"] == 2
    assert edges == []
    assert stats["edges_kept"] == 0


def test_verify_candidates_keeps_valid_edge():
    from app.mapgen import verify_candidates

    pages = ["气孔是蒸腾失水的门户。", "蒸腾作用受光照与湿度影响。"]
    raw_nodes = [
        {"title": "气孔", "ability_goal": "能说出气孔的作用", "page_no": 1, "evidence_quote": "气孔是蒸腾失水的门户"},
        {"title": "蒸腾作用", "ability_goal": "能说明蒸腾作用的影响因素", "page_no": 2, "evidence_quote": "蒸腾作用受光照与湿度影响"},
    ]

    nodes, edges, stats = verify_candidates(pages, raw_nodes, [{"from_title": "气孔", "to_title": "蒸腾作用"}])

    assert len(nodes) == 2
    assert len(edges) == 1
    assert stats["edges_kept"] == 1


def test_call_maas_parses_openai_json(monkeypatch):
    _clear_maas(monkeypatch)
    monkeypatch.setenv("MAAS_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("MAAS_API_KEY", "unit-test-key")
    monkeypatch.setenv("MAAS_MODEL", "unit-test-model")

    from app import maas

    payload = {
        "nodes": [{"title": "甲", "ability_goal": "能甲", "page_no": 1, "evidence_quote": "第一页"}],
        "edges": [],
    }

    class Resp:
        status_code = 200

        def json(self):
            content = "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"
            return {"choices": [{"message": {"content": content}}]}

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["auth"] = headers.get("Authorization")
        return Resp()

    monkeypatch.setattr(maas.httpx, "post", fake_post)

    nodes, edges = maas.call_maas(["第一页"])
    assert nodes[0]["title"] == "甲"
    assert edges == []
    assert captured["url"] == "http://127.0.0.1:9/v1/chat/completions"
    assert captured["auth"] == "Bearer unit-test-key"


def test_call_maas_http_error(monkeypatch):
    _clear_maas(monkeypatch)
    monkeypatch.setenv("MAAS_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("MAAS_API_KEY", "unit-test-key")
    monkeypatch.setenv("MAAS_MODEL", "unit-test-model")

    from app import maas

    class Resp:
        status_code = 500

        def json(self):
            return {}

    monkeypatch.setattr(maas.httpx, "post", lambda *args, **kwargs: Resp())

    with pytest.raises(maas.MaasError):
        maas.call_maas(["第一页"])


def test_call_maas_missing_config(monkeypatch):
    _clear_maas(monkeypatch)
    from app import maas

    with pytest.raises(maas.MaasError):
        maas.call_maas(["第一页"])