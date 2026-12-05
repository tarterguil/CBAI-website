# 🌸 KHTN8 AI Tutor — Chatbot giải bài Hóa KHTN 8 (CTST)

> File này dành cho **Antigravity** đọc và thực hiện. Hãy làm **tuần tự theo 4 giai đoạn** ở mục 5.
> Sau mỗi giai đoạn: chạy thử, sửa lỗi, rồi mới sang giai đoạn tiếp theo.

---

## 1. Mục tiêu (Mission)

Xây dựng website chatbot AI giúp **học sinh lớp 8** học **Khoa học tự nhiên 8 – bộ Chân trời sáng tạo (CTST)**, tập trung phần **Hóa học (bài 3 → bài 11)**.

Chatbot phải:
- Giải thích dễ hiểu, từng bước, đúng chương trình lớp 8.
- Tính toán chính xác (không để AI "đoán" số học).
- Giao diện thân thiện, màu hồng – trắng, nhanh, nhẹ.

**Người dùng:** học sinh lớp 8 (đọc trên điện thoại là chính → ưu tiên mobile-first).

---

## 2. Tính năng

### 2.1 Giải bài Hóa (bài 3 – 11)
Gợi ý nội dung từng bài (**kiểm tra lại theo SGK CTST**, sửa nếu lệch):

| Bài | Chủ đề gợi ý |
|-----|--------------|
| 3 | Mol và tỉ khối chất khí |
| 4 | Dung dịch và nồng độ |
| 5 | Định luật bảo toàn khối lượng và phương trình hóa học |
| 6 | Tính theo phương trình hóa học |
| 7 | Tốc độ phản ứng và chất xúc tác |
| 8 | Acid |
| 9 | Base và thang pH |
| 10 | Oxide |
| 11 | Muối |

Các chức năng giải:
- **Giải PTHH:** cân bằng phương trình, nêu loại phản ứng, giải thích từng bước.
- **Tính toán:** khối lượng (m), thể tích khí (V), số mol (n), khối lượng mol (g/mol), nồng độ mol (CM), nồng độ %, tỉ khối…
- **Bài về Base, nồng độ mol, Muối, Acid, Oxide…** theo đúng chương trình.
- **Mind map học thuộc:** AI tạo sơ đồ tư duy cho từng bài/chủ đề.
- **Quick boxes:** các nút gợi ý, học sinh **chỉ cần bấm** là gửi câu hỏi mẫu (VD: "Cân bằng PTHH", "Tính số mol", "Mind map bài Acid").
- **Lưu trò chuyện:** giữ lịch sử chat, mở lại được, xóa được.

### 2.2 Quy ước khoa học (đưa vào system prompt)
- Thể tích mol chất khí ở điều kiện chuẩn (25 °C, 1 bar): **24,79 L/mol** (theo CTST).
- Luôn ghi **đơn vị** và **công thức dùng**; làm tròn theo yêu cầu đề (mặc định 2 chữ số thập phân).
- Dùng khối lượng nguyên tử theo SGK (H=1, C=12, N=14, O=16, Na=23, Mg=24, Al=27, S=32, Cl=35,5, K=39, Ca=40, Fe=56, Cu=64, Zn=65…).
- Chỉ trả lời trong phạm vi KHTN 8; câu hỏi ngoài phạm vi thì nhẹ nhàng nhắc lại.
- Giọng văn: thân thiện, ngắn gọn, giải thích như thầy/cô giáo, không dùng kiến thức quá chương trình lớp 8.

---

## 3. Công nghệ

| Phần | Công nghệ |
|------|-----------|
| Backend / AI | **Python + LangGraph** |
| Frontend | **HTML + CSS + JavaScript** (thuần, không framework nặng) |
| Font | **Inter** (Google Fonts) |
| Model | DeepSeek chat (xem mục 6) |
| Deploy | **Vercel** (Python serverless function + static frontend) |

Thư viện gợi ý: `langgraph`, `langchain-openai` (hoặc `openai`), `fastapi` (hoặc handler thuần của Vercel), `sympy` hoặc code Python thuần cho tính toán.

---

## 4. Cấu trúc thư mục đề xuất

