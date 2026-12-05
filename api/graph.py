"""
Định nghĩa LangGraph cho KHTN8 AI Tutor (Giai đoạn 1).

Kiến trúc 5 node theo read.md:
1. classify   — phân loại câu hỏi (pthh / tinh_toan / ly_thuyet / mindmap / ngoai_pham_vi)
2. solve_chem — giải bài PTHH và bài tập tính toán (gọi tool Python trong tools.py)
3. explain    — giải thích lý thuyết KHTN 8 (hoặc nhắc nhẹ nếu ngoài phạm vi)
4. mindmap    — sinh sơ đồ tư duy dạng Markdown phân cấp
5. format     — chuẩn hóa câu trả lời cuối (chỉ số dưới đẹp, giữ nguyên số liệu chính xác)

Hỗ trợ 2 chế độ:
- Có `DEEPSEEK_API_KEY` hợp lệ: dùng `ChatOpenAI` (DeepSeek / OpenRouter) kết hợp tool calling.
- Chưa có API key (test local ở Giai đoạn 1): tự động dùng chế độ xử lý cục bộ kết hợp
  đầy đủ 5 node LangGraph và gọi trực tiếp các hàm tính toán chính xác trong `tools.py`.
"""

from __future__ import annotations

import os
import re
from typing import Any, Literal, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from api.prompts import (
    CLASSIFY_PROMPT,
    EXPLAIN_PROMPT,
    MINDMAP_PROMPT,
    OUT_OF_SCOPE_PROMPT,
    PTHH_PROMPT,
    SYSTEM_PROMPT,
    TINH_TOAN_PROMPT,
)
from api.tools import (
    CHEM_TOOLS,
    can_bang_pthh,
    khoi_luong_mol,
    lam_tron_hoc_duong,
    tinh_khoi_luong,
    tinh_mol,
    tinh_mol_tu_the_tich_khi,
    tinh_nong_do_mol,
    tinh_nong_do_phan_tram,
    tinh_the_tich_khi,
    tinh_ti_khoi,
    to_subscript,
)

# Nạp biến môi trường từ .env (nếu có)
load_dotenv()

QuestionCategory = Literal["pthh", "tinh_toan", "ly_thuyet", "mindmap", "ngoai_pham_vi"]

# Ánh xạ tên tool -> đối tượng tool để thực thi khi LLM gọi
_TOOL_BY_NAME = {t.name: t for t in CHEM_TOOLS}

# Danh sách công thức hóa học phổ biến lớp 8 để format chỉ số dưới an toàn
_COMMON_FORMULAS_RE = re.compile(
    r"\b("
    r"H2O|H2SO4|H2SO3|H2S|H2CO3|H3PO4|HNO3|HCl|HF|"
    r"NaOH|KOH|Ca\(OH\)2|Ba\(OH\)2|Mg\(OH\)2|Fe\(OH\)2|Fe\(OH\)3|Al\(OH\)3|Cu\(OH\)2|Zn\(OH\)2|"
    r"Na2O|K2O|CaO|BaO|MgO|ZnO|Al2O3|FeO|Fe2O3|Fe3O4|CuO|Cu2O|CO2|CO|SO2|SO3|NO2|N2O5|P2O5|SiO2|"
    r"NaCl|KCl|CaCl2|MgCl2|BaCl2|ZnCl2|AlCl3|FeCl2|FeCl3|CuCl2|AgCl|NH4Cl|"
    r"Na2SO4|K2SO4|CaSO4|MgSO4|BaSO4|ZnSO4|Al2\(SO4\)3|FeSO4|Fe2\(SO4\)3|CuSO4|"
    r"Na2CO3|K2CO3|CaCO3|MgCO3|BaCO3|NaHCO3|Ca\(HCO3\)2|"
    r"NaNO3|KNO3|Ca\(NO3\)2|AgNO3|Cu\(NO3\)2|Fe\(NO3\)2|Fe\(NO3\)3|Al\(NO3\)3|NH4NO3|"
    r"KMnO4|K2MnO4|MnO2|KClO3|NH3|CH4|C2H4|C2H2|H2O2|H2|O2|N2|Cl2|Br2|I2"
    r")\b"
)


class TutorState(TypedDict, total=False):
    """Trạng thái truyền qua các node trong LangGraph."""

    question: str
    messages: list[dict[str, str]]
    mode: str  # "auto" | "pthh" | "tinh_toan" | "ly_thuyet" | "mindmap"
    category: QuestionCategory
    draft_answer: str
    final_answer: str
    tools_used: list[str]
    engine_mode: str  # "llm" hoặc "local_fallback"


def is_deepseek_configured() -> bool:
    """Kiểm tra đã cấu hình DEEPSEEK_API_KEY hợp lệ trong biến môi trường chưa."""
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    return bool(api_key and not api_key.startswith("<"))


def _get_llm(with_tools: bool = False):
    """Khởi tạo ChatOpenAI từ biến môi trường nếu có API key hợp lệ; trả về None nếu chưa cấu hình."""
    if not is_deepseek_configured():
        return None

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    from langchain_openai import ChatOpenAI

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
    timeout = float(os.getenv("DEEPSEEK_TIMEOUT", "30"))

    llm = ChatOpenAI(
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=0.2,
        timeout=timeout,
    )
    return llm.bind_tools(CHEM_TOOLS) if with_tools else llm


def _to_float(num_str: str) -> float:
    """Chuyển chuỗi số kiểu Việt Nam (dấu phẩy hoặc dấu chấm) sang float."""
    return float(num_str.replace(",", "."))


def _fmt_num(val: float, digits: int = 2) -> str:
    """Định dạng số làm tròn cho học sinh (ROUND_HALF_UP, bỏ .00 nếu là số nguyên)."""
    rounded = lam_tron_hoc_duong(val, digits)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.{digits}f}".rstrip("0").rstrip(".") .replace(".", ",")


