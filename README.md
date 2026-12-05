# 🌸 KHTN8 AI Tutor — Trợ lý Hóa học KHTN 8 (CTST)

Chatbot AI hỗ trợ học sinh lớp 8 học phần **Hóa học (Bài 3 → Bài 11)** sách giáo khoa **Khoa học tự nhiên 8 – Chân trời sáng tạo (CTST)**, dùng **Python + LangGraph + FastAPI** và giao diện thuần **HTML/CSS/JS** tông trắng–hồng.

---

## ✨ Tính năng chính
- **Cân bằng PTHH chính xác** bằng thuật toán ma trận Python (`tools.py`), kèm giải thích từng bước.
- **Tính toán chuẩn SGK CTST:** dùng **24,79 L/mol** ở điều kiện chuẩn (25 °C, 1 bar), nguyên tử lượng chuẩn (`Cl = 35,5`), tính `n`, `m`, `V`, `M`, `C_M`, `C%`, tỉ khối chất khí.
- **Giải thích lý thuyết & Mind Map:** vẽ sơ đồ tư duy SVG trực quan (tải lười `mindmap.min.js`), có nút phóng to và tải ảnh PNG.
- **Tài khoản Email & chế độ Khách:**
  - **Khách:** chat bình thường, **không lưu** lịch sử.
  - **Đăng nhập / Đăng ký bằng Email:** lưu, tìm kiếm, đổi tên, mở lại và xóa cuộc trò chuyện riêng trong `localStorage`.

---

## 🚀 Cách chạy Local

1. **Cài thư viện Python:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Tạo file `.env`** từ `.env.example` và điền `DEEPSEEK_API_KEY`:
   ```env
   DEEPSEEK_API_KEY=<dán key của bạn>
   DEEPSEEK_BASE_URL=https://api.deepseek.com
   DEEPSEEK_MODEL=deepseek-chat
   ```
   *(Nếu chưa điền API key, hệ thống vẫn chạy được ở chế độ `local_fallback` để test tính toán, PTHH và các chủ đề cơ bản.)*

3. **Khởi động server local:**
   ```bash
   python -m uvicorn api.index:app --host 127.0.0.1 --port 8000
   ```
   Mở trình duyệt tại: **http://127.0.0.1:8000**

4. **Chạy kiểm thử:**
   ```bash
   python test_stage1.py
   python test_stage2.py
   python test_stage4_20plus.py
   ```

5. **Nén lại CSS/JS sau khi chỉnh sửa giao diện:**
   Nếu bạn chỉnh sửa `public/css/style.css` hoặc các file trong `public/js/*.js`, hãy chạy lại:
   ```bash
   python scripts/minify_assets.py
   ```

---

## ☁️ Cách Deploy lên Vercel (khi đã chỉnh sửa xong)

1. Đẩy code lên GitHub (đảm bảo file `.env` KHÔNG nằm trong commit — đã có sẵn trong `.gitignore`).
2. Vào **Vercel → Add New Project → Import repository**.
3. Trong **Settings → Environment Variables**, thêm:
   - `DEEPSEEK_API_KEY`
   - `DEEPSEEK_BASE_URL` (mặc định `https://api.deepseek.com`)
   - `DEEPSEEK_MODEL` (mặc định `deepseek-chat`)
4. Bấm **Deploy**. File `vercel.json` đã cấu hình sẵn để định tuyến `/api/*` sang `api/index.py` và phục vụ tĩnh thư mục `public/`.
5. Sau khi deploy, kiểm tra `/api/health` và thử gửi 1 câu hỏi trên link production.

> ⚠️ *Lưu ý: AI có thể sai, hãy đối chiếu với sách giáo khoa.*
