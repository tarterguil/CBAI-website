"""
Entry point FastAPI cho Vercel & chạy local (Giai đoạn 2 — API Connect).

Endpoint chính:
- POST /api/chat
  Input : { "messages": [{"role": "user"|"assistant", "content": "..."}], "mode": "auto|pthh|tinh_toan|ly_thuyet|mindmap", "stream": false }
  Output: JSON { "reply": "...", "type": "...", "tools_used": [...], "engine_mode": "..." }
          hoặc SSE (text/event-stream) khi `stream: true`
- GET /api/health
  Kiểm tra trạng thái dịch vụ (không bao giờ trả về API key).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Iterator, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Đảm bảo import được package `api.*` cả khi chạy trên Vercel lẫn local
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

from api.graph import ask_tutor, is_deepseek_configured  # noqa: E402

# Giới hạn an toàn mặc định để kiểm soát input và tiết kiệm token
MAX_MESSAGE_LENGTH = int(os.getenv("MAX_MESSAGE_LENGTH", "1000"))
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "10"))
MAX_HISTORY_ITEM_LENGTH = int(os.getenv("MAX_HISTORY_ITEM_LENGTH", "2000"))

AllowedMode = Literal["auto", "pthh", "tinh_toan", "ly_thuyet", "mindmap"]

app = FastAPI(
    title="KHTN8 AI Tutor API",
    description="API trợ lý học tập Hóa học KHTN 8 (Chân trời sáng tạo)",
    version="1.0.0",
)

# Cấu hình CORS cơ bản cho frontend (Vercel + local dev)
_raw_origins = os.getenv("ALLOWED_ORIGINS", "*").strip()
_allowed_origins = ["*"] if _raw_origins == "*" else [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    """Một tin nhắn trong lịch sử hội thoại gửi từ frontend."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    """Dữ liệu đầu vào cho endpoint POST /api/chat."""

    messages: list[ChatMessage] = Field(..., min_length=1)
    mode: AllowedMode = "auto"
    stream: bool = False


def _sanitize_secret(text: str) -> str:
    """Ẩn mọi dấu vết API key (nếu chẳng may xuất hiện trong thông báo lỗi)."""
    cleaned = text or ""
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if api_key and len(api_key) > 6:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[REDACTED_KEY]", cleaned)
    cleaned = re.sub(r"Bearer\s+[A-Za-z0-9._-]{8,}", "Bearer [REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned


def _friendly_ai_error(err: Exception) -> tuple[int, str, str]:
    """
    Chuyển lỗi từ model AI / mạng thành thông báo thân thiện cho học sinh lớp 8.
    Trả về: (http_status, error_code, friendly_message).
    """
    err_name = type(err).__name__.lower()
    err_msg = _sanitize_secret(str(err)).lower()
    status_code = getattr(err, "status_code", None)

    # 1. Sai API key / lỗi xác thực (401)
    if status_code == 401 or "authentication" in err_name or "invalid api key" in err_msg or "incorrect api key" in err_msg:
        return (
            502,
            "invalid_api_key",
            "Kết nối AI đang gặp sự cố xác thực (API key chưa hợp lệ). Em hãy báo thầy/cô hoặc quản trị viên kiểm tra lại nhé!",
        )

    # 2. Hết hạn mức / quá tải / insufficient balance (402, 429)
    if (
        status_code in (402, 429)
        or "ratelimit" in err_name
        or "quota" in err_msg
        or "insufficient" in err_msg
        or "balance" in err_msg
        or "rate limit" in err_msg
    ):
        return (
            429,
            "quota_or_rate_limit",
            "Thầy/Cô AI đang tạm hết hạn mức hoặc có quá nhiều bạn hỏi cùng lúc. Em đợi một chút rồi thử lại nhé!",
        )

    # 3. Hết thời gian chờ (Timeout)
    if isinstance(err, TimeoutError) or "timeout" in err_name or "timed out" in err_msg:
        return (
            504,
            "timeout",
            "Thầy/Cô AI suy nghĩ hơi lâu nên bị quá thời gian chờ. Em thử gửi lại câu hỏi ngắn gọn hơn nhé!",
        )

    # 4. Lỗi kết nối mạng hoặc lỗi máy chủ AI khác
    return (
        502,
        "ai_unavailable",
        "Hiện chưa kết nối được tới máy chủ AI. Em hãy thử lại sau ít phút nhé!",
    )


def _prepare_messages(messages: list[ChatMessage]) -> tuple[str, list[dict[str, str]]]:
    """
    Kiểm tra tính hợp lệ của danh sách tin nhắn và cắt chỉ giữ N tin nhắn gần nhất để tiết kiệm token.
    """
    # Tin nhắn cuối cùng bắt buộc phải đến từ học sinh (user)
    last_msg = messages[-1]
    if last_msg.role != "user":
        raise HTTPException(
            status_code=400,
            detail="Tin nhắn cuối cùng phải là câu hỏi của học sinh (role='user').",
        )

    question = last_msg.content.strip()
    if not question:
        raise HTTPException(
            status_code=400,
            detail="Em hãy nhập câu hỏi trước khi gửi nhé!",
        )

    if len(question) > MAX_MESSAGE_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Câu hỏi hơi dài quá (tối đa {MAX_MESSAGE_LENGTH} ký tự). Em chia nhỏ câu hỏi giúp thầy/cô nhé!",
        )

    # Chỉ giữ N tin nhắn gần nhất để tiết kiệm token
    recent = messages[-MAX_HISTORY_MESSAGES:]
    trimmed_history: list[dict[str, str]] = []
    for item in recent:
        text = item.content.strip()
        if not text:
            continue
        if len(text) > MAX_HISTORY_ITEM_LENGTH:
            text = text[:MAX_HISTORY_ITEM_LENGTH] + "..."
        trimmed_history.append({"role": item.role, "content": text})

    return question, trimmed_history


def _sse_event(payload: dict[str, Any]) -> str:
    """Đóng gói một sự kiện SSE đúng chuẩn `data: {...}\\n\\n`."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _stream_answer_chunks(result: dict[str, Any]) -> Iterator[str]:
    """Phát câu trả lời qua SSE theo từng cụm nhỏ để giao diện hiển thị mượt."""
    reply = result.get("answer", "")
    category = result.get("category", "ly_thuyet")
    engine_mode = result.get("engine_mode", "unknown")
    tools_used = result.get("tools_used", [])

    yield _sse_event({
        "type": "meta",
        "category": category,
        "engine_mode": engine_mode,
        "tools_used": tools_used,
    })

    # Tách theo từng đoạn nhỏ (giữ khoảng trắng/xuống dòng) để hiển thị streaming tự nhiên
    tokens = re.findall(r"\S+\s*|\n+", reply)
    buffer = ""
    for token in tokens:
        buffer += token
        if len(buffer) >= 12 or "\n" in token:
            yield _sse_event({"type": "chunk", "content": buffer})
            buffer = ""
    if buffer:
        yield _sse_event({"type": "chunk", "content": buffer})

    yield _sse_event({
        "type": "done",
        "reply": reply,
        "category": category,
        "tools_used": tools_used,
        "engine_mode": engine_mode,
    })