def _build_history_messages(state: TutorState) -> list[BaseMessage]:
    """Chuyển lịch sử hội thoại (giới hạn N tin gần nhất) sang danh sách message của LangChain."""
    max_history = max(1, int(os.getenv("MAX_HISTORY_MESSAGES", "10")))
    history = state.get("messages") or []
    result: list[BaseMessage] = []
    for msg in history[-max_history:]:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if not content:
            continue
        if role == "assistant":
            result.append(AIMessage(content=content))
        elif role == "user":
            result.append(HumanMessage(content=content))
    if not result or not isinstance(result[-1], HumanMessage) or result[-1].content != state["question"]:
        result.append(HumanMessage(content=state["question"]))
    return result


# ==============================================================================
# CÁC HÀM PHÂN LOẠI & XỬ LÝ CỤC BỘ (CHẠY ĐƯỢC NGAY KHI CHƯA CÓ API KEY)
# ==============================================================================

def _classify_rule_based(question: str) -> QuestionCategory:
    """Phân loại câu hỏi bằng luật từ khóa (dùng khi chạy local chưa có API key)."""
    q = question.lower().strip()

    # 1. Mind map
    if any(k in q for k in ("mind map", "mindmap", "sơ đồ tư duy", "so do tu duy")):
        return "mindmap"

    # 2. Ngoài phạm vi rõ ràng
    out_keywords = (
        "thời tiết", "bóng đá", "nấu ăn", "lập trình", "python", "javascript", "html",
        "đạo hàm", "tích phân", "lịch sử", "địa lý", "ngữ văn", "tiếng anh",
        "este", "lipit", "peptit", "polime", "thăng bằng electron", "số oxi hóa",
        "brønsted", "bronsted", "hằng số cân bằng", "viết đoạn văn",
    )
    if any(k in q for k in out_keywords):
        return "ngoai_pham_vi"

    # 3. Bài tập tính toán (kiểm tra trước PTHH vì có bài "tính ... theo PTHH")
    calc_keywords = (
        "tính số mol", "tính mol", "tính khối lượng", "khối lượng mol", "phân tử khối",
        "tính thể tích", "thể tích khí", "nồng độ mol", "nồng độ phần trăm",
        "tỉ khối", "c%", "cm =", "c_m", "bao nhiêu gam", "bao nhiêu mol", "bao nhiêu lít",
        "tính m", "tính n", "tính v", "tính nồng độ",
    )
    has_number = bool(re.search(r"\d", q))
    if any(k in q for k in calc_keywords) or (
        has_number and any(u in q for u in (" g ", " gam", " mol", " lít", " l ", " ml", " m ", "%"))
    ):
        return "tinh_toan"

    # 4. Cân bằng / viết PTHH
    has_arrow = bool(re.search(r"(?:->|=>|→|⟶|=)", question))
    if has_arrow or any(k in q for k in ("cân bằng", "can bang", "pthh", "phương trình hóa học", "phuong trinh hoa hoc")):
        return "pthh"

    # 5. Lý thuyết KHTN 8
    chem8_keywords = (
        "mol", "dung dịch", "nồng độ", "bảo toàn khối lượng", "phản ứng", "tốc độ",
        "xúc tác", "acid", "axit", "base", "bazơ", "bazo", "kiềm", "thang ph", "ph ",
        "oxide", "oxit", "muối", "hóa trị", "quỳ tím", "phenolphthalein", "chỉ thị",
        "khtn 8", "hóa 8", "chất khí", "24,79", "24.79", "trung hòa", "kim loại",
    )
    if any(k in q for k in chem8_keywords):
        return "ly_thuyet"

    return "ngoai_pham_vi"


def _extract_equation(question: str) -> str | None:
    """Trích xuất biểu thức phương trình hóa học từ câu hỏi."""
    cleaned = question.strip()
    # Tìm đoạn có dạng "Chất + Chất -> Chất + Chất"
    m = re.search(
        r"([A-Za-z0-9()\[\]₀-₉.\s]+(?:\+\s*[A-Za-z0-9()\[\]₀-₉.\s]+)*\s*(?:-->|==>|->|=>|→|⟶|=)\s*"
        r"[A-Za-z0-9()\[\]₀-₉.\s]+(?:\+\s*[A-Za-z0-9()\[\]₀-₉.\s]+)*)",
        cleaned,
    )
    if not m:
        return None
    eq = m.group(1).strip()
    # Loại bỏ các từ tiếng Việt lọt vào đầu chuỗi (ví dụ "Cân bằng PTHH: Fe + O2 -> Fe3O4")
    if ":" in eq:
        eq = eq.split(":", 1)[1].strip()
    eq = re.sub(
        r"^(?:cân bằng|pthh|phương trình hóa học|phương trình|viết|giải|sau|là)\s+",
        "",
        eq,
        flags=re.IGNORECASE,
    ).strip()
    return eq


def _solve_pthh_local(question: str) -> tuple[str, list[str]]:
    """Giải cân bằng PTHH cục bộ bằng hàm can_bang_pthh trong tools.py."""
    eq = _extract_equation(question)
    if not eq:
        return (
            "Thầy/Cô chưa thấy rõ hai vế của phương trình hóa học trong câu hỏi.\n"
            "Em hãy viết theo mẫu: `Fe + O2 -> Fe3O4` hoặc `Al + HCl -> AlCl3 + H2` để thầy/cô cân bằng chính xác nhé!",
            [],
        )

    try:
        res = can_bang_pthh(eq)
    except ValueError as err:
        return (
            f"Không thể cân bằng phương trình `{eq}`: {err}\n"
            "Em kiểm tra lại công thức các chất ở hai vế nhé!",
            ["can_bang_pthh"],
        )

    kiem_tra_lines = [f"- Nguyên tố **{nt}**: {so_luong} (bằng nhau)" for nt, so_luong in res["kiem_tra_nguyen_to"].items()]
    kiem_tra_str = "\n".join(kiem_tra_lines)
    answer = (
        f"### ⚖️ Hướng dẫn cân bằng phương trình hóa học\n\n"
        f"**Bước 1 – Sơ đồ phản ứng:**\n"
        f"{eq}\n\n"
        f"**Bước 2 – Kiểm tra số nguyên tử từng nguyên tố ở hai vế:**\n"
        f"{kiem_tra_str}\n\n"
        f"**Bước 3 – Phương trình hóa học đã cân bằng:**\n"
        f"**{res['phuong_trinh_dep']}**"
    )
    return answer, ["can_bang_pthh"]