```
khtn8-ai-tutor/
├── api/
│   ├── index.py            # Entry point cho Vercel (endpoint /api/chat)
│   ├── graph.py            # Định nghĩa LangGraph
│   ├── prompts.py          # System prompt + prompt theo từng loại bài
│   └── tools.py            # Hàm tính toán (mol, khối lượng, thể tích, nồng độ...)
├── public/
│   ├── index.html
│   ├── css/style.css
│   └── js/
│       ├── app.js          # Logic chính
│       ├── chat.js         # Gửi/nhận tin nhắn, streaming
│       ├── storage.js      # Lưu trò chuyện (localStorage)
│       └── mindmap.js      # Vẽ mind map
├── requirements.txt
├── vercel.json
├── .env.example            # Mẫu biến môi trường (KHÔNG chứa key thật)
├── .gitignore              # Phải có .env
└── read.md                 # File này
```

---

## 5. Kế hoạch — 4 giai đoạn

### 🧱 Giai đoạn 1 — Backend

**Mục tiêu:** có LangGraph chạy được local, chưa cần giao diện.

- [ ] Tạo cấu trúc thư mục, `requirements.txt`, `.gitignore`, `.env.example`.
- [ ] Viết `tools.py`: các hàm tính toán chính xác bằng Python
  - `tinh_mol(m, M)`, `tinh_khoi_luong(n, M)`, `tinh_the_tich_khi(n)` (24,79 L/mol)
  - `tinh_nong_do_mol(n, V)`, `tinh_nong_do_phan_tram(m_ct, m_dd)`
  - `khoi_luong_mol(cong_thuc)` — tách công thức hóa học và cộng khối lượng nguyên tử
  - `can_bang_pthh(phuong_trinh)` — cân bằng (có thể dùng ma trận/sympy)
- [ ] Viết `prompts.py`: system prompt (mục 2.2) + prompt riêng cho: giải PTHH, bài tính toán, giải thích lý thuyết, tạo mind map.
- [ ] Viết `graph.py` với LangGraph, gồm các node:
  1. **classify** — phân loại câu hỏi (PTHH / tính toán / lý thuyết / mind map / ngoài phạm vi)
  2. **solve_chem** — giải bài, gọi tool tính toán khi cần
  3. **explain** — giải thích lý thuyết
  4. **mindmap** — sinh mind map dạng Markdown phân cấp hoặc JSON
  5. **format** — chuẩn hóa câu trả lời cuối
- [ ] Test local bằng script đơn giản với ~10 câu hỏi mẫu (cân bằng PTHH, tính mol, nồng độ…).

**Hoàn thành khi:** chạy `python` gọi graph và nhận câu trả lời đúng cho các câu mẫu.

---

### 🔌 Giai đoạn 2 — API Connect

**Mục tiêu:** nối model AI và mở endpoint cho frontend.

- [ ] Kết nối model DeepSeek qua biến môi trường (mục 6).
- [ ] Tạo endpoint `POST /api/chat`:
  - Input: `{ "messages": [...], "mode": "auto|pthh|tinh_toan|mindmap" }`
  - Output: streaming (SSE) hoặc JSON `{ "reply": "...", "type": "..." }`
- [ ] Xử lý lỗi: hết hạn mức, timeout, key sai → trả thông báo thân thiện cho học sinh.
- [ ] Giới hạn: độ dài tin nhắn, số tin nhắn gửi lên (chỉ gửi N tin gần nhất để tiết kiệm token).
- [ ] CORS cơ bản, kiểm tra input.
- [ ] Cấu hình `vercel.json` để route `/api/*` sang Python và phục vụ `public/`.
- [ ] Test endpoint bằng `curl` / Postman.

**Hoàn thành khi:** `curl` tới `/api/chat` trả về đáp án đúng, không lộ API key.

---

### 🎨 Giai đoạn 3 — Frontend

**Mục tiêu:** giao diện học sinh đẹp, nhanh, dùng tốt trên điện thoại.

**Phong cách:**
- Tông **hồng + trắng** (gợi ý: nền `#FFFFFF` / `#FFF5F8`, chính `#FF6FA5`, đậm `#E84C88`, nhạt `#FFE0EC`, chữ `#3A2A33`).
- Font **Inter** (400 / 500 / 600 / 700), bo góc lớn, bóng nhẹ, khoảng trắng thoáng.
- Mobile-first, responsive; chạy tốt từ 360px.

**Việc cần làm:**
- [ ] `index.html`: header (logo + tên), khu vực chat, ô nhập, thanh quick boxes, sidebar/ngăn kéo lịch sử trò chuyện.
- [ ] **Quick boxes** (bấm là gửi), ví dụ:
  - ⚖️ Cân bằng PTHH
  - 🧮 Tính số mol
  - 💧 Nồng độ mol
  - 🧪 Acid – Base – Muối
  - 🗺️ Tạo mind map
  - 📝 Giải thích bài 5 (hoặc bài khác)