@app.get("/api/health")
@app.get("/health")
def health_check() -> dict[str, Any]:
    """Kiểm tra trạng thái backend (không trả về thông tin nhạy cảm)."""
    configured = is_deepseek_configured()
    return {
        "status": "ok",
        "deepseek_configured": configured,
        "engine": "llm" if configured else "local_fallback",
        "limits": {
            "max_message_length": MAX_MESSAGE_LENGTH,
            "max_history_messages": MAX_HISTORY_MESSAGES,
        },
    }


@app.post("/api/chat")
@app.post("/chat")
def chat_endpoint(payload: ChatRequest, request: Request):
    """
    Endpoint chính nhận câu hỏi từ học sinh và gọi LangGraph giải bài KHTN 8.
    Hỗ trợ trả JSON chuẩn hoặc SSE streaming (`stream: true` hoặc `Accept: text/event-stream`).
    """
    question, history = _prepare_messages(payload.messages)

    want_stream = payload.stream or ("text/event-stream" in request.headers.get("accept", "").lower())

    try:
        result = ask_tutor(question=question, mode=payload.mode, messages=history)
    except HTTPException:
        raise
    except Exception as err:
        http_status, err_code, friendly_msg = _friendly_ai_error(err)
        if want_stream:
            def _err_stream() -> Iterator[str]:
                yield _sse_event({"type": "error", "code": err_code, "message": friendly_msg})
            return StreamingResponse(_err_stream(), media_type="text/event-stream", status_code=http_status)
        return JSONResponse(
            status_code=http_status,
            content={"error": friendly_msg, "code": err_code},
        )

    if want_stream:
        return StreamingResponse(
            _stream_answer_chunks(result),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    return {
        "reply": result.get("answer", ""),
        "type": result.get("category", "ly_thuyet"),
        "tools_used": result.get("tools_used", []),
        "engine_mode": result.get("engine_mode", "unknown"),
    }


# Phục vụ frontend tĩnh khi chạy local bằng uvicorn (trên Vercel do vercel.json xử lý)
PUBLIC_DIR = ROOT_DIR / "public"
if PUBLIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="public")