def _extract_formula_from_text(text: str) -> str | None:
    """Tìm công thức hóa học có khả năng hợp lệ trong câu hỏi."""
    candidates = re.findall(r"\b[A-Z][A-Za-z0-9()₀-₉.·]*\b", text)
    # Loại bỏ các từ viết tắt đơn vị hoặc từ không phải công thức
    skip = {"L", "M", "V", "C", "CM", "PTHH", "ĐKC", "DKC", "CTST", "KHTN", "AI", "pH"}
    for cand in candidates:
        if cand in skip:
            continue
        try:
            khoi_luong_mol(cand)
            return cand
        except ValueError:
            continue
    return None


def _solve_calc_local(question: str) -> tuple[str, list[str]]:
    """Giải các dạng bài tập tính toán cơ bản KHTN 8 bằng tools.py khi chạy local."""
    q = question.lower()
    tools_used: list[str] = []

    # Dạng 0: Tính khối lượng chất tan từ C% và m_dd (m_ct = C% × m_dd / 100)
    if ("c%" in q or "%" in q) and ("chất tan" in q or "tính khối lượng" in q):
        pct_m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", q)
        m_dd_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\s+dung dịch", q)
        if pct_m and m_dd_m:
            c_pct = _to_float(pct_m.group(1))
            m_dd = _to_float(m_dd_m.group(1))
            m_ct = (c_pct * m_dd) / 100.0
            return (
                f"### 🧮 Tính khối lượng chất tan từ C%\n\n"
                f"**Tóm tắt:** `C% = {_fmt_num(c_pct)}%`; `m_dd = {_fmt_num(m_dd)} g`\n\n"
                f"**Lời giải:**\n"
                f"- Công thức: `m_ct = (C% × m_dd) / 100%`\n"
                f"- Thay số: `m_ct = ({_fmt_num(c_pct)} × {_fmt_num(m_dd)}) / 100 = {_fmt_num(m_ct)} g`\n\n"
                f"**Đáp số:** **{_fmt_num(m_ct)} g**",
                tools_used,
            )

    # Dạng 1: Tính nồng độ phần trăm C% (khi có khối lượng chất tan và khối lượng dung dịch hoặc nước)
    if "c%" in q or "nồng độ phần trăm" in q:
        m_ct_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\s+(?:chất tan|muối|nacl|đường|cu?so4|naoh|hcl|h2so4|[A-Z][A-Za-z0-9()]*)", question, re.IGNORECASE)
        m_dd_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\s+dung dịch", q)
        m_nuoc_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\s+(?:nước|h2o)", q)

        nums = [_to_float(x) for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)", q)]
        if m_ct_match and m_dd_match:
            m_ct = _to_float(m_ct_match.group(1))
            m_dd = _to_float(m_dd_match.group(1))
            res = tinh_nong_do_phan_tram(m_ct, m_dd)
            tools_used.append("tinh_nong_do_phan_tram")
            return (
                f"### 🧮 Bài giải tính nồng độ phần trăm\n\n"
                f"**Tóm tắt:** `m_ct = {_fmt_num(m_ct)} g`; `m_dd = {_fmt_num(m_dd)} g`\n\n"
                f"**Lời giải:**\n"
                f"- Công thức: `C% = (m_ct / m_dd) × 100%`\n"
                f"- Thay số: `C% = ({_fmt_num(m_ct)} / {_fmt_num(m_dd)}) × 100% = {_fmt_num(res['C_phan_tram'])}%`\n\n"
                f"**Đáp số:** **{_fmt_num(res['C_phan_tram'])}%**",
                tools_used,
            )
        if len(nums) >= 2 and m_nuoc_match:
            m_ct = nums[0]
            m_nuoc = _to_float(m_nuoc_match.group(1))
            m_dd = m_ct + m_nuoc
            res = tinh_nong_do_phan_tram(m_ct, m_dd)
            tools_used.append("tinh_nong_do_phan_tram")
            return (
                f"### 🧮 Bài giải tính nồng độ phần trăm\n\n"
                f"**Tóm tắt:** `m_ct = {_fmt_num(m_ct)} g`; `m_nước = {_fmt_num(m_nuoc)} g`\n\n"
                f"**Lời giải:**\n"
                f"1. Khối lượng dung dịch: `m_dd = m_ct + m_nước = {_fmt_num(m_ct)} + {_fmt_num(m_nuoc)} = {_fmt_num(m_dd)} g`\n"
                f"2. Nồng độ phần trăm: `C% = (m_ct / m_dd) × 100% = ({_fmt_num(m_ct)} / {_fmt_num(m_dd)}) × 100% = {_fmt_num(res['C_phan_tram'])}%`\n\n"
                f"**Đáp số:** **{_fmt_num(res['C_phan_tram'])}%**",
                tools_used,
            )

    # Dạng 2: Tính nồng độ mol C_M
    if "nồng độ mol" in q or "cm" in q or "c_m" in q:
        v_lit_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|l\b)", q)
        v_ml_m = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", q)
        V = None
        v_note = ""
        if v_lit_m:
            V = _to_float(v_lit_m.group(1))
        elif v_ml_m:
            v_ml = _to_float(v_ml_m.group(1))
            V = v_ml / 1000.0
            v_note = f"- Đổi thể tích: `V = {_fmt_num(v_ml, 2)} mL = {_fmt_num(V, 4)} L`\n"

        n_m = re.search(r"(\d+(?:[.,]\d+)?)\s*mol\b", q)
        m_g_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\b", q)
        formula = _extract_formula_from_text(question)

        if V and n_m:
            n = _to_float(n_m.group(1))
            res_cm = tinh_nong_do_mol(n, V)
            tools_used.append("tinh_nong_do_mol")
            return (
                f"### 💧 Bài giải tính nồng độ mol\n\n"
                f"**Lời giải:**\n"
                f"{v_note}"
                f"- Công thức: `C_M = n / V`\n"
                f"- Thay số: `C_M = {_fmt_num(n, 4)} / {_fmt_num(V, 4)} = {_fmt_num(res_cm['CM'])} M`\n\n"
                f"**Đáp số:** **{_fmt_num(res_cm['CM'])} M (mol/L)**",
                tools_used,
            )
        if V and m_g_m and formula:
            m_val = _to_float(m_g_m.group(1))
            res_M = khoi_luong_mol(formula)
            res_n = tinh_mol(m_val, res_M["M"])
            res_cm = tinh_nong_do_mol(res_n["n"], V)
            tools_used.extend(["khoi_luong_mol", "tinh_mol", "tinh_nong_do_mol"])
            return (
                f"### 💧 Bài giải tính nồng độ mol\n\n"
                f"**Lời giải:**\n"
                f"{v_note}"
                f"- {res_M['chi_tiet']}\n"
                f"- Số mol {to_subscript(formula)}: `n = m / M = {_fmt_num(m_val)} / {_fmt_num(res_M['M'])} = {_fmt_num(res_n['n'], 4)} mol`\n"
                f"- Nồng độ mol: `C_M = n / V = {_fmt_num(res_n['n'], 4)} / {_fmt_num(V, 4)} = {_fmt_num(res_cm['CM'])} M`\n\n"
                f"**Đáp số:** **{_fmt_num(res_cm['CM'])} M (mol/L)**",
                tools_used,
            )

    # Dạng 3: Tính thể tích khí ở đkc (24,79 L/mol)
    if "thể tích" in q:
        n_m = re.search(r"(\d+(?:[.,]\d+)?)\s*mol\b", q)
        m_g_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\b", q)
        formula = _extract_formula_from_text(question)

        if n_m:
            n = _to_float(n_m.group(1))
            res_v = tinh_the_tich_khi(n)
            tools_used.append("tinh_the_tich_khi")
            return (
                f"### 🧮 Tính thể tích chất khí ở điều kiện chuẩn (25 °C, 1 bar)\n\n"
                f"- Công thức: `V = n × 24,79`\n"
                f"- Thay số: `V = {_fmt_num(n, 4)} × 24,79 = {_fmt_num(res_v['V'])} L`\n\n"
                f"**Đáp số:** **{_fmt_num(res_v['V'])} L**",
                tools_used,
            )
        if m_g_m and formula:
            m_val = _to_float(m_g_m.group(1))
            res_M = khoi_luong_mol(formula)
            res_n = tinh_mol(m_val, res_M["M"])
            res_v = tinh_the_tich_khi(res_n["n"])
            tools_used.extend(["khoi_luong_mol", "tinh_mol", "tinh_the_tich_khi"])
            return (
                f"### 🧮 Tính thể tích chất khí ở điều kiện chuẩn (25 °C, 1 bar)\n\n"
                f"1. {res_M['chi_tiet']}\n"
                f"2. Số mol {to_subscript(formula)}: `n = m / M = {_fmt_num(m_val)} / {_fmt_num(res_M['M'])} = {_fmt_num(res_n['n'], 4)} mol`\n"
                f"3. Thể tích khí ở đkc: `V = n × 24,79 = {_fmt_num(res_n['n'], 4)} × 24,79 = {_fmt_num(res_v['V'])} L`\n\n"
                f"**Đáp số:** **{_fmt_num(res_v['V'])} L**",
                tools_used,
            )

    # Dạng 4: Tính tỉ khối chất khí
    if "tỉ khối" in q:
        formulas = re.findall(r"\b[A-Z][A-Za-z0-9()₀-₉]*\b", question)
        valid_formulas = []
        for f in formulas:
            if f in {"KHTN", "AI", "M"}:
                continue
            try:
                khoi_luong_mol(f)
                valid_formulas.append(f)
            except ValueError:
                pass
        if valid_formulas:
            m_a = khoi_luong_mol(valid_formulas[0])
            tools_used.append("khoi_luong_mol")
            if "không khí" in q or len(valid_formulas) == 1:
                res_d = tinh_ti_khoi(m_a["M"], None)
                tools_used.append("tinh_ti_khoi")
                return (
                    f"### 🧮 Tính tỉ khối chất khí so với không khí\n\n"
                    f"1. {m_a['chi_tiet']}\n"
                    f"2. Công thức: `d_A/kk = M_A / 29`\n"
                    f"3. Thay số: `d = {_fmt_num(m_a['M'])} / 29 ≈ {_fmt_num(res_d['ti_khoi'])}`\n\n"
                    f"**Kết luận:** {res_d['chi_tiet']}",
                    tools_used,
                )
            m_b = khoi_luong_mol(valid_formulas[1])
            res_d = tinh_ti_khoi(m_a["M"], m_b["M"])
            tools_used.append("tinh_ti_khoi")
            return (
                f"### 🧮 Tính tỉ khối giữa hai chất khí\n\n"
                f"1. {m_a['chi_tiet']}; {m_b['chi_tiet']}\n"
                f"2. Công thức: `d_A/B = M_A / M_B`\n"
                f"3. Thay số: `d = {_fmt_num(m_a['M'])} / {_fmt_num(m_b['M'])} ≈ {_fmt_num(res_d['ti_khoi'])}`\n\n"
                f"**Kết luận:** {res_d['chi_tiet']}",
                tools_used,
            )

    # Dạng 5: Tính số mol (từ khối lượng hoặc từ thể tích đkc)
    if "mol" in q and ("tính khối lượng" not in q):
        m_g_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:g|gam)\b", q)
        v_lit_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|l\b)", q)
        formula = _extract_formula_from_text(question)

        if m_g_m and formula:
            m_val = _to_float(m_g_m.group(1))
            res_M = khoi_luong_mol(formula)
            res_n = tinh_mol(m_val, res_M["M"])
            tools_used.extend(["khoi_luong_mol", "tinh_mol"])
            return (
                f"### 🧮 Bài giải tính số mol\n\n"
                f"1. {res_M['chi_tiet']}\n"
                f"2. Công thức tính số mol: `n = m / M`\n"
                f"3. Thay số: `n = {_fmt_num(m_val)} / {_fmt_num(res_M['M'])} = {_fmt_num(res_n['n'], 4)} mol`\n\n"
                f"**Đáp số:** **{_fmt_num(res_n['n'], 2)} mol**",
                tools_used,
            )
        if v_lit_m:
            v_val = _to_float(v_lit_m.group(1))
            res_n = tinh_mol_tu_the_tich_khi(v_val)
            tools_used.append("tinh_mol_tu_the_tich_khi")
            return (
                f"### 🧮 Tính số mol chất khí ở điều kiện chuẩn (25 °C, 1 bar)\n\n"
                f"- Công thức: `n = V / 24,79`\n"
                f"- Thay số: `n = {_fmt_num(v_val)} / 24,79 = {_fmt_num(res_n['n'], 4)} mol`\n\n"
                f"**Đáp số:** **{_fmt_num(res_n['n'], 2)} mol**",
                tools_used,
            )

    # Dạng 6: Tính khối lượng mol M
    if ("khối lượng mol" in q or "phân tử khối" in q) and _extract_formula_from_text(question):
        formula = _extract_formula_from_text(question)
        assert formula is not None
        res_M = khoi_luong_mol(formula)
        tools_used.append("khoi_luong_mol")
        return (
            f"### 🧮 Tính khối lượng mol của {to_subscript(formula)}\n\n"
            f"- {res_M['chi_tiet']}\n\n"
            f"**Đáp số:** **M = {_fmt_num(res_M['M'])} g/mol**",
            tools_used,
        )

    # Dạng 7: Tính khối lượng m = n × M
    if "khối lượng" in q:
        n_m = re.search(r"(\d+(?:[.,]\d+)?)\s*mol\b", q)
        formula = _extract_formula_from_text(question)
        if n_m and formula:
            n_val = _to_float(n_m.group(1))
            res_M = khoi_luong_mol(formula)
            res_m = tinh_khoi_luong(n_val, res_M["M"])
            tools_used.extend(["khoi_luong_mol", "tinh_khoi_luong"])
            return (
                f"### 🧮 Bài giải tính khối lượng\n\n"
                f"1. {res_M['chi_tiet']}\n"
                f"2. Công thức: `m = n × M`\n"
                f"3. Thay số: `m = {_fmt_num(n_val, 4)} × {_fmt_num(res_M['M'])} = {_fmt_num(res_m['m'])} g`\n\n"
                f"**Đáp số:** **{_fmt_num(res_m['m'])} g**",
                tools_used,
            )

    return (
        "Bài toán này có nhiều bước hoặc cách diễn đạt mở rộng cần mô hình DeepSeek (Giai đoạn 2) để phân tích đề bài chi tiết. "
        "Ở chế độ test local, em hãy cung cấp dữ kiện rõ đơn vị (g, mol, L, mL) và công thức chất nhé!",
        tools_used,
    )


