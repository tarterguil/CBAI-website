/**
 * Xử lý gọi API /api/chat (streaming SSE), định dạng Markdown và công thức hóa học (H₂O, Fe³⁺).
 */
(function (global) {
  const SUBSCRIPT_TO_ASCII = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
  };
  const SUPERSCRIPT_TO_ASCII = {
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁺": "+", "⁻": "-",
  };

  function _escapeHtml(str) {
    return (str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /**
   * Làm đẹp công thức hóa học (chỉ số dưới <sub> và điện tích ion <sup>).
   * Áp dụng ngoài các đoạn mã `code` để tránh làm lệch biến toán học.
   */
  function _formatChemicalTokens(htmlSegment) {
    // 1. Chuyển chữ số/dấu chỉ số Unicode (₀-₉, ⁺⁻⁰-⁹) sang thẻ <sub> / <sup>
    let out = htmlSegment.replace(/[₀₁₂₃₄₅₆₇₈₉]+/g, (m) => {
      const digits = m.replace(/[₀-₉]/g, (c) => SUBSCRIPT_TO_ASCII[c] || c);
      return `<sub>${digits}</sub>`;
    });

    out = out.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]*[⁺⁻]+/g, (m) => {
      const ascii = m.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]/g, (c) => SUPERSCRIPT_TO_ASCII[c] || c);
      return `<sup>${ascii}</sup>`;
    });

    // 2. Chuyển ion dạng ^2+, ^3+, ^2-, ^+ (VD: Fe^3+, SO4^2-)
    out = out.replace(/\^([0-9]*[+-])/g, "<sup>$1</sup>");

    // 3. Chuyển công thức hóa học phổ biến dạng ASCII (H2O, Al2(SO4)3, Ca(OH)2...)
    out = out.replace(
      /\b((?:[A-Z][a-z]?\d*|\([A-Za-z0-9]+\)\d*)+)\b/g,
      (token) => {
        // Bỏ qua từ tiếng Anh/viết tắt không phải công thức hóa học (chỉ xử lý khi có chữ số đi kèm nguyên tố)
        if (!/[A-Za-z)]\d/.test(token)) return token;
        if (/^(?:KHTN\d+|C\d+|V\d+|M\d+|H\d+a)$/i.test(token)) return token;
        return token.replace(/(?<=[A-Za-z)])(\d+)/g, "<sub>$1</sub>");
      }
    );

    return out;
  }

  function _formatInlineMarkdown(rawText) {
    const escaped = _escapeHtml(rawText);
    const codeTokens = [];

    // Tạm cất `inline code` để không bị định dạng nhầm
    let text = escaped.replace(/`([^`]+)`/g, (_, code) => {
      const idx = codeTokens.length;
      codeTokens.push(`<code>${code}</code>`);
      return `@@CODE_${idx}@@`;
    });

    text = text.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    text = _formatChemicalTokens(text);

    return text.replace(/@@CODE_(\d+)@@/g, (_, idx) => codeTokens[Number(idx)] || "");
  }

  /**
   * Chuyển văn bản Markdown từ AI sang HTML an toàn, có định dạng công thức hóa học.
   */
  function formatChemAndMarkdown(markdown) {
    const lines = (markdown || "").replace(/\r\n/g, "\n").split("\n");
    const htmlParts = [];
    let listType = null; // "ul" | "ol" | null

    function closeList() {
      if (listType) {
        htmlParts.push(`</${listType}>`);
        listType = null;
      }
    }

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        closeList();
        continue;
      }

      const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (headingMatch) {
        closeList();
        const level = Math.min(4, headingMatch[1].length);
        htmlParts.push(`<h${level}>${_formatInlineMarkdown(headingMatch[2])}</h${level}>`);
        continue;
      }

      const ulMatch = trimmed.match(/^[-*+]\s+(.+)$/);
      if (ulMatch) {
        if (listType !== "ul") {
          closeList();
          listType = "ul";
          htmlParts.push("<ul>");
        }
        htmlParts.push(`<li>${_formatInlineMarkdown(ulMatch[1])}</li>`);
        continue;
      }

      const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
      if (olMatch) {
        if (listType !== "ol") {
          closeList();
          listType = "ol";
          htmlParts.push("<ol>");
        }
        htmlParts.push(`<li>${_formatInlineMarkdown(olMatch[1])}</li>`);
        continue;
      }

      closeList();
      htmlParts.push(`<p>${_formatInlineMarkdown(trimmed)}</p>`);
    }

    closeList();
    return htmlParts.join("");
  }

  /**
   * Gửi danh sách tin nhắn tới POST /api/chat và đọc SSE streaming từng cụm chữ.
   */
  async function sendChatStream({ messages, mode, onMeta, onChunk, onDone, onError }) {
    let response;
    try {
      response = await fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify({
          messages,
          mode: mode || "auto",
          stream: true,
        }),
      });
    } catch {
      onError("Không kết nối được tới máy chủ. Em hãy kiểm tra mạng hoặc server đang chạy chưa nhé!");
      return;
    }

    const contentType = response.headers.get("content-type") || "";
    if (!response.ok) {
      let msg = "Có lỗi xảy ra khi hỏi Thầy/Cô AI.";
      try {
        if (contentType.includes("application/json")) {
          const errJson = await response.json();
          msg = errJson.error || errJson.detail || msg;
        } else {
          const txt = await response.text();
          if (txt) msg = txt;
        }
      } catch {
        // Giữ thông báo mặc định thân thiện
      }
      onError(msg);
      return;
    }

    // Nếu server trả JSON trực tiếp (fallback)
    if (contentType.includes("application/json")) {
      const data = await response.json();
      onDone({
        reply: data.reply || "",
        category: data.type || "ly_thuyet",
      });
      return;
    }

    if (!response.body) {
      onError("Trình duyệt không hỗ trợ đọc phản hồi streaming.");
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullReply = "";
    let detectedCategory = "ly_thuyet";
    let finished = false;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";

      for (const block of parts) {
        const dataLine = block
          .split("\n")
          .find((ln) => ln.startsWith("data: "));
        if (!dataLine) continue;

        let ev;
        try {
          ev = JSON.parse(dataLine.slice(6));
        } catch {
          continue;
        }

        if (ev.type === "meta") {
          detectedCategory = ev.category || detectedCategory;
          if (onMeta) onMeta(ev);
        } else if (ev.type === "chunk") {
          fullReply += ev.content || "";
          if (onChunk) onChunk(fullReply, ev.content || "");
        } else if (ev.type === "done") {
          finished = true;
          onDone({
            reply: ev.reply || fullReply,
            category: ev.category || detectedCategory,
          });
        } else if (ev.type === "error") {
          finished = true;
          onError(ev.message || "Có lỗi xảy ra khi xử lý câu hỏi.");
          return;
        }
      }
    }

    if (!finished) {
      onDone({ reply: fullReply, category: detectedCategory });
    }
  }

  global.KHTN8Chat = {
    formatChemAndMarkdown,
    sendChatStream,
  };
})(window);
