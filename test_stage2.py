"""
Script kiểm thử Giai đoạn 2 — API Connect (api/index.py, vercel.json).
Chạy trực tiếp: python test_stage2.py
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient

from api.index import MAX_HISTORY_MESSAGES, MAX_MESSAGE_LENGTH, app

client = TestClient(app)


def test_health_and_cors() -> None:
    print("=== 1. KIỂM THỬ /api/health VÀ CORS ===")
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "DEEPSEEK_API_KEY" not in res.text
    print(f"[PASS] /api/health -> {data}")

    preflight = client.options(
        "/api/chat",
        headers={
            "Origin": "https://example.vercel.app",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code in (200, 204)
    assert preflight.headers.get("access-control-allow-origin") == "*"
    print("[PASS] CORS preflight hoạt động đúng")


def test_chat_json_and_stream() -> None:
    print("\n=== 2. KIỂM THỬ POST /api/chat (JSON & SSE STREAM) ===")

    # 1. JSON mode: tính toán
    res1 = client.post(
        "/api/chat",
        json={
            "messages": [{"role": "user", "content": "Tính thể tích của 0,5 mol khí CO2 ở điều kiện chuẩn"}],
            "mode": "auto",
        },
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["type"] == "tinh_toan"
    assert "12,4" in body1["reply"]
    print(f"[PASS] JSON /api/chat (tinh_toan): type={body1['type']}")

    # 2. JSON mode: cân bằng PTHH với mode="pthh"
    res2 = client.post(
        "/api/chat",
        json={
            "messages": [{"role": "user", "content": "Fe + O2 -> Fe3O4"}],
            "mode": "pthh",
        },
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["type"] == "pthh"
    assert "3Fe + 2O₂ → Fe₃O₄" in body2["reply"]
    print(f"[PASS] JSON /api/chat (pthh): type={body2['type']}")

    # 3. SSE streaming mode
    res3 = client.post(
        "/api/chat",
        json={
            "messages": [{"role": "user", "content": "Tạo mind map bài 8 Acid"}],
            "mode": "mindmap",
            "stream": True,
        },
    )
    assert res3.status_code == 200
    assert "text/event-stream" in res3.headers.get("content-type", "")
    lines = [ln for ln in res3.text.splitlines() if ln.startswith("data: ")]
    events = [json.loads(ln[6:]) for ln in lines]
    event_types = [ev["type"] for ev in events]
    assert event_types[0] == "meta"
    assert "chunk" in event_types
    assert event_types[-1] == "done"
    assert "Acid" in events[-1]["reply"]
    print(f"[PASS] SSE stream /api/chat: nhận {len(events)} events (meta -> chunk -> done)")


def test_limits_and_validation() -> None:
    print("\n=== 3. KIỂM THỬ GIỚI HẠN & VALIDATION INPUT ===")

    # Tin nhắn rỗng
    r_empty = client.post("/api/chat", json={"messages": []})
    assert r_empty.status_code == 422

    # Tin nhắn cuối không phải user
    r_role = client.post(
        "/api/chat",
        json={"messages": [{"role": "assistant", "content": "Chào em"}]},
    )
    assert r_role.status_code == 400

    # Tin nhắn quá dài
    r_long = client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "a" * (MAX_MESSAGE_LENGTH + 1)}]},
    )
    assert r_long.status_code == 400
    assert "tối đa" in r_long.json()["detail"].lower()
    print(f"[PASS] Chặn tin nhắn rỗng, sai role, và vượt quá {MAX_MESSAGE_LENGTH} ký tự")

    # Cắt lịch sử chỉ giữ MAX_HISTORY_MESSAGES tin gần nhất
    many_messages = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"Tin nhắn {i}"}
        for i in range(MAX_HISTORY_MESSAGES + 5)
    ]
    many_messages.append({"role": "user", "content": "Acid là gì?"})

    captured: dict[str, object] = {}

    def fake_ask(question: str, mode: str = "auto", messages=None):
        captured["messages"] = messages
        return {"answer": "OK", "category": "ly_thuyet", "tools_used": [], "engine_mode": "llm"}

    with patch("api.index.ask_tutor", side_effect=fake_ask):
        r_hist = client.post("/api/chat", json={"messages": many_messages})
        assert r_hist.status_code == 200
        assert len(captured["messages"]) == MAX_HISTORY_MESSAGES
    print(f"[PASS] Giới hạn lịch sử chỉ gửi {MAX_HISTORY_MESSAGES} tin gần nhất")


def test_error_handling_and_secret_safety() -> None:
    print("\n=== 4. KIỂM THỬ XỬ LÝ LỖI AI & KHÔNG LỘ API KEY ===")

    class FakeAuthenticationError(Exception):
        status_code = 401

    class FakeRateLimitError(Exception):
        status_code = 429

    # 1. Key sai (401) kèm chuỗi key giả trong exception -> không được lộ ra response
    with patch("api.index.ask_tutor", side_effect=FakeAuthenticationError("Invalid API key sk-secret1234567890abcdef")):
        r_auth = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Mol là gì?"}]})
        assert r_auth.status_code == 502
        assert "sk-secret" not in r_auth.text
        assert r_auth.json()["code"] == "invalid_api_key"

    # 2. Hết hạn mức / quá tải (429)
    with patch("api.index.ask_tutor", side_effect=FakeRateLimitError("Rate limit exceeded")):
        r_quota = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Mol là gì?"}]})
        assert r_quota.status_code == 429
        assert r_quota.json()["code"] == "quota_or_rate_limit"

    # 3. Timeout
    with patch("api.index.ask_tutor", side_effect=TimeoutError("Request timed out")):
        r_timeout = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Mol là gì?"}]})
        assert r_timeout.status_code == 504
        assert r_timeout.json()["code"] == "timeout"

    print("[PASS] Lỗi key sai / hết hạn mức / timeout trả thông báo thân thiện và không lộ key")


def test_vercel_config() -> None:
    print("\n=== 5. KIỂM THỬ VERCEL.JSON ===")
    cfg = json.loads(Path("vercel.json").read_text(encoding="utf-8"))
    assert cfg["version"] == 2
    srcs = [b["src"] for b in cfg["builds"]]
    assert "api/index.py" in srcs
    assert "public/**" in srcs
    route_srcs = [r["src"] for r in cfg["routes"]]
    assert "/api/(.*)" in route_srcs
    print("[PASS] vercel.json hợp lệ, route /api/* -> api/index.py và phục vụ public/")


if __name__ == "__main__":
    test_health_and_cors()
    test_chat_json_and_stream()
    test_limits_and_validation()
    test_error_handling_and_secret_safety()
    test_vercel_config()
    print("\n[PASS] Toàn bộ kiểm thử Giai đoạn 2 đã đạt!")