def _explain_local(question: str) -> str:
    """Giải thích lý thuyết cơ bản KHTN 8 (CTST) khi chạy local chưa có API key."""
    q = question.lower()
    if "bảo toàn khối lượng" in q or "bài 5" in q:
        return (
            "### ⚖️ Định luật bảo toàn khối lượng (Bài 5 – KHTN 8 CTST)\n\n"
            "1. **Nội dung:** Trong một phản ứng hóa học, **tổng khối lượng của các chất sản phẩm bằng tổng khối lượng của các chất tham gia phản ứng**.\n"
            "2. **Công thức:** Nếu `A + B → C + D` thì `m_A + m_B = m_C + m_D`.\n"
            "3. **Giải thích:** Số nguyên tử của mỗi nguyên tố trước và sau phản ứng được giữ nguyên, chỉ thay đổi cách liên kết.\n"
            "4. **Mẹo nhớ:** *Biết khối lượng của (n − 1) chất trong phản ứng có n chất thì luôn tìm được khối lượng chất còn lại.*"
        )
    if "tốc độ phản ứng" in q or "xúc tác" in q or "bài 7" in q:
        return (
            "### ⚡ Tốc độ phản ứng và chất xúc tác (Bài 7 – KHTN 8 CTST)\n\n"
            "1. **Tốc độ phản ứng:** Mức độ nhanh hay chậm của một phản ứng hóa học.\n"
            "2. **Các yếu tố ảnh hưởng:**\n"
            "   - **Nồng độ:** Nồng độ chất tham gia tăng → tốc độ phản ứng tăng.\n"
            "   - **Nhiệt độ:** Tăng nhiệt độ → các hạt chuyển động nhanh hơn → phản ứng nhanh hơn.\n"
            "   - **Diện tích bề mặt tiếp xúc:** Nghiền nhỏ chất rắn → diện tích tiếp xúc tăng → phản ứng nhanh hơn.\n"
            "   - **Chất xúc tác:** Chất làm **tăng tốc độ phản ứng** nhưng **không bị tiêu hao** sau phản ứng (VD: MnO2 xúc tác phân hủy H2O2).\n"
            "3. **Mẹo nhớ:** *Muốn phản ứng nhanh hơn: tăng nhiệt độ, tăng nồng độ, tán nhỏ chất rắn hoặc thêm chất xúc tác.*"
        )
    if "oxide" in q or "oxit" in q or "bài 10" in q:
        return (
            "### 🧪 Lý thuyết trọng tâm: Oxide (Bài 10 – KHTN 8 CTST)\n\n"
            "1. **Khái niệm:** Oxide là hợp chất của 2 nguyên tố, trong đó có một nguyên tố là **oxygen (O)**.\n"
            "2. **Phân loại theo KHTN 8:**\n"
            "   - **Oxide base:** thường là oxide của kim loại, tác dụng với acid tạo muối + nước (VD: CaO, CuO, Fe2O3).\n"
            "   - **Oxide acid:** thường là oxide của phi kim, tác dụng với dung dịch base tạo muối + nước (VD: CO2, SO2, P2O5).\n"
            "   - **Oxide lưỡng tính:** Al2O3, ZnO (tác dụng được với cả acid và base).\n"
            "   - **Oxide trung tính:** CO, NO (không tác dụng với acid, base, nước).\n"
            "3. **Mẹo nhớ:** *Đọc công thức oxide luôn có nguyên tố O đứng sau.*"
        )
    if "base" in q or "bazơ" in q or "bazo" in q or re.search(r"\bph\b", q) or "bài 9" in q:
        return (
            "### 🧪 Lý thuyết trọng tâm: Base và thang pH (Bài 9 – KHTN 8 CTST)\n\n"
            "1. **Khái niệm:** Base là hợp chất mà phân tử gồm một nguyên tử kim loại liên kết với một hay nhiều nhóm hydroxide (-OH). Base tan trong nước gọi là **kiềm** (NaOH, KOH, Ba(OH)2, Ca(OH)2).\n"
            "2. **Thang pH (từ 0 đến 14):**\n"
            "   - `pH < 7`: môi trường acid (quỳ tím hóa đỏ).\n"
            "   - `pH = 7`: môi trường trung tính (nước tinh khiết).\n"
            "   - `pH > 7`: môi trường base/kiềm (quỳ tím hóa xanh, phenolphthalein không màu hóa hồng).\n"
            "3. **Ví dụ:** NaOH, nước vôi trong Ca(OH)2.\n"
            "4. **Mẹo nhớ:** *Kiềm hóa xanh quỳ tím, hóa hồng phenolphthalein; pH càng lớn tính kiềm càng mạnh.*"
        )
    if "acid" in q or "axit" in q or "bài 8" in q:
        return (
            "### 🧪 Lý thuyết trọng tâm: Acid (Bài 8 – KHTN 8 CTST)\n\n"
            "1. **Khái niệm:** Acid là những hợp chất trong phân tử có nguyên tử **hydrogen** liên kết với **gốc acid**. Khi tan trong nước, acid tạo ra ion H⁺.\n"
            "2. **Tính chất đặc trưng:**\n"
            "   - Làm giấy **quỳ tím hóa đỏ**.\n"
            "   - Tác dụng với một số kim loại (Mg, Al, Zn, Fe...) tạo muối và giải phóng khí H2↑ (trừ Cu, Ag...).\n"
            "   - Tác dụng với base tạo thành **muối và nước** (phản ứng trung hòa).\n"
            "3. **Ví dụ:** HCl (hydrochloric acid), H2SO4 (sulfuric acid), giấm ăn (CH3COOH), chanh (citric acid).\n"
            "4. **Mẹo nhớ:** *Acid làm quỳ hóa đỏ – vị chua đặc trưng (nhưng không được nếm hóa chất thí nghiệm!).*"
        )
    if "muối" in q or "bài 11" in q:
        return (
            "### 🧪 Lý thuyết trọng tâm: Muối (Bài 11 – KHTN 8 CTST)\n\n"
            "1. **Khái niệm:** Muối là hợp chất được tạo thành khi thay thế ion H⁺ trong acid bằng ion kim loại (hoặc ion ammonium NH4⁺).\n"
            "2. **Ví dụ quen thuộc:** NaCl (muối ăn), CaCO3 (đá vôi), CuSO4, KNO3.\n"
            "3. **Tính chất hóa học cơ bản:** Tác dụng với kim loại mạnh hơn, dung dịch acid, dung dịch base hoặc dung dịch muối khác (khi có kết tủa hoặc khí tạo thành).\n"
            "4. **Mẹo nhớ:** *Tên muối = Tên kim loại (kèm hóa trị nếu nhiều hóa trị) + tên gốc acid.*"
        )
    if "tốc độ phản ứng" in q or "xúc tác" in q or "bài 7" in q:
        return (
            "### ⚡ Tốc độ phản ứng và chất xúc tác (Bài 7 – KHTN 8 CTST)\n\n"
            "1. **Tốc độ phản ứng:** Mức độ nhanh hay chậm của một phản ứng hóa học.\n"
            "2. **Các yếu tố ảnh hưởng:**\n"
            "   - **Nồng độ:** Nồng độ chất tham gia tăng → tốc độ phản ứng tăng.\n"
            "   - **Nhiệt độ:** Tăng nhiệt độ → các hạt chuyển động nhanh hơn → phản ứng nhanh hơn.\n"
            "   - **Diện tích bề mặt tiếp xúc:** Nghiền nhỏ chất rắn → diện tích tiếp xúc tăng → phản ứng nhanh hơn.\n"
            "   - **Chất xúc tác:** Chất làm **tăng tốc độ phản ứng** nhưng **không bị tiêu hao** sau phản ứng (VD: MnO2 xúc tác phân hủy H2O2).\n"
            "3. **Mẹo nhớ:** *Muốn phản ứng nhanh hơn: tăng nhiệt độ, tăng nồng độ, tán nhỏ chất rắn hoặc thêm chất xúc tác.*"
        )
    if "dung dịch" in q or "độ tan" in q or "nồng độ" in q or "bài 4" in q:
        return (
            "### 💧 Dung dịch và nồng độ (Bài 4 – KHTN 8 CTST)\n\n"
            "1. **Dung dịch:** Hỗn hợp đồng nhất của **dung môi** (thường là nước) và **chất tan**.\n"
            "2. **Độ tan (S):** Số gam chất đó tan được trong 100 g nước để tạo dung dịch bão hòa ở nhiệt độ xác định.\n"
            "3. **Hai công thức nồng độ trọng tâm:**\n"
            "   - Nồng độ phần trăm: `C% = (m_ct / m_dd) × 100%` (với `m_dd = m_ct + m_dm`).\n"
            "   - Nồng độ mol: `C_M = n / V` (với `V` tính bằng lít, `L`).\n"
            "4. **Mẹo nhớ:** *Nhớ đổi thể tích từ mL sang L (chia 1000) trước khi tính C_M.*"
        )
    if "mol" in q or "tỉ khối" in q or "24,79" in q or "bài 3" in q:
        return (
            "### 🧮 Mol và tỉ khối chất khí (Bài 3 – KHTN 8 CTST)\n\n"
            "1. **Mol:** Lượng chất chứa 6,022 × 10²³ hạt vi mô (hằng số Avogadro).\n"
            "2. **Công thức cần nhớ:**\n"
            "   - `n = m / M` và `m = n × M`.\n"
            "   - Thể tích khí ở **điều kiện chuẩn (25 °C, 1 bar)**: `V = n × 24,79 (L)`.\n"
            "   - Tỉ khối chất khí: `d_A/B = M_A / M_B` và `d_A/kk = M_A / 29`.\n"
            "3. **Mẹo nhớ:** *Ở KHTN 8 CTST dùng 24,79 L/mol (không dùng 22,4).*"
        )
    return (
        "### 📘 Gợi ý lý thuyết KHTN 8 (CTST)\n\n"
        "Chủ đề em hỏi thuộc chương trình Hóa học KHTN 8 (Bài 3–11). Khi kết nối DeepSeek API ở Giai đoạn 2, "
        "Thầy/Cô AI sẽ giải thích chi tiết mọi câu hỏi mở rộng theo từng bài học cụ thể."
    )


