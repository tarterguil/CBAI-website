"""
Script nén/minify CSS và JS thuần Python (không cần cài thêm thư viện ngoài).
Chạy lại sau khi chỉnh sửa public/css/style.css hoặc public/js/*.js:
    python scripts/minify_assets.py
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

ROOT_DIR = Path(__file__).resolve().parent.parent
CSS_SRC = ROOT_DIR / "public" / "css" / "style.css"
JS_FILES = [
    ROOT_DIR / "public" / "js" / "storage.js",
    ROOT_DIR / "public" / "js" / "mindmap.js",
    ROOT_DIR / "public" / "js" / "chat.js",
    ROOT_DIR / "public" / "js" / "app.js",
]


def minify_css(text: str) -> str:
    """Xóa comment và khoảng trắng dư trong CSS mà vẫn giữ đúng giá trị thuộc tính."""
    # Bỏ comment /* ... */
    out = re.sub(r"/\*[\s\S]*?\*/", "", text)
    # Gộp nhiều khoảng trắng / xuống dòng thành 1 khoảng trắng
    out = re.sub(r"\s+", " ", out)
    # Xóa khoảng trắng quanh { } : ; ,
    out = re.sub(r"\s*([{}:;,])\s*", r"\1", out)
    # Bỏ dấu ; cuối trước }
    out = out.replace(";}", "}")
    return out.strip()


def minify_js_safe(text: str) -> str:
    """
    Nén JS an toàn bằng bộ tách token đơn giản:
    - Bảo toàn chuỗi ('...', "...", `...`) và regex literal (/.../).
    - Xóa comment // ... và /* ... */, gộp dòng trống và thụt lề dư.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    last_sig = ""  # Ký tự có nghĩa gần nhất để phân biệt phép chia / với regex literal /.../

    regex_prev_chars = set("(=,:!&|?{};+-[~^%*/\n")

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        # 1. Comment một dòng //
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue

        # 2. Comment nhiều dòng /* */
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue

        # 3. Chuỗi đơn / kép / template literal
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                if c == quote:
                    i += 1
                    break
                i += 1
            last_sig = quote
            continue

        # 4. Regex literal /.../flags
        if ch == "/" and (last_sig == "" or last_sig in regex_prev_chars):
            out.append(ch)
            i += 1
            in_class = False
            while i < n:
                c = text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                if c == "[":
                    in_class = True
                elif c == "]" and in_class:
                    in_class = False
                elif c == "/" and not in_class:
                    i += 1
                    while i < n and text[i].isalpha():
                        out.append(text[i])
                        i += 1
                    break
                elif c == "\n":
                    break
                i += 1
            last_sig = "/"
            continue

        # 5. Khoảng trắng & xuống dòng
        if ch in (" ", "\t", "\r", "\n"):
            has_newline = False
            while i < n and text[i] in (" ", "\t", "\r", "\n"):
                if text[i] == "\n":
                    has_newline = True
                i += 1
            if has_newline:
                if out and out[-1] != "\n":
                    out.append("\n")
                    last_sig = "\n"
            else:
                if out and out[-1] not in (" ", "\n", "{", "}", "(", ")", "[", "]", ";", ",", ":", "="):
                    out.append(" ")
            continue

        out.append(ch)
        last_sig = ch
        i += 1

    # Loại bỏ khoảng trắng thừa đầu dòng & trước dấu đóng ngoặc
    lines = [ln.strip() for ln in "".join(out).splitlines() if ln.strip()]
    return "\n".join(lines)


def main() -> None:
    css_raw = CSS_SRC.read_text(encoding="utf-8")
    css_min = minify_css(css_raw)
    css_out = CSS_SRC.with_suffix(".min.css")
    css_out.write_text(css_min, encoding="utf-8")
    print(f"CSS: {CSS_SRC.name} ({len(css_raw)} B) -> {css_out.name} ({len(css_min)} B)")

    for js_path in JS_FILES:
        raw = js_path.read_text(encoding="utf-8")
        minified = minify_js_safe(raw)
        out_path = js_path.with_suffix(".min.js")
        out_path.write_text(minified, encoding="utf-8")
        subprocess.run(["node", "--check", str(out_path)], check=True)
        print(f"JS : {js_path.name} ({len(raw)} B) -> {out_path.name} ({len(minified)} B) [node --check OK]")


if __name__ == "__main__":
    main()
