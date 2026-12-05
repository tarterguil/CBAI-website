/**
 * Trình vẽ sơ đồ tư duy (Mind Map) bằng SVG thuần từ dữ liệu Markdown phân cấp.
 * Không phụ thuộc CDN ngoài, chạy nhanh trên điện thoại và hỗ trợ Phóng to / Tải ảnh PNG.
 */
(function (global) {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function _cleanLabel(text) {
    return (text || "")
      .replace(/\*\*(.*?)\*\*/g, "$1")
      .replace(/`([^`]+)`/g, "$1")
      .trim();
  }

  /**
   * Chuyển Markdown phân cấp (#, ##, -, *) thành cây { label, level, children }.
   */
  function parseMarkdownTree(mdText) {
    const cleaned = (mdText || "")
      .replace(/^```(?:markdown|md)?\s*\n?/i, "")
      .replace(/\n?```\s*$/i, "")
      .trim();

    const lines = cleaned.split(/\r?\n/).filter((l) => l.trim().length > 0);
    const root = { label: "Sơ đồ tư duy KHTN 8", level: 0, children: [] };
    let currentBranch = null;
    let currentSub = null;

    for (const rawLine of lines) {
      const trimmed = rawLine.trim();

      if (/^#\s+/.test(trimmed)) {
        root.label = _cleanLabel(trimmed.replace(/^#\s+/, ""));
        currentBranch = null;
        currentSub = null;
      } else if (/^##\s+/.test(trimmed)) {
        currentBranch = {
          label: _cleanLabel(trimmed.replace(/^##\s+/, "")),
          level: 1,
          children: [],
        };
        root.children.push(currentBranch);
        currentSub = null;
      } else if (/^###\s+/.test(trimmed)) {
        if (!currentBranch) {
          currentBranch = { label: "Nội dung chính", level: 1, children: [] };
          root.children.push(currentBranch);
        }
        currentSub = {
          label: _cleanLabel(trimmed.replace(/^###\s+/, "")),
          level: 2,
          children: [],
        };
        currentBranch.children.push(currentSub);
      } else if (/^[-*+]\s+/.test(trimmed) || /^\d+\.\s+/.test(trimmed)) {
        const indent = rawLine.search(/\S/);
        const label = _cleanLabel(trimmed.replace(/^(?:[-*+]|\d+\.)\s+/, ""));
        if (!label) continue;

        if (!currentBranch) {
          currentBranch = { label: "Ý chính", level: 1, children: [] };
          root.children.push(currentBranch);
        }

        if (indent >= 2 && currentSub) {
          currentSub.children.push({ label, level: 3, children: [] });
        } else {
          currentSub = { label, level: 2, children: [] };
          currentBranch.children.push(currentSub);
        }
      }
    }

    if (root.children.length === 0 && cleaned) {
      root.children.push({ label: _cleanLabel(cleaned.slice(0, 70)), level: 1, children: [] });
    }
    return root;
  }

  function _measureWidth(text, fontSize) {
    // Ước lượng độ rộng chữ tiếng Việt gọn gàng cho SVG
    const approx = Math.ceil(text.length * fontSize * 0.56) + 28;
    return Math.max(96, Math.min(340, approx));
  }

  function _wrapLines(text, maxChars) {
    if (text.length <= maxChars) return [text];
    const words = text.split(/\s+/);
    const lines = [];
    let current = "";
    for (const w of words) {
      if ((current + " " + w).trim().length > maxChars && current) {
        lines.push(current);
        current = w;
      } else {
        current = (current + " " + w).trim();
      }
    }
    if (current) lines.push(current);
    return lines.slice(0, 3);
  }

  /**
   * Tính toán tọa độ cây theo chiều trái -> phải.
   */
  function _layoutTree(root) {
    const levelGapX = 48;
    const rowGapY = 14;
    const padding = 24;

    // Gán kích thước từng node
    function measureNode(node) {
      const fontSize = node.level === 0 ? 15 : node.level === 1 ? 13.5 : 12.5;
      const maxChars = node.level === 0 ? 28 : 34;
      node.lines = _wrapLines(node.label, maxChars);
      const longestLine = node.lines.reduce((m, ln) => Math.max(m, ln.length), 0);
      node.w = _measureWidth("x".repeat(longestLine), fontSize);
      node.h = Math.max(34, node.lines.length * (fontSize + 5) + 16);
      node.fontSize = fontSize;
      node.children.forEach(measureNode);
    }
    measureNode(root);

    // Tính chiều cao subtree để đặt node cha nằm chính giữa các node con
    function computeSubtreeHeight(node) {
      if (!node.children.length) {
        node.subtreeH = node.h;
        return node.subtreeH;
      }
      let total = 0;
      node.children.forEach((child, idx) => {
        total += computeSubtreeHeight(child);
        if (idx > 0) total += rowGapY;
      });
      node.subtreeH = Math.max(node.h, total);
      return node.subtreeH;
    }
    computeSubtreeHeight(root);

    let maxX = 0;
    function assignPos(node, x, topY) {
      node.x = x;
      node.y = topY + (node.subtreeH - node.h) / 2;
      maxX = Math.max(maxX, node.x + node.w);

      let cursorY = topY;
      if (node.children.length) {
        const childrenTotal =
          node.children.reduce((s, c) => s + c.subtreeH, 0) +
          rowGapY * (node.children.length - 1);
        if (childrenTotal < node.subtreeH) {
          cursorY += (node.subtreeH - childrenTotal) / 2;
        }
      }
      for (const child of node.children) {
        assignPos(child, x + node.w + levelGapX, cursorY);
        cursorY += child.subtreeH + rowGapY;
      }
    }
    assignPos(root, padding, padding);

    return {
      width: Math.ceil(maxX + padding),
      height: Math.ceil(root.subtreeH + padding * 2),
    };
  }

  function _svgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      el.setAttribute(k, String(v));
    }
    return el;
  }

  /**
   * Vẽ phần tử <svg> hoàn chỉnh cho một chuỗi Markdown mind map.
   */
  function renderMindmapSVG(mdText) {
    const root = parseMarkdownTree(mdText);
    const { width, height } = _layoutTree(root);

    const svg = _svgEl("svg", {
      xmlns: SVG_NS,
      viewBox: `0 0 ${width} ${height}`,
      width,
      height,
      role: "img",
      "aria-label": root.label,
    });

    // Nền trắng hồng nhẹ + định nghĩa gradient cho node gốc
    const defs = _svgEl("defs");
    const grad = _svgEl("linearGradient", { id: "mm-root-grad", x1: "0%", y1: "0%", x2: "100%", y2: "100%" });
    grad.appendChild(_svgEl("stop", { offset: "0%", "stop-color": "#FF6FA5" }));
    grad.appendChild(_svgEl("stop", { offset: "100%", "stop-color": "#E84C88" }));
    defs.appendChild(grad);
    svg.appendChild(defs);

    svg.appendChild(_svgEl("rect", { x: 0, y: 0, width, height, rx: 16, fill: "#FFFAFD" }));

    const branchColors = ["#FF6FA5", "#E84C88", "#F472B6", "#FB7185", "#EC4899"];

    function drawEdges(node, branchIdx) {
      node.children.forEach((child, idx) => {
        const colorIdx = node.level === 0 ? idx : branchIdx;
        const strokeColor = branchColors[colorIdx % branchColors.length];
        const x1 = node.x + node.w;
        const y1 = node.y + node.h / 2;
        const x2 = child.x;
        const y2 = child.y + child.h / 2;
        const cx = (x1 + x2) / 2;

        svg.appendChild(
          _svgEl("path", {
            d: `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`,
            fill: "none",
            stroke: strokeColor,
            "stroke-width": node.level === 0 ? 2.4 : 1.7,
            "stroke-opacity": node.level === 0 ? 0.85 : 0.65,
          })
        );
        drawEdges(child, colorIdx);
      });
    }

    function drawNodes(node, branchIdx) {
      let fill = "#FFFFFF";
      let stroke = "#FFD0E2";
      let textColor = "#3A2A33";
      let fontWeight = "500";

      if (node.level === 0) {
        fill = "url(#mm-root-grad)";
        stroke = "#E84C88";
        textColor = "#FFFFFF";
        fontWeight = "700";
      } else if (node.level === 1) {
        fill = "#FFE0EC";
        stroke = "#FF6FA5";
        textColor = "#3A2A33";
        fontWeight = "700";
      }

      const g = _svgEl("g");
      g.appendChild(
        _svgEl("rect", {
          x: node.x,
          y: node.y,
          width: node.w,
          height: node.h,
          rx: 12,
          fill,
          stroke,
          "stroke-width": node.level <= 1 ? 1.6 : 1.2,
        })
      );

      const lineHeight = node.fontSize + 4;
      const startY = node.y + (node.h - (node.lines.length - 1) * lineHeight) / 2 + node.fontSize * 0.35;

      const textEl = _svgEl("text", {
        x: node.x + node.w / 2,
        y: startY,
        "text-anchor": "middle",
        fill: textColor,
        "font-family": "Inter, Arial, sans-serif",
        "font-size": node.fontSize,
        "font-weight": fontWeight,
      });

      node.lines.forEach((line, i) => {
        const tspan = _svgEl("tspan", {
          x: node.x + node.w / 2,
          dy: i === 0 ? 0 : lineHeight,
        });
        tspan.textContent = line;
        textEl.appendChild(tspan);
      });

      g.appendChild(textEl);
      svg.appendChild(g);

      node.children.forEach((child, idx) => {
        drawNodes(child, node.level === 0 ? idx : branchIdx);
      });
    }

    drawEdges(root, 0);
    drawNodes(root, 0);
    return svg;
  }

  /**
   * Tải sơ đồ tư duy dưới dạng ảnh PNG (chất lượng 2x).
   */
  function downloadMindmapPng(svgEl, filename) {
    if (!svgEl) return;
    const width = Number(svgEl.getAttribute("width")) || 800;
    const height = Number(svgEl.getAttribute("height")) || 500;
    const serializer = new XMLSerializer();
    const svgStr = serializer.serializeToString(svgEl);
    const svgBlob = new Blob([svgStr], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);

    const img = new Image();
    img.onload = function () {
      const scale = 2;
      const canvas = document.createElement("canvas");
      canvas.width = width * scale;
      canvas.height = height * scale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#FFFAFD";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);

      canvas.toBlob((pngBlob) => {
        if (!pngBlob) return;
        const a = document.createElement("a");
        a.href = URL.createObjectURL(pngBlob);
        a.download = (filename || "mindmap-khtn8") + ".png";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }, "image/png");
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      // Dự phòng tải file SVG nếu trình duyệt chặn xuất PNG
      const a = document.createElement("a");
      a.href = URL.createObjectURL(svgBlob);
      a.download = (filename || "mindmap-khtn8") + ".svg";
      document.body.appendChild(a);
      a.click();
      a.remove();
    };
    img.src = url;
  }

  global.KHTN8Mindmap = {
    parseMarkdownTree,
    renderMindmapSVG,
    downloadMindmapPng,
  };
})(window);