def _mindmap_local(question: str) -> str:
    """Sinh mind map Markdown phân cấp mẫu theo chủ đề KHTN 8 khi chạy local."""
    q = question.lower()
    if "acid" in q or "axit" in q or "bài 8" in q:
        return (
            "# Bài 8: Acid (KHTN 8 - CTST)\n"
            "## Khái niệm\n"
            "- Phân tử gồm H liên kết với gốc acid\n"
            "- Tan trong nước tạo ion H⁺\n"
            "## Ví dụ & Tên gọi\n"
            "- HCl: Hydrochloric acid\n"
            "- H2SO4: Sulfuric acid\n"
            "- CH3COOH: Acetic acid (giấm ăn)\n"
            "## Tính chất hóa học\n"
            "- Làm quỳ tím hóa đỏ\n"
            "- Tác dụng với kim loại (Mg, Zn, Fe, Al...) → Muối + H2↑\n"
            "- Tác dụng với base → Muối + H2O (phản ứng trung hòa)\n"
            "## Ứng dụng & An toàn\n"
            "- Sản xuất phân bón, ắc quy, tẩy rửa\n"
            "- Pha loãng acid đặc: đổ từ từ acid vào nước"
        )
    if "base" in q or "bazơ" in q or "ph" in q or "bài 9" in q:
        return (
            "# Bài 9: Base và Thang pH (KHTN 8 - CTST)\n"
            "## Base\n"
            "- Kim loại + nhóm (-OH)\n"
            "- Kiềm (base tan): NaOH, KOH, Ba(OH)2, Ca(OH)2\n"
            "- Base không tan: Cu(OH)2, Fe(OH)3, Mg(OH)2\n"
            "## Tính chất của dung dịch kiềm\n"
            "- Quỳ tím → xanh\n"
            "- Phenolphthalein → hồng\n"
            "- Tác dụng với acid → Muối + H2O\n"
            "## Thang pH (0 → 14)\n"
            "- pH < 7: Môi trường acid\n"
            "- pH = 7: Môi trường trung tính\n"
            "- pH > 7: Môi trường base (kiềm)"
        )
    return (
        "# Ôn tập Hóa học KHTN 8 (Bài 3 → Bài 11)\n"
        "## Đại lượng & Công thức (Bài 3 - 4)\n"
        "- n = m / M (mol)\n"
        "- V_khí (đkc) = n × 24,79 (L)\n"
        "- C_M = n / V (M)\n"
        "- C% = (m_ct / m_dd) × 100%\n"
        "## Phản ứng hóa học (Bài 5 - 7)\n"
        "- Định luật bảo toàn khối lượng\n"
        "- Cân bằng PTHH\n"
        "- Tốc độ phản ứng & chất xúc tác\n"
        "## Các hợp chất vô cơ (Bài 8 - 11)\n"
        "- Acid (H⁺)\n"
        "- Base (-OH) & Thang pH\n"
        "- Oxide (Oxide acid, Oxide base)\n"
        "- Muối"
    )