- [ ] Hiển thị công thức hóa học đẹp (chỉ số dưới/trên: H₂O, Fe³⁺) và Markdown trong câu trả lời.
- [ ] **Mind map:** render từ dữ liệu AI trả về (gợi ý dùng thư viện nhẹ như markmap hoặc Mermaid mindmap qua CDN; hoặc tự vẽ bằng SVG). Có nút phóng to / tải ảnh.
- [ ] **Lưu trò chuyện:** dùng `localStorage` — tạo cuộc trò chuyện mới, mở lại, đổi tên, xóa.
- [ ] Hiệu ứng "đang trả lời…", hiển thị streaming từng chữ.
- [ ] Xử lý lỗi hiển thị thân thiện, nút thử lại.

**Hoàn thành khi:** chat được, quick boxes chạy, lịch sử lưu và mở lại được, mind map hiển thị.

---

### ✨ Giai đoạn 4 — Final Touch

**Mục tiêu:** tối ưu, kiểm thử, deploy.

- [ ] **Tối ưu:** nén/minify CSS/JS, chỉ tải font Inter các weight cần dùng (`display=swap`), lazy-load thư viện mind map, không dùng thư viện thừa.
- [ ] **Kiểm thử nội dung:** test ít nhất 20 bài mẫu của bài 3–11, so với đáp án sách/vietjack; sửa prompt nếu AI sai.
- [ ] **Kiểm thử giao diện:** điện thoại, máy tính bảng, desktop; Chrome/Safari.
- [ ] Accessibility cơ bản: tương phản màu, cỡ chữ ≥ 16px, nút bấm đủ lớn.
- [ ] Thêm trang/mục "Hướng dẫn sử dụng" ngắn và dòng lưu ý: *"AI có thể sai, hãy đối chiếu với sách giáo khoa."*
- [ ] **Deploy Vercel:** đẩy lên GitHub → import vào Vercel → thêm biến môi trường → deploy → test bản production.
- [ ] Viết `README` ngắn (cách chạy local, cách deploy).

**Hoàn thành khi:** web chạy ổn trên link Vercel, không lỗi console, không lộ key.

---

## 6. Cấu hình API & bảo mật ⚠️

**KHÔNG ghi API key vào code hay vào file này.** Chỉ đặt trong biến môi trường:

```env
# .env (local) và Vercel → Settings → Environment Variables
DEEPSEEK_API_KEY=<dán key vào đây>
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

Ghi chú:
- Tên `deepseek/deepseek-chat` là dạng slug của **OpenRouter**. Nếu gọi **trực tiếp DeepSeek** (key dạng `sk-...` của DeepSeek) thì dùng model `deepseek-chat` và base URL `https://api.deepseek.com`. Nếu dùng OpenRouter thì đổi `DEEPSEEK_BASE_URL=https://openrouter.ai/api/v1` và `DEEPSEEK_MODEL=deepseek/deepseek-chat`.
- API tương thích chuẩn OpenAI → dùng `ChatOpenAI` của `langchain-openai` với `base_url` và `api_key` đọc từ env.
- Key chỉ dùng ở **backend**; frontend không bao giờ chứa key.
- `.env` phải nằm trong `.gitignore`.

---

## 7. Nguồn tham khảo nội dung

Dùng để đối chiếu kiến thức, ví dụ và đáp án (không sao chép nguyên văn vào sản phẩm):

- https://vietjack.com/khoa-hoc-tu-nhien-8-kn/index.jsp
- https://vietjack.com/khoa-hoc-tu-nhien-8-kn/trac-nghiem-khoa-hoc-tu-nhien-lop-8.jsp
- https://vietjack.com/de-kiem-tra-lop-8/de-thi-khoa-hoc-tu-nhien-8.jsp
- https://vietjack.com/giao-an-khoa-hoc-tu-nhien-8/index.jsp

---

## 8. Quy tắc làm việc cho Antigravity

1. Đọc hết file này trước, rồi lập kế hoạch ngắn cho từng giai đoạn.
2. Làm **đúng thứ tự** 1 → 2 → 3 → 4; xong mỗi giai đoạn tóm tắt những gì đã làm.
3. Viết code **dễ đọc, có comment tiếng Việt** ở những chỗ quan trọng (người dùng đọc/sửa được nhưng chưa quen viết từ đầu).
4. Giữ đơn giản: không thêm framework hay tính năng ngoài danh sách.
5. Không bao giờ đưa API key vào code/commit.
6. Gặp chỗ chưa rõ: chọn phương án đơn giản nhất và ghi chú lại lựa chọn.
