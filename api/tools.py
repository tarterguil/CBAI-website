"""
Các hàm tính toán hóa học chính xác bằng Python cho KHTN 8 (bộ Chân trời sáng tạo).

Nguyên tắc:
- Không để AI tự nhẩm/đoán số học; mọi phép tính mol, khối lượng, thể tích khí (24,79 L/mol),
  nồng độ và cân bằng PTHH đều được thực hiện chính xác bằng Python.
- Dùng khối lượng nguyên tử theo SGK KHTN 8 (CTST).
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from math import gcd
import re
from typing import Any

from langchain_core.tools import tool

# Hằng số thể tích mol chất khí ở điều kiện chuẩn (25 °C, 1 bar) theo SGK CTST
THE_TICH_MOL_DKC: float = 24.79

# Bảng khối lượng nguyên tử theo chương trình KHTN 7-8 (SGK CTST)
KHOI_LUONG_NGUYEN_TU: dict[str, float] = {
    "H": 1.0,
    "He": 4.0,
    "Li": 7.0,
    "Be": 9.0,
    "B": 11.0,
    "C": 12.0,
    "N": 14.0,
    "O": 16.0,
    "F": 19.0,
    "Ne": 20.0,
    "Na": 23.0,
    "Mg": 24.0,
    "Al": 27.0,
    "Si": 28.0,
    "P": 31.0,
    "S": 32.0,
    "Cl": 35.5,
    "Ar": 40.0,
    "K": 39.0,
    "Ca": 40.0,
    "Cr": 52.0,
    "Mn": 55.0,
    "Fe": 56.0,
    "Co": 59.0,
    "Ni": 59.0,
    "Cu": 64.0,
    "Zn": 65.0,
    "Br": 80.0,
    "Ag": 108.0,
    "Sn": 119.0,
    "I": 127.0,
    "Ba": 137.0,
    "Pt": 195.0,
    "Au": 197.0,
    "Hg": 201.0,
    "Pb": 207.0,
}

# Ánh xạ chữ số chỉ số dưới Unicode -> chữ số thường
_SUBSCRIPT_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_DIGIT_TO_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _chuan_hoa_cong_thuc(cong_thuc: str) -> str:
    """Chuẩn hóa chuỗi công thức hóa học (bỏ khoảng trắng, đổi chỉ số dưới Unicode)."""
    text = cong_thuc.strip().translate(_SUBSCRIPT_MAP)
    # Xóa ký hiệu trạng thái hoặc kết tủa/bay hơi ở cuối nếu có
    text = re.sub(r"[↓↑]+$", "", text).strip()
    text = re.sub(r"\((?:s|l|g|aq|r|k|dd)\)$", "", text, flags=re.IGNORECASE).strip()
    return text


def _cong_dict_nguyen_to(dich: dict[str, int], nguon: dict[str, int], he_so: int = 1) -> None:
    """Cộng dồn số lượng nguyên tử từ dict nguồn vào dict đích với hệ số nhân."""
    for nguyen_to, so_luong in nguon.items():
        dich[nguyen_to] = dich.get(nguyen_to, 0) + so_luong * he_so


def _tach_phan_tu_don(phan: str) -> dict[str, int]:
    """
    Tách một phần công thức hóa học (có thể chứa ngoặc tròn/vuông) thành {nguyên_tố: số_lượng}.
    Ví dụ: 'Al2(SO4)3' -> {'Al': 2, 'S': 3, 'O': 12}
    """
    if not phan:
        raise ValueError("Công thức hóa học không được để trống.")

    # Stack lưu số nguyên tử ở từng cấp ngoặc
    stack: list[dict[str, int]] = [{}]
    i = 0
    n = len(phan)

    while i < n:
        ch = phan[i]
        if ch in "([":
            stack.append({})
            i += 1
        elif ch in ")]":
            if len(stack) == 1:
                raise ValueError(f"Dấu ngoặc không hợp lệ trong công thức '{phan}'.")
            i += 1
            # Đọc chỉ số sau dấu ngoặc đóng
            so_bat_dau = i
            while i < n and phan[i].isdigit():
                i += 1
            he_so = int(phan[so_bat_dau:i]) if i > so_bat_dau else 1
            nhom = stack.pop()
            _cong_dict_nguyen_to(stack[-1], nhom, he_so)
        elif ch.isupper():
            # Đọc ký hiệu nguyên tố: 1 chữ hoa + tối đa 1-2 chữ thường
            j = i + 1
            while j < n and phan[j].islower():
                j += 1
            ky_hieu = phan[i:j]
            if ky_hieu not in KHOI_LUONG_NGUYEN_TU:
                raise ValueError(
                    f"Nguyên tố '{ky_hieu}' chưa có trong bảng nguyên tử lượng SGK KHTN 8."
                )
            # Đọc chỉ số nguyên tử ngay sau ký hiệu
            so_bat_dau = j
            while j < n and phan[j].isdigit():
                j += 1
            so_luong = int(phan[so_bat_dau:j]) if j > so_bat_dau else 1
            stack[-1][ky_hieu] = stack[-1].get(ky_hieu, 0) + so_luong
            i = j
        else:
            raise ValueError(f"Ký tự không hợp lệ '{ch}' trong công thức '{phan}'.")

    if len(stack) != 1:
        raise ValueError(f"Thiếu dấu ngoặc đóng trong công thức '{phan}'.")

    return stack[0]


def tach_cong_thuc(cong_thuc: str) -> dict[str, int]:
    """
    Phân tích công thức hóa học thành từ điển số nguyên tử từng nguyên tố.
    Hỗ trợ cả tinh thể ngậm nước như 'CuSO4.5H2O' hoặc 'CuSO4·5H2O'.
    """
    sach = _chuan_hoa_cong_thuc(cong_thuc)
    if not sach:
        raise ValueError("Công thức hóa học không được để trống.")

    tong_nguyen_to: dict[str, int] = {}
    # Tách theo dấu chấm ngậm nước (. hoặc ·)
    cac_phan = re.split(r"[.·]", sach)
    for phan in cac_phan:
        phan = phan.strip()
        if not phan:
            raise ValueError(f"Công thức '{cong_thuc}' không đúng định dạng.")
        # Kiểm tra hệ số đứng đầu mỗi phần (ví dụ 5H2O)
        m = re.match(r"^(\d+)(.+)$", phan)
        if m:
            he_so = int(m.group(1))
            cong_thuc_con = m.group(2)
        else:
            he_so = 1
            cong_thuc_con = phan
        dem_con = _tach_phan_tu_don(cong_thuc_con)
        _cong_dict_nguyen_to(tong_nguyen_to, dem_con, he_so)

    return tong_nguyen_to


def lam_tron_hoc_duong(gia_tri: float, chu_so_thap_phan: int = 2) -> float:
    """Làm tròn số theo quy tắc học đường (ROUND_HALF_UP, >= 5 làm tròn lên)."""
    quant = Decimal("1") if chu_so_thap_phan == 0 else Decimal(f"1e-{chu_so_thap_phan}")
    return float(Decimal(str(gia_tri)).quantize(quant, rounding=ROUND_HALF_UP))


def _dinh_dang_so(gia_tri: float, chu_so_thap_phan: int = 4) -> str:
    """Định dạng số gọn gàng (bỏ số 0 dư ở phần thập phân)."""
    lam_tron = lam_tron_hoc_duong(gia_tri, chu_so_thap_phan)
    if lam_tron == int(lam_tron):
        return str(int(lam_tron))
    return f"{lam_tron:.{chu_so_thap_phan}f}".rstrip("0").rstrip(".")


def to_subscript(cong_thuc: str) -> str:
    """Chuyển chỉ số số trong công thức hóa học sang chỉ số dưới (H2O -> H₂O)."""
    # Chỉ chuyển các chữ số đứng sau chữ cái hoặc dấu ngoặc đóng
    return re.sub(r"(?<=[A-Za-z)\]])(\d+)", lambda m: m.group(1).translate(_DIGIT_TO_SUB), cong_thuc)


# ==============================================================================
# 7 HÀM CHÍNH THEO YÊU CẦU ĐỀ BÀI (GIAI ĐOẠN 1)
# ==============================================================================

def khoi_luong_mol(cong_thuc: str) -> dict[str, Any]:
    """
    Tính khối lượng mol (M, đơn vị g/mol) của một chất từ công thức hóa học.

    Ví dụ:
        khoi_luong_mol("H2SO4") -> M = 98 g/mol
        khoi_luong_mol("Ca(OH)2") -> M = 74 g/mol
    """
    thanh_phan = tach_cong_thuc(cong_thuc)
    tong_m = 0.0
    cac_buoc: list[str] = []

    for nguyen_to, so_luong in thanh_phan.items():
        ntk = KHOI_LUONG_NGUYEN_TU[nguyen_to]
        tong_m += ntk * so_luong
        ntk_str = _dinh_dang_so(ntk, 2)
        if so_luong == 1:
            cac_buoc.append(f"{ntk_str}")
        else:
            cac_buoc.append(f"{so_luong} × {ntk_str}")

    tong_m = round(tong_m, 4)
    sach = _chuan_hoa_cong_thuc(cong_thuc)
    if len(cac_buoc) == 1 and "×" not in cac_buoc[0]:
        bieu_thuc = f"{_dinh_dang_so(tong_m, 2)} (g/mol)"
    else:
        bieu_thuc = " + ".join(cac_buoc) + f" = {_dinh_dang_so(tong_m, 2)} (g/mol)"

    return {
        "cong_thuc": sach,
        "thanh_phan": thanh_phan,
        "M": tong_m,
        "don_vi": "g/mol",
        "chi_tiet": f"M({to_subscript(sach)}) = {bieu_thuc}",
    }


def tinh_mol(m: float, M: float) -> dict[str, Any]:
    """
    Tính số mol theo công thức: n = m / M.

    Tham số:
        m: Khối lượng chất (gam).
        M: Khối lượng mol của chất (g/mol).
    """
    if m < 0:
        raise ValueError("Khối lượng m không được âm.")
    if M <= 0:
        raise ValueError("Khối lượng mol M phải lớn hơn 0.")

    n = m / M
    return {
        "n": round(n, 6),
        "n_lam_tron_2": lam_tron_hoc_duong(n, 2),
        "don_vi": "mol",
        "cong_thuc": "n = m / M",
        "chi_tiet": f"n = {_dinh_dang_so(m)} / {_dinh_dang_so(M)} = {_dinh_dang_so(n, 4)} mol",
    }


def tinh_khoi_luong(n: float, M: float) -> dict[str, Any]:
    """
    Tính khối lượng chất theo công thức: m = n × M.

    Tham số:
        n: Số mol (mol).
        M: Khối lượng mol (g/mol).
    """
    if n < 0:
        raise ValueError("Số mol n không được âm.")
    if M <= 0:
        raise ValueError("Khối lượng mol M phải lớn hơn 0.")

    m = n * M
    return {
        "m": round(m, 6),
        "m_lam_tron_2": lam_tron_hoc_duong(m, 2),
        "don_vi": "g",
        "cong_thuc": "m = n × M",
        "chi_tiet": f"m = {_dinh_dang_so(n)} × {_dinh_dang_so(M)} = {_dinh_dang_so(m, 4)} g",
    }


def tinh_the_tich_khi(n: float) -> dict[str, Any]:
    """
    Tính thể tích chất khí ở điều kiện chuẩn (25 °C, 1 bar) theo CTST: V = n × 24,79.

    Tham số:
        n: Số mol chất khí (mol).
    """
    if n < 0:
        raise ValueError("Số mol n không được âm.")

    V = n * THE_TICH_MOL_DKC
    return {
        "V": round(V, 6),
        "V_lam_tron_2": lam_tron_hoc_duong(V, 2),
        "don_vi": "L",
        "cong_thuc": "V = n × 24,79 (đkc: 25 °C, 1 bar)",
        "chi_tiet": f"V = {_dinh_dang_so(n)} × 24,79 = {_dinh_dang_so(V, 4)} L",
    }


def tinh_mol_tu_the_tich_khi(V: float) -> dict[str, Any]:
    """
    Tính số mol chất khí ở điều kiện chuẩn (25 °C, 1 bar): n = V / 24,79.

    Tham số:
        V: Thể tích chất khí (L).
    """
    if V < 0:
        raise ValueError("Thể tích V không được âm.")

    n = V / THE_TICH_MOL_DKC
    return {
        "n": round(n, 6),
        "n_lam_tron_2": lam_tron_hoc_duong(n, 2),
        "don_vi": "mol",
        "cong_thuc": "n = V / 24,79 (đkc: 25 °C, 1 bar)",
        "chi_tiet": f"n = {_dinh_dang_so(V)} / 24,79 = {_dinh_dang_so(n, 4)} mol",
    }


def tinh_nong_do_mol(n: float, V: float) -> dict[str, Any]:
    """
    Tính nồng độ mol dung dịch theo công thức: C_M = n / V.

    Tham số:
        n: Số mol chất tan (mol).
        V: Thể tích dung dịch (L).
    """
    if n < 0:
        raise ValueError("Số mol n không được âm.")
    if V <= 0:
        raise ValueError("Thể tích dung dịch V (lít) phải lớn hơn 0.")

    cm = n / V
    return {
        "CM": round(cm, 6),
        "CM_lam_tron_2": lam_tron_hoc_duong(cm, 2),
        "don_vi": "M (mol/L)",
        "cong_thuc": "C_M = n / V",
        "chi_tiet": f"C_M = {_dinh_dang_so(n)} / {_dinh_dang_so(V)} = {_dinh_dang_so(cm, 4)} M",
    }


def tinh_nong_do_phan_tram(m_ct: float, m_dd: float) -> dict[str, Any]:
    """
    Tính nồng độ phần trăm dung dịch theo công thức: C% = (m_ct / m_dd) × 100%.

    Tham số:
        m_ct: Khối lượng chất tan (g).
        m_dd: Khối lượng dung dịch (g).
    """
    if m_ct < 0:
        raise ValueError("Khối lượng chất tan m_ct không được âm.")
    if m_dd <= 0:
        raise ValueError("Khối lượng dung dịch m_dd phải lớn hơn 0.")
    if m_ct > m_dd:
        raise ValueError("Khối lượng chất tan m_ct không thể lớn hơn khối lượng dung dịch m_dd.")

    c_phan_tram = (m_ct / m_dd) * 100.0
    return {
        "C_phan_tram": round(c_phan_tram, 6),
        "C_phan_tram_lam_tron_2": lam_tron_hoc_duong(c_phan_tram, 2),
        "don_vi": "%",
        "cong_thuc": "C% = (m_ct / m_dd) × 100%",
        "chi_tiet": (
            f"C% = ({_dinh_dang_so(m_ct)} / {_dinh_dang_so(m_dd)}) × 100% "
            f"= {_dinh_dang_so(c_phan_tram, 2)}%"
        ),
    }


def tinh_ti_khoi(M_A: float, M_B: float | None = None) -> dict[str, Any]:
    """
    Tính tỉ khối của khí A so với khí B (hoặc với không khí, M_kk = 29 g/mol).
    Công thức: d_A/B = M_A / M_B hoặc d_A/kk = M_A / 29.
    """
    if M_A <= 0:
        raise ValueError("Khối lượng mol M_A phải lớn hơn 0.")
    if M_B is None:
        d = M_A / 29.0
        so_sanh = "nặng hơn" if d > 1 else ("nhẹ hơn" if d < 1 else "bằng")
        return {
            "ti_khoi": round(d, 4),
            "ti_khoi_lam_tron_2": lam_tron_hoc_duong(d, 2),
            "cong_thuc": "d_A/kk = M_A / 29",
            "chi_tiet": (
                f"d_A/kk = {_dinh_dang_so(M_A)} / 29 = {_dinh_dang_so(d, 2)} "
                f"(khí A {so_sanh} không khí {_dinh_dang_so(d, 2)} lần)"
            ),
        }
    if M_B <= 0:
        raise ValueError("Khối lượng mol M_B phải lớn hơn 0.")
    d = M_A / M_B
    so_sanh = "nặng hơn" if d > 1 else ("nhẹ hơn" if d < 1 else "bằng")
    return {
        "ti_khoi": round(d, 4),
        "ti_khoi_lam_tron_2": lam_tron_hoc_duong(d, 2),
        "cong_thuc": "d_A/B = M_A / M_B",
        "chi_tiet": (
            f"d_A/B = {_dinh_dang_so(M_A)} / {_dinh_dang_so(M_B)} = {_dinh_dang_so(d, 2)} "
            f"(khí A {so_sanh} khí B {_dinh_dang_so(d, 2)} lần)"
        ),
    }


# ==============================================================================
# CÂN BẰNG PHƯƠNG TRÌNH HÓA HỌC BẰNG MA TRẬN (FRACTIONS THUẦN PYTHON)
# ==============================================================================

def _lcm(a: int, b: int) -> int:
    return abs(a * b) // gcd(a, b) if a and b else 0


def _tach_ve_phuong_trinh(ve: str) -> list[str]:
    """Tách các chất ở một vế phương trình, bỏ hệ số đứng đầu (nếu có) và ký hiệu trạng thái."""
    cac_chat: list[str] = []
    for raw in ve.split("+"):
        chat = raw.strip().translate(_SUBSCRIPT_MAP)
        if not chat:
            continue
        # Bỏ ký hiệu kết tủa/bay hơi và trạng thái (s), (l), (g), (aq)...
        chat = re.sub(r"[↓↑]+$", "", chat).strip()
        chat = re.sub(r"\((?:s|l|g|aq|r|k|dd)\)$", "", chat, flags=re.IGNORECASE).strip()
        # Bỏ hệ số cân bằng cũ ở đầu (ví dụ '2H2' -> 'H2')
        chat = re.sub(r"^\d+\s*", "", chat)
        if not chat:
            raise ValueError(f"Chất không hợp lệ trong vế '{ve}'.")
        cac_chat.append(chat)
    return cac_chat


def _rref_nullspace_1d(matrix: list[list[Fraction]]) -> list[Fraction]:
    """
    Tìm vector nghiệm không tầm thường cho hệ phương trình tuyến tính thuần nhất Ax = 0
    bằng phương pháp khử Gauss-Jordan (RREF) trên trường số hữu tỉ Fraction.
    """
    rows = len(matrix)
    cols = len(matrix[0])
    mat = [row[:] for row in matrix]

    pivot_cols: list[int] = []
    r = 0
    for c in range(cols):
        if r >= rows:
            break
        # Tìm hàng có phần tử khác 0 tại cột c
        pivot_row = None
        for i in range(r, rows):
            if mat[i][c] != 0:
                pivot_row = i
                break
        if pivot_row is None:
            continue
        mat[r], mat[pivot_row] = mat[pivot_row], mat[r]
        pivot_val = mat[r][c]
        mat[r] = [val / pivot_val for val in mat[r]]

        for i in range(rows):
            if i != r and mat[i][c] != 0:
                factor = mat[i][c]
                mat[i] = [mat[i][j] - factor * mat[r][j] for j in range(cols)]

        pivot_cols.append(c)
        r += 1

    free_cols = [c for c in range(cols) if c not in pivot_cols]
    if len(free_cols) == 0:
        raise ValueError("Phương trình không thể cân bằng (chỉ có nghiệm bằng 0).")
    if len(free_cols) > 1:
        raise ValueError(
            "Phương trình có nhiều hơn 1 bậc tự do (có thể thiếu chất hoặc gộp nhiều phản ứng độc lập)."
        )

    free_col = free_cols[0]
    vec = [Fraction(0)] * cols
    vec[free_col] = Fraction(1)
    for idx, p_col in enumerate(pivot_cols):
        vec[p_col] = -mat[idx][free_col]

    return vec


def can_bang_pthh(phuong_trinh: str) -> dict[str, Any]:
    """
    Cân bằng phương trình hóa học bằng phương pháp đại số ma trận (bảo toàn nguyên tố).

    Ví dụ:
        can_bang_pthh("Fe + O2 -> Fe3O4") -> "3Fe + 2O2 -> Fe3O4"
        can_bang_pthh("Al + H2SO4 -> Al2(SO4)3 + H2") -> "2Al + 3H2SO4 -> Al2(SO4)3 + 3H2"
    """
    text = phuong_trinh.strip()
    if not text:
        raise ValueError("Phương trình hóa học không được để trống.")

    # Chuẩn hóa mũi tên phản ứng
    sach = re.sub(r"\s*(?:-->|==>|->|=>|→|⟶|=)\s*", " -> ", text)
    if sach.count(" -> ") != 1:
        raise ValueError(
            "Phương trình cần có đúng 1 mũi tên phản ứng (ví dụ: 'Fe + O2 -> Fe3O4' hoặc 'H2 + O2 = H2O')."
        )

    ve_trai_raw, ve_phai_raw = sach.split(" -> ")
    chat_trai = _tach_ve_phuong_trinh(ve_trai_raw)
    chat_phai = _tach_ve_phuong_trinh(ve_phai_raw)

    if not chat_trai or not chat_phai:
        raise ValueError("Cả hai vế của phương trình đều phải có ít nhất một chất.")

    dem_trai = [tach_cong_thuc(c) for c in chat_trai]
    dem_phai = [tach_cong_thuc(c) for c in chat_phai]

    nguyen_to_trai = set().union(*dem_trai)
    nguyen_to_phai = set().union(*dem_phai)
    if nguyen_to_trai != nguyen_to_phai:
        thieu_phai = sorted(nguyen_to_trai - nguyen_to_phai)
        thieu_trai = sorted(nguyen_to_phai - nguyen_to_trai)
        raise ValueError(
            f"Nguyên tố hai vế không khớp nhau (vế phải thiếu: {thieu_phai or 'không'}; "
            f"vế trái thiếu: {thieu_trai or 'không'})."
        )

    ds_nguyen_to = sorted(nguyen_to_trai)
    tat_ca_chat = dem_trai + dem_phai
    so_trai = len(chat_trai)

    # Xây dựng ma trận hệ số nguyên tố: chất tham gia (+), chất sản phẩm (-)
    ma_tran: list[list[Fraction]] = []
    for nt in ds_nguyen_to:
        hang: list[Fraction] = []
        for idx, dem in enumerate(tat_ca_chat):
            so_nt = dem.get(nt, 0)
            hang.append(Fraction(so_nt if idx < so_trai else -so_nt))
        ma_tran.append(hang)

    nghiem = _rref_nullspace_1d(ma_tran)

    # Quy đồng mẫu số để được vector số nguyên
    mau_chung = 1
    for val in nghiem:
        mau_chung = _lcm(mau_chung, val.denominator)

    he_so_nguyen = [int(val * mau_chung) for val in nghiem]

    # Đưa về cùng dấu dương
    if all(x < 0 for x in he_so_nguyen):
        he_so_nguyen = [-x for x in he_so_nguyen]

    if any(x <= 0 for x in he_so_nguyen):
        raise ValueError(
            "Không thể cân bằng với toàn bộ hệ số dương. Hãy kiểm tra lại công thức các chất."
        )

    # Rút gọn theo ước chung lớn nhất
    uoc_chung = he_so_nguyen[0]
    for x in he_so_nguyen[1:]:
        uoc_chung = gcd(uoc_chung, x)
    he_so_nguyen = [x // uoc_chung for x in he_so_nguyen]

    he_so_trai = he_so_nguyen[:so_trai]
    he_so_phai = he_so_nguyen[so_trai:]

    # Kiểm chứng bảo toàn số nguyên tử từng nguyên tố
    kiem_tra: dict[str, str] = {}
    for nt in ds_nguyen_to:
        tong_t = sum(he_so_trai[i] * dem_trai[i].get(nt, 0) for i in range(so_trai))
        tong_p = sum(he_so_phai[i] * dem_phai[i].get(nt, 0) for i in range(len(chat_phai)))
        if tong_t != tong_p:
            raise RuntimeError("Lỗi nội bộ: kiểm tra bảo toàn nguyên tố thất bại.")
        kiem_tra[nt] = f"{tong_t} = {tong_p}"

    def _ghep_ve(ds_chat: list[str], ds_he_so: list[int], pretty: bool = False) -> str:
        phan_tu = []
        for hs, c in zip(ds_he_so, ds_chat):
            c_fmt = to_subscript(c) if pretty else c
            phan_tu.append(f"{hs if hs > 1 else ''}{c_fmt}")
        return " + ".join(phan_tu)

    pthh_ascii = f"{_ghep_ve(chat_trai, he_so_trai)} -> {_ghep_ve(chat_phai, he_so_phai)}"
    pthh_dep = f"{_ghep_ve(chat_trai, he_so_trai, True)} → {_ghep_ve(chat_phai, he_so_phai, True)}"

    return {
        "phuong_trinh_can_bang": pthh_ascii,
        "phuong_trinh_dep": pthh_dep,
        "he_so_trai": he_so_trai,
        "he_so_phai": he_so_phai,
        "kiem_tra_nguyen_to": kiem_tra,
    }


# ==============================================================================
# TOOL WRAPPERS CHO LANGCHAIN / LANGGRAPH
# ==============================================================================

@tool("khoi_luong_mol")
def tool_khoi_luong_mol(cong_thuc: str) -> dict[str, Any]:
    """Tính khối lượng mol M (g/mol) từ công thức hóa học (ví dụ: H2SO4, Ca(OH)2, Fe3O4)."""
    try:
        return khoi_luong_mol(cong_thuc)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_mol")
def tool_tinh_mol(m: float, M: float) -> dict[str, Any]:
    """Tính số mol n (mol) khi biết khối lượng m (g) và khối lượng mol M (g/mol): n = m / M."""
    try:
        return tinh_mol(m, M)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_khoi_luong")
def tool_tinh_khoi_luong(n: float, M: float) -> dict[str, Any]:
    """Tính khối lượng m (g) khi biết số mol n (mol) và khối lượng mol M (g/mol): m = n × M."""
    try:
        return tinh_khoi_luong(n, M)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_the_tich_khi")
def tool_tinh_the_tich_khi(n: float) -> dict[str, Any]:
    """Tính thể tích chất khí V (L) ở điều kiện chuẩn (25 °C, 1 bar) từ số mol n: V = n × 24,79."""
    try:
        return tinh_the_tich_khi(n)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_mol_tu_the_tich_khi")
def tool_tinh_mol_tu_the_tich_khi(V: float) -> dict[str, Any]:
    """Tính số mol chất khí n (mol) ở điều kiện chuẩn (25 °C, 1 bar) từ thể tích V (L): n = V / 24,79."""
    try:
        return tinh_mol_tu_the_tich_khi(V)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_nong_do_mol")
def tool_tinh_nong_do_mol(n: float, V: float) -> dict[str, Any]:
    """Tính nồng độ mol dung dịch C_M (M = mol/L) từ số mol n (mol) và thể tích dung dịch V (L): C_M = n / V."""
    try:
        return tinh_nong_do_mol(n, V)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_nong_do_phan_tram")
def tool_tinh_nong_do_phan_tram(m_ct: float, m_dd: float) -> dict[str, Any]:
    """Tính nồng độ phần trăm C% từ khối lượng chất tan m_ct (g) và khối lượng dung dịch m_dd (g)."""
    try:
        return tinh_nong_do_phan_tram(m_ct, m_dd)
    except ValueError as err:
        return {"error": str(err)}


@tool("tinh_ti_khoi")
def tool_tinh_ti_khoi(M_A: float, M_B: float | None = None) -> dict[str, Any]:
    """Tính tỉ khối của khí A so với khí B (M_B) hoặc với không khí (bỏ trống M_B, dùng M_kk = 29)."""
    try:
        return tinh_ti_khoi(M_A, M_B)
    except ValueError as err:
        return {"error": str(err)}


@tool("can_bang_pthh")
def tool_can_bang_pthh(phuong_trinh: str) -> dict[str, Any]:
    """Cân bằng chính xác phương trình hóa học (ví dụ: 'Fe + HCl -> FeCl2 + H2')."""
    try:
        return can_bang_pthh(phuong_trinh)
    except ValueError as err:
        return {"error": str(err)}


CHEM_TOOLS = [
    tool_khoi_luong_mol,
    tool_tinh_mol,
    tool_tinh_khoi_luong,
    tool_tinh_the_tich_khi,
    tool_tinh_mol_tu_the_tich_khi,
    tool_tinh_nong_do_mol,
    tool_tinh_nong_do_phan_tram,
    tool_tinh_ti_khoi,
    tool_can_bang_pthh,
]