# ==============================================================================
# 5 NODE CỦA LANGGRAPH
# ==============================================================================

def node_classify(state: TutorState) -> dict[str, Any]:
    """Node 1: Phân loại câu hỏi của học sinh."""
    mode = (state.get("mode") or "auto").strip().lower()
    if mode in ("pthh", "tinh_toan", "ly_thuyet", "mindmap"):
        return {"category": mode, "tools_used": []}

    question = state["question"]
    llm = _get_llm(with_tools=False)
    if llm is None:
        return {
            "category": _classify_rule_based(question),
            "tools_used": [],
            "engine_mode": "local_fallback",
        }

    resp = llm.invoke([
        SystemMessage(content=CLASSIFY_PROMPT),
        HumanMessage(content=question),
    ])
    raw = str(resp.content).strip().lower()
    valid: tuple[QuestionCategory, ...] = (
        "pthh",
        "tinh_toan",
        "ly_thuyet",
        "mindmap",
        "ngoai_pham_vi",
    )
    category: QuestionCategory = "ly_thuyet"
    for label in valid:
        if label in raw:
            category = label
            break

    return {
        "category": category,
        "tools_used": [],
        "engine_mode": "llm",
    }


def node_solve_chem(state: TutorState) -> dict[str, Any]:
    """Node 2: Giải bài PTHH hoặc bài toán tính toán, có gọi tool Python chính xác."""
    question = state["question"]
    category = state.get("category", "tinh_toan")
    llm = _get_llm(with_tools=True)

    if llm is None:
        if category == "pthh":
            ans, used = _solve_pthh_local(question)
        else:
            ans, used = _solve_calc_local(question)
        return {"draft_answer": ans, "tools_used": used, "engine_mode": "local_fallback"}

    task_prompt = PTHH_PROMPT if category == "pthh" else TINH_TOAN_PROMPT
    messages: list[BaseMessage] = [
        SystemMessage(content=f"{SYSTEM_PROMPT}\n\n{task_prompt}"),
        *_build_history_messages(state),
    ]
    tools_used: list[str] = []

    # Vòng lặp gọi tool tối đa 6 lần để AI luôn tính toán bằng Python
    for _ in range(6):
        ai_msg = llm.invoke(messages)
        messages.append(ai_msg)
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        if not tool_calls:
            return {
                "draft_answer": str(ai_msg.content),
                "tools_used": tools_used,
                "engine_mode": "llm",
            }
        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc["args"]
            tool_obj = _TOOL_BY_NAME.get(tool_name)
            if tool_obj is None:
                output = {"error": f"Không tìm thấy công cụ '{tool_name}'."}
            else:
                output = tool_obj.invoke(tool_args)
                tools_used.append(tool_name)
            messages.append(
                ToolMessage(content=str(output), tool_call_id=tc["id"])
            )

    # Nếu quá số vòng tool, yêu cầu tổng hợp câu trả lời cuối
    final_msg = llm.invoke(messages)
    return {
        "draft_answer": str(final_msg.content),
        "tools_used": tools_used,
        "engine_mode": "llm",
    }


