"""
Kiểm thử nội dung Giai đoạn 4 — 24 bài mẫu phủ đủ Bài 3 → Bài 11 KHTN 8 (CTST).
Chạy: python test_stage4_20plus.py
"""

from __future__ import annotations

import io
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient

from api.graph import ask_tutor
from api.index import app

CASES = [
    # Bài 3: Mol & tỉ khối
    ("Bài 3", "Tính số mol của 16 g CuSO4", "tinh_toan", ["160", "0,1"]),
    ("Bài 3", "Tính khối lượng của 0,25 mol H2SO4", "tinh_toan", ["98", "24,5"]),
    ("Bài 3", "Tính thể tích của 0,3 mol khí O2 ở điều kiện chuẩn (25 °C, 1 bar)", "tinh_toan", ["24,79", "7,44"]),
    ("Bài 3", "Tính tỉ khối của khí CO2 so với không khí", "tinh_toan", ["44", "1,52"]),
    ("Bài 3", "Mol là gì và thể tích mol chất khí ở điều kiện chuẩn là bao nhiêu?", "ly_thuyet", ["24,79"]),

    # Bài 4: Dung dịch & nồng độ
    ("Bài 4", "Hòa tan 15 g NaCl vào 135 g nước. Tính nồng độ phần trăm C% của dung dịch.", "tinh_toan", ["150", "10%"]),
    ("Bài 4", "Hòa tan 0,4 mol HCl vào nước thu được 200 mL dung dịch. Tính nồng độ mol CM.", "tinh_toan", ["0,2", "2 M"]),
    ("Bài 4", "Tính khối lượng chất tan NaOH có trong 200 g dung dịch NaOH 15%.", "tinh_toan", ["30 g"]),
    ("Bài 4", "Dung dịch và độ tan là gì?", "ly_thuyet", ["dung môi", "chất tan"]),

    # Bài 5: Định luật BTKL & PTHH
    ("Bài 5", "Cân bằng PTHH: P + O2 -> P2O5", "pthh", ["4P + 5O₂ → 2P₂O₅"]),
    ("Bài 5", "Cân bằng PTHH: Fe + HCl -> FeCl2 + H2", "pthh", ["Fe + 2HCl → FeCl₂ + H₂"]),
    ("Bài 5", "Phát biểu định luật bảo toàn khối lượng (Bài 5)", "ly_thuyet", ["tổng khối lượng"]),

    # Bài 6: Tính theo PTHH / thể tích khí
    ("Bài 6", "Cân bằng PTHH: CaCO3 -> CaO + CO2", "pthh", ["CaCO₃ → CaO + CO₂"]),
    ("Bài 6", "Tính số mol của 4,958 lít khí H2 ở điều kiện chuẩn", "tinh_toan", ["0,2 mol"]),

    # Bài 7: Tốc độ phản ứng & xúc tác
    ("Bài 7", "Tốc độ phản ứng là gì và chất xúc tác có vai trò gì?", "ly_thuyet", ["tăng tốc độ phản ứng", "không bị tiêu hao"]),

    # Bài 8: Acid
    ("Bài 8", "Acid là gì? Làm quỳ tím chuyển màu gì?", "ly_thuyet", ["quỳ tím", "đỏ"]),
    ("Bài 8", "Cân bằng PTHH: Zn + H2SO4 -> ZnSO4 + H2", "pthh", ["Zn + H₂SO₄ → ZnSO₄ + H₂"]),
    ("Bài 8", "Tạo mind map bài 8 Acid", "mindmap", ["# Bài 8: Acid", "HCl"]),

    # Bài 9: Base & thang pH
    ("Bài 9", "Base là gì và thang pH phân biệt môi trường thế nào?", "ly_thuyet", ["pH < 7", "pH > 7"]),
    ("Bài 9", "Cân bằng PTHH: Cu(OH)2 + HCl -> CuCl2 + H2O", "pthh", ["Cu(OH)₂ + 2HCl → CuCl₂ + 2H₂O"]),

    # Bài 10: Oxide
    ("Bài 10", "Oxide là gì? Phân loại oxide acid và oxide base.", "ly_thuyet", ["Oxide base", "Oxide acid"]),
    ("Bài 10", "Cân bằng PTHH: Fe2O3 + CO -> Fe + CO2", "pthh", ["Fe₂O₃ + 3CO → 2Fe + 3CO₂"]),

    # Bài 11: Muối
    ("Bài 11", "Muối là gì? Cho ví dụ muối quen thuộc.", "ly_thuyet", ["NaCl", "CaCO₃"]),
    ("Bài 11", "Cân bằng PTHH: BaCl2 + Na2SO4 -> BaSO4 + NaCl", "pthh", ["BaCl₂ + Na₂SO₄ → BaSO₄ + 2NaCl"]),
]


def run_content_suite() -> None:
    print(f"=== KIỂM THỬ NỘI DUNG {len(CASES)} BÀI MẪU (BÀI 3 -> BÀI 11 KHTN 8 CTST) ===")
    for idx, (lesson, question, expected_cat, must_contain) in enumerate(CASES, start=1):
        res = ask_tutor(question)
        cat = res["category"]
        ans = res["answer"]
        ans_norm = ans.replace("↓", "").replace("↑", "").lower()
        assert cat == expected_cat, f"[{lesson} - Câu {idx}] Sai phân loại: mong đợi {expected_cat}, nhận {cat}"
        for tok in must_contain:
            assert tok.lower() in ans_norm, (
                f"[{lesson} - Câu {idx}] Thiếu '{tok}' trong câu trả lời:\n{ans}"
            )
        print(f"[PASS] ({idx:02d}/{len(CASES)}) {lesson} [{cat}]: {question[:55]}")

    # Kiểm tra phục vụ file tĩnh đã minify qua FastAPI
    client = TestClient(app)
    for asset in ("/", "/css/style.min.css", "/js/storage.min.js", "/js/mindmap.min.js", "/js/chat.min.js", "/js/app.min.js"):
        r = client.get(asset)
        assert r.status_code == 200, f"Không tải được {asset}: HTTP {r.status_code}"
    html = client.get("/").text
    assert "AI có thể sai, hãy đối chiếu với sách giáo khoa." in html
    assert "mindmap.min.js" not in html  # Đảm bảo mindmap được lazy-load, không nạp sẵn trong HTML
    print("[PASS] Asset minified phục vụ HTTP 200, mindmap.js lazy-load đúng, có dòng lưu ý SGK")


if __name__ == "__main__":
    run_content_suite()
