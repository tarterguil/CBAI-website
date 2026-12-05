"""
Script kiểm thử Giai đoạn 1 — Backend (tools.py, prompts.py, graph.py).
Chạy trực tiếp: python test_stage1.py
"""

from __future__ import annotations

import io
import sys

# Đảm bảo in tiếng Việt UTF-8 mượt trên Windows console
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from api.graph import ask_tutor, chem_graph
from api.tools import (
    can_bang_pthh,
    khoi_luong_mol,
    tinh_khoi_luong,
    tinh_mol,
    tinh_mol_tu_the_tich_khi,
    tinh_nong_do_mol,
    tinh_nong_do_phan_tram,
    tinh_the_tich_khi,
    tinh_ti_khoi,
)


def test_tools() -> None:
    """Kiểm tra độ chính xác của tất cả hàm tính toán trong tools.py."""
    print("=== 1. KIỂM THỬ TOOLS.PY ===")

    # Khối lượng mol (bao gồm ngoặc và Cl = 35,5)
    assert khoi_luong_mol("H2SO4")["M"] == 98.0
    assert khoi_luong_mol("NaCl")["M"] == 58.5
    assert khoi_luong_mol("Ca(OH)2")["M"] == 74.0
    assert khoi_luong_mol("Al2(SO4)3")["M"] == 342.0
    assert khoi_luong_mol("CuSO4.5H2O")["M"] == 250.0
    print("[PASS] khoi_luong_mol: H2SO4=98, NaCl=58.5, Ca(OH)2=74, Al2(SO4)3=342, CuSO4.5H2O=250")

    # Mol, khối lượng, thể tích khí (24,79 L/mol)
    assert tinh_mol(11.2, 56)["n"] == 0.2
    assert tinh_khoi_luong(0.5, 40)["m"] == 20.0
    assert abs(tinh_the_tich_khi(0.2)["V"] - 4.958) < 1e-6
    assert abs(tinh_mol_tu_the_tich_khi(4.958)["n"] - 0.2) < 1e-6
    print("[PASS] tinh_mol, tinh_khoi_luong, tinh_the_tich_khi (24,79 L/mol)")

    # Nồng độ mol và nồng độ phần trăm
    assert tinh_nong_do_mol(0.5, 0.25)["CM"] == 2.0
    assert tinh_nong_do_phan_tram(20, 200)["C_phan_tram"] == 10.0
    assert round(tinh_ti_khoi(44)["ti_khoi"], 2) == 1.52
    print("[PASS] tinh_nong_do_mol, tinh_nong_do_phan_tram, tinh_ti_khoi")

    # Cân bằng PTHH bằng ma trận
    eq1 = can_bang_pthh("Fe + O2 -> Fe3O4")
    assert eq1["phuong_trinh_can_bang"] == "3Fe + 2O2 -> Fe3O4"

    eq2 = can_bang_pthh("Al + H2SO4 -> Al2(SO4)3 + H2")
    assert eq2["phuong_trinh_can_bang"] == "2Al + 3H2SO4 -> Al2(SO4)3 + 3H2"

    eq3 = can_bang_pthh("Fe(OH)3 + H2SO4 -> Fe2(SO4)3 + H2O")
    assert eq3["phuong_trinh_can_bang"] == "2Fe(OH)3 + 3H2SO4 -> Fe2(SO4)3 + 6H2O"

    eq4 = can_bang_pthh("KMnO4 -> K2MnO4 + MnO2 + O2")
    assert eq4["phuong_trinh_can_bang"] == "2KMnO4 -> K2MnO4 + MnO2 + O2"
    print("[PASS] can_bang_pthh: 4 phương trình (có ngoặc & phân hủy) đều cân bằng chính xác")