def node_explain(state: TutorState) -> dict[str, Any]:
    """Node 3: Giải thích lý thuyết KHTN 8 hoặc nhắc nhẹ nếu ngoài phạm vi."""
    category = state.get("category", "ly_thuyet")
    if category == "ngoai_pham_vi":
        return {"draft_answer": OUT_OF_SCOPE_PROMPT}

    question = state["question"]
    llm = _get_llm(with_tools=False)
    if llm is None:
        return {"draft_answer": _explain_local(question), "engine_mode": "local_fallback"}

    messages: list[BaseMessage] = [
        SystemMessage(content=f"{SYSTEM_PROMPT}\n\n{EXPLAIN_PROMPT}"),
        *_build_history_messages(state),
    ]
    resp = llm.invoke(messages)
    return {"draft_answer": str(resp.content), "engine_mode": "llm"}


def node_mindmap(state: TutorState) -> dict[str, Any]:
    """Node 4: Sinh mind map dạng Markdown phân cấp."""
    question = state["question"]
    llm = _get_llm(with_tools=False)
    if llm is None:
        return {"draft_answer": _mindmap_local(question), "engine_mode": "local_fallback"}

    messages: list[BaseMessage] = [
        SystemMessage(content=f"{SYSTEM_PROMPT}\n\n{MINDMAP_PROMPT}"),
        *_build_history_messages(state),
    ]
    resp = llm.invoke(messages)
    return {"draft_answer": str(resp.content), "engine_mode": "llm"}


def node_format(state: TutorState) -> dict[str, Any]:
    """Node 5: Chuẩn hóa câu trả lời cuối (chỉ số dưới đẹp, giữ nguyên số liệu chính xác)."""
    draft = (state.get("draft_answer") or "").strip()
    category = state.get("category", "ly_thuyet")

    # Giữ nguyên cấu trúc markdown gọn gàng cho mindmap, chỉ làm đẹp công thức hóa học quen thuộc
    formatted = _COMMON_FORMULAS_RE.sub(lambda m: to_subscript(m.group(1)), draft)
    if category == "mindmap":
        # Bỏ hàng rào ```markdown nếu LLM bọc thừa
        formatted = re.sub(r"^```(?:markdown|md)?\s*\n", "", formatted)
        formatted = re.sub(r"\n```\s*$", "", formatted)

    return {"final_answer": formatted}


def _route_after_classify(state: TutorState) -> str:
    """Điều hướng sau node classify."""
    category = state.get("category", "ly_thuyet")
    if category in ("pthh", "tinh_toan"):
        return "solve_chem"
    if category == "mindmap":
        return "mindmap"
    return "explain"


def build_graph():
    """Xây dựng và biên dịch LangGraph 5 node cho KHTN8 AI Tutor."""
    workflow = StateGraph(TutorState)

    workflow.add_node("classify", node_classify)
    workflow.add_node("solve_chem", node_solve_chem)
    workflow.add_node("explain", node_explain)
    workflow.add_node("mindmap", node_mindmap)
    workflow.add_node("format", node_format)

    workflow.add_edge(START, "classify")
    workflow.add_conditional_edges(
        "classify",
        _route_after_classify,
        {
            "solve_chem": "solve_chem",
            "explain": "explain",
            "mindmap": "mindmap",
        },
    )
    workflow.add_edge("solve_chem", "format")
    workflow.add_edge("explain", "format")
    workflow.add_edge("mindmap", "format")
    workflow.add_edge("format", END)

    return workflow.compile()


# Graph dùng chung cho local test và API endpoint (Giai đoạn 2)
chem_graph = build_graph()


def ask_tutor(question: str, mode: str = "auto", messages: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Hàm tiện ích gọi graph với 1 câu hỏi và trả về kết quả đầy đủ."""
    result = chem_graph.invoke({
        "question": question,
        "mode": mode,
        "messages": messages or [],
    })
    return {
        "question": question,
        "category": result.get("category"),
        "answer": result.get("final_answer", ""),
        "tools_used": result.get("tools_used", []),
        "engine_mode": result.get("engine_mode", "unknown"),
    }