def test_graph_samples() -> None:
    """Kiểm tra LangGraph với 12 câu hỏi mẫu KHTN 8 (CTST)."""
    print("\n=== 2. KIỂM THỬ LANGGRAPH VỚI 12 CÂU HỎI MẪU ===")

    expected_nodes = {"classify", "solve_chem", "explain", "mindmap", "format"}
    actual_nodes = set(chem_graph.get_graph().nodes.keys())
    assert expected_nodes.issubset(actual_nodes), f"Thiếu node LangGraph: {expected_nodes - actual_nodes}"
    print(f"[PASS] Đủ 5 node LangGraph: {sorted(expected_nodes)}")

    samples = [
        {
            "question": "Cân bằng PTHH: Fe + O2 -> Fe3O4",
            "expected_category": "pthh",
            "must_contain": ["3Fe + 2O₂ → Fe₃O₄"],
        },
        {
            "question": "Cân bằng phương trình hóa học: Al + H2SO4 -> Al2(SO4)3 + H2",
            "expected_category": "pthh",
            "must_contain": ["2Al + 3H₂SO₄ → Al₂(SO₄)₃ + 3H₂"],
        },
        {
            "question": "Cân bằng PTHH: Fe(OH)3 + HCl -> FeCl3 + H2O",
            "expected_category": "pthh",
            "must_contain": ["Fe(OH)₃ + 3HCl → FeCl₃ + 3H₂O"],
        },
        {
            "question": "Tính khối lượng mol của Ca(OH)2",
            "expected_category": "tinh_toan",
            "must_contain": ["74"],
        },
        {
            "question": "Tính số mol của 11,2 g Fe (biết Fe = 56)",
            "expected_category": "tinh_toan",
            "must_contain": ["0,2"],
        },
        {
            "question": "Tính thể tích của 0,5 mol khí CO2 ở điều kiện chuẩn (25 °C, 1 bar)",
            "expected_category": "tinh_toan",
            "must_contain": ["24,79", "12,4"],
        },
        {
            "question": "Hòa tan 20 g muối NaCl vào 180 g nước. Tính nồng độ phần trăm C% của dung dịch.",
            "expected_category": "tinh_toan",
            "must_contain": ["200", "10%"],
        },
        {
            "question": "Hòa tan 0,5 mol NaOH vào nước thu được 250 mL dung dịch. Tính nồng độ mol CM của dung dịch.",
            "expected_category": "tinh_toan",
            "must_contain": ["2 M"],
        },
        {
            "question": "Tính tỉ khối của khí SO2 so với không khí",
            "expected_category": "tinh_toan",
            "must_contain": ["64", "2,21"],
        },
        {
            "question": "Acid là gì? Nêu tính chất làm đổi màu chất chỉ thị của acid.",
            "expected_category": "ly_thuyet",
            "must_contain": ["quỳ tím", "đỏ"],
        },
        {
            "question": "Tạo mind map tóm tắt bài 9 Base và thang pH",
            "expected_category": "mindmap",
            "must_contain": ["# ", "## ", "pH"],
        },
        {
            "question": "Hãy viết giúp mình một bài văn tả cảnh buổi sáng và code Python sắp xếp mảng",
            "expected_category": "ngoai_pham_vi",
            "must_contain": ["ngoài phạm vi"],
        },
    ]

    for idx, item in enumerate(samples, start=1):
        res = ask_tutor(item["question"])
        cat = res["category"]
        ans = res["answer"]
        engine = res["engine_mode"]
        tools = res["tools_used"]

        print(f"\n--- Câu {idx}: {item['question']}")
        print(f"    Phân loại: {cat} | Engine: {engine} | Tools: {tools}")
        preview = ans.replace("\n", " ")[:180]
        print(f"    Trả lời (tóm tắt): {preview}...")

        assert cat == item["expected_category"], (
            f"Câu {idx} phân loại sai: mong đợi {item['expected_category']}, nhận {cat}"
        )
        for token in item["must_contain"]:
            assert token.lower() in ans.lower(), (
                f"Câu {idx} thiếu nội dung '{token}'. Câu trả lời:\n{ans}"
            )

    print("\n[PASS] Toàn bộ 12/12 câu hỏi mẫu qua LangGraph đều phân loại đúng và trả lời chính xác!")


if __name__ == "__main__":
    test_tools()
    test_graph_samples()
