/**
 * Logic chính điều phối giao diện KHTN8 AI Tutor:
 * - Chế độ Khách (Guest): chat bình thường trong phiên hiện tại, KHÔNG lưu lịch sử.
 * - Đăng nhập / Đăng ký: lưu, tìm kiếm, mở lại, đổi tên, xóa cuộc trò chuyện theo tài khoản.
 * - Layout giống ảnh mẫu (sidebar nổi bên trái, hero giữa màn hình, ô nhập viền gradient, 3 cột thẻ gợi ý).
 * - Streaming từng chữ, hiệu ứng "đang trả lời...", nút Thử lại, Mind map SVG + Modal phóng to + Tải ảnh.
 */
(function (global) {
  const Storage = global.KHTN8Storage;
  const Chat = global.KHTN8Chat;

  const CATEGORY_LABELS = {
    pthh: "⚖️ Cân bằng PTHH",
    tinh_toan: "🧮 Tính toán Hóa 8",
    ly_thuyet: "📘 Lý thuyết KHTN 8",
    mindmap: "🗺️ Sơ đồ tư duy",
    ngoai_pham_vi: "💡 Nhắc nhở phạm vi",
  };

  // Tham chiếu DOM chính
  const appShell = document.getElementById("app-shell");
  const mainArea = document.getElementById("main-area");
  const sidebar = document.getElementById("sidebar");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");
  const openSidebarBtn = document.getElementById("open-sidebar-btn");
  const toggleSidebarBtn = document.getElementById("toggle-sidebar-btn");
  const newChatBtn = document.getElementById("new-chat-btn");
  const topNewChatBtn = document.getElementById("top-new-chat-btn");
  const composerNewBtn = document.getElementById("composer-new-btn");

  const searchChatsInput = document.getElementById("search-chats-input");
  const saveStatusBadge = document.getElementById("save-status-badge");
  const guestSidebarNotice = document.getElementById("guest-sidebar-notice");
  const sidebarLoginCta = document.getElementById("sidebar-login-cta");
  const historyList = document.getElementById("history-list");

  // Thẻ user & nút đăng nhập
  const userAvatar = document.getElementById("user-avatar");
  const userDisplayName = document.getElementById("user-display-name");
  const userSubtext = document.getElementById("user-subtext");
  const authActionBtn = document.getElementById("auth-action-btn");
  const topAuthPill = document.getElementById("top-auth-pill");

  // Hero, vùng chat & composer
  const welcomeHero = document.getElementById("welcome-hero");
  const heroGreeting = document.getElementById("hero-greeting");
  const heroQuickCards = document.getElementById("hero-quick-cards");
  const compactQuickBar = document.getElementById("compact-quick-bar");
  const messagesContainer = document.getElementById("messages-container");
  const chatScroll = document.getElementById("chat-scroll");
  const errorBanner = document.getElementById("error-banner");
  const errorText = document.getElementById("error-text");
  const retryBtn = document.getElementById("retry-btn");

  const modeSelect = document.getElementById("mode-select");
  const chatForm = document.getElementById("chat-form");
  const chatInput = document.getElementById("chat-input");
  const charHint = document.getElementById("char-hint");
  const sendBtn = document.getElementById("send-btn");

  // Modal Auth
  const authModal = document.getElementById("auth-modal");
  const authModalBackdrop = document.getElementById("auth-modal-backdrop");
  const authCloseBtn = document.getElementById("auth-close-btn");
  const tabLogin = document.getElementById("tab-login");
  const tabRegister = document.getElementById("tab-register");
  const authForm = document.getElementById("auth-form");
  const authEmail = document.getElementById("auth-email");
  const authDisplayNameField = document.getElementById("auth-displayname-field");
  const authDisplayName = document.getElementById("auth-displayname");
  const authPassword = document.getElementById("auth-password");
  const authError = document.getElementById("auth-error");
  const authSubmitBtn = document.getElementById("auth-submit-btn");
  const googleAuthWrap = document.getElementById("google-auth-wrap");
  const googleLoginBtn = document.getElementById("google-login-btn");
  const authProviderNote = document.getElementById("auth-provider-note");

  // Modal Help
  const helpFab = document.getElementById("help-fab");
  const helpModal = document.getElementById("help-modal");
  const helpModalBackdrop = document.getElementById("help-modal-backdrop");
  const helpCloseBtn = document.getElementById("help-close-btn");

  // Modal Mind map
  const modal = document.getElementById("mindmap-modal");
  const modalBackdrop = document.getElementById("modal-backdrop");
  const modalCloseBtn = document.getElementById("modal-close-btn");
  const modalStage = document.getElementById("modal-svg-stage");
  const zoomInBtn = document.getElementById("zoom-in-btn");
  const zoomOutBtn = document.getElementById("zoom-out-btn");
  const zoomResetBtn = document.getElementById("zoom-reset-btn");
  const modalDownloadBtn = document.getElementById("modal-download-btn");
  const topHelpBtn = document.getElementById("top-help-btn");

  let activeConv = null;
  let isSending = false;
  let lastFailedPayload = null;
  let currentModalMarkdown = "";
  let modalZoom = 1;
  let authMode = "login"; // "login" | "register"
  let searchQuery = "";
  let mindmapLoadPromise = null;

  /**
   * Tải lười (lazy-load) thư viện vẽ mind map khi có sơ đồ tư duy cần hiển thị.
   */
  function _ensureMindmapLoaded() {
    if (global.KHTN8Mindmap) return Promise.resolve(global.KHTN8Mindmap);
    if (mindmapLoadPromise) return mindmapLoadPromise;

    mindmapLoadPromise = new Promise((resolve, reject) => {
      function loadScript(src, onErr) {
        const s = document.createElement("script");
        s.src = src;
        s.async = true;
        s.onload = () => {
          if (global.KHTN8Mindmap) resolve(global.KHTN8Mindmap);
          else reject(new Error("Mindmap module unavailable"));
        };
        s.onerror = onErr;
        document.head.appendChild(s);
      }
      loadScript("/js/mindmap.min.js?v=3", () => {
        loadScript("/js/mindmap.js?v=3", () => reject(new Error("Không tải được mindmap.js")));
      });
    });
    return mindmapLoadPromise;
  }

  function _isMobileViewport() {
    return global.innerWidth < 840;
  }

  function _openSidebar() {
    if (_isMobileViewport()) {
      sidebar.classList.add("open");
      sidebarBackdrop.classList.add("active");
    } else {
      appShell.classList.remove("sidebar-collapsed");
    }
  }

  function _closeSidebar() {
    if (_isMobileViewport()) {
      sidebar.classList.remove("open");
      sidebarBackdrop.classList.remove("active");
    } else {
      appShell.classList.add("sidebar-collapsed");
    }
  }

  function _toggleSidebar() {
    if (_isMobileViewport()) {
      if (sidebar.classList.contains("open")) _closeSidebar();
      else _openSidebar();
    } else {
      appShell.classList.toggle("sidebar-collapsed");
    }
  }

  function _scrollToBottom() {
    chatScroll.scrollTop = chatScroll.scrollHeight;
  }

  function _looksLikeMindmap(category, text) {
    if (category === "mindmap") return true;
    const t = (text || "").trim();
    return /^#\s+.+/m.test(t) && /^##\s+.+/m.test(t);
  }

  function _attachMindmapCard(container, markdownText) {
    const card = document.createElement("div");
    card.className = "mindmap-card";

    const toolbar = document.createElement("div");
    toolbar.className = "mindmap-toolbar";

    const title = document.createElement("span");
    title.className = "mindmap-toolbar-title";
    title.textContent = "🗺️ Sơ đồ tư duy";

    const actions = document.createElement("div");
    actions.className = "mindmap-toolbar-actions";

    const zoomBtn = document.createElement("button");
    zoomBtn.type = "button";
    zoomBtn.className = "btn-tool";
    zoomBtn.textContent = "🔍 Phóng to";

    const dlBtn = document.createElement("button");
    dlBtn.type = "button";
    dlBtn.className = "btn-tool btn-tool-primary";
    dlBtn.textContent = "⬇ Tải ảnh";

    actions.appendChild(zoomBtn);
    actions.appendChild(dlBtn);
    toolbar.appendChild(title);
    toolbar.appendChild(actions);

    const canvas = document.createElement("div");
    canvas.className = "mindmap-canvas";
    canvas.textContent = "Đang vẽ sơ đồ tư duy...";

    const details = document.createElement("details");
    details.className = "mindmap-raw-toggle";
    const summary = document.createElement("summary");
    summary.textContent = "Xem dạng chữ tóm tắt";
    const rawBody = document.createElement("div");
    rawBody.className = "bubble-body";
    rawBody.innerHTML = Chat.formatChemAndMarkdown(markdownText);
    details.appendChild(summary);
    details.appendChild(rawBody);

    let renderedSvg = null;
    _ensureMindmapLoaded()
      .then((mm) => {
        canvas.textContent = "";
        renderedSvg = mm.renderMindmapSVG(markdownText);
        canvas.appendChild(renderedSvg);
      })
      .catch(() => {
        canvas.textContent = "Không tải được khung vẽ SVG. Em xem dạng chữ tóm tắt bên dưới nhé!";
      });

    zoomBtn.addEventListener("click", () => _openMindmapModal(markdownText));
    dlBtn.addEventListener("click", () => {
      _ensureMindmapLoaded().then((mm) => {
        const targetSvg = renderedSvg || mm.renderMindmapSVG(markdownText);
        mm.downloadMindmapPng(targetSvg, "mindmap-khtn8");
      });
    });

    card.appendChild(toolbar);
    card.appendChild(canvas);
    card.appendChild(details);
    container.appendChild(card);
  }

  function _createMessageElement(msg) {
    const row = document.createElement("div");
    row.className = `message-row ${msg.role}`;

    if (msg.role === "assistant") {
      const avatar = document.createElement("div");
      avatar.className = "avatar";
      avatar.textContent = "🌸";
      row.appendChild(avatar);
    }

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    if (msg.role === "assistant") {
      const meta = document.createElement("div");
      meta.className = "bubble-meta";
      meta.textContent = CATEGORY_LABELS[msg.type] || "🌸 Thầy/Cô AI KHTN 8";
      bubble.appendChild(meta);

      const body = document.createElement("div");
      body.className = "bubble-body";
      if (msg.isTyping) {
        body.innerHTML =
          '<div class="typing-dots"><span class="typing-label">Đang trả lời</span><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>';
      } else if (_looksLikeMindmap(msg.type, msg.content)) {
        _attachMindmapCard(body, msg.content);
      } else {
        body.innerHTML = Chat.formatChemAndMarkdown(msg.content);
      }
      bubble.appendChild(body);
    } else {
      const body = document.createElement("div");
      body.className = "bubble-body";
      body.textContent = msg.content;
      bubble.appendChild(body);
    }

    row.appendChild(bubble);
    return row;
  }

  // ==========================================================================
  // CẬP NHẬT TRẠNG THÁI TÀI KHOẢN (KHÁCH / ĐÃ ĐĂNG NHẬP)
  // ==========================================================================

  function _renderAuthUI() {
    const user = Storage.getCurrentUser();
    if (user) {
      const initial = (user.displayName || user.email || "U").trim().charAt(0).toUpperCase();
      userAvatar.textContent = initial;
      userDisplayName.textContent = user.displayName || user.email;
      userSubtext.textContent = `${user.email} • Đã lưu`;
      authActionBtn.textContent = "⎋";
      authActionBtn.title = "Đăng xuất";
      topAuthPill.textContent = `👤 ${user.displayName || user.email} • Đăng xuất`;

      saveStatusBadge.textContent = "Đã lưu";
      saveStatusBadge.classList.add("saved");
      guestSidebarNotice.classList.add("hidden");
      searchChatsInput.disabled = false;
      searchChatsInput.placeholder = "Tìm kiếm trò chuyện...";
      heroGreeting.textContent = `Chào ${user.displayName || user.email}! 👋`;
    } else {
      userAvatar.textContent = "K";
      userDisplayName.textContent = "Khách";
      userSubtext.textContent = "Không lưu trò chuyện";
      authActionBtn.textContent = "↪";
      authActionBtn.title = "Đăng nhập";
      topAuthPill.textContent = "👤 Đăng nhập";

      saveStatusBadge.textContent = "Khách";
      saveStatusBadge.classList.remove("saved");
      guestSidebarNotice.classList.remove("hidden");
      searchChatsInput.value = "";
      searchQuery = "";
      searchChatsInput.disabled = true;
      searchChatsInput.placeholder = "Đăng nhập để tìm chat...";
      heroGreeting.textContent = "Chào em! 👋";
    }
  }

  function _renderHistorySidebar() {
    historyList.innerHTML = "";
    if (!Storage.isLoggedIn()) {
      return;
    }

    let list = Storage.listConversations();
    if (searchQuery) {
      const q = searchQuery.toLowerCase();
      list = list.filter((c) => (c.title || "").toLowerCase().includes(q));
    }

    if (list.length === 0) {
      const empty = document.createElement("div");
      empty.className = "history-empty";
      empty.textContent = searchQuery
        ? "Không tìm thấy cuộc trò chuyện phù hợp."
        : "Chưa có cuộc trò chuyện nào được lưu.";
      historyList.appendChild(empty);
      return;
    }

    for (const conv of list) {
      const item = document.createElement("div");
      item.className = "history-item" + (activeConv && conv.id === activeConv.id ? " active" : "");

      const icon = document.createElement("span");
      icon.className = "history-item-icon";
      icon.textContent = "💬";

      const mainBtn = document.createElement("button");
      mainBtn.type = "button";
      mainBtn.className = "history-item-main";
      mainBtn.innerHTML = '<div class="history-item-title"></div>';
      mainBtn.querySelector(".history-item-title").textContent = conv.title;
      mainBtn.addEventListener("click", () => {
        if (isSending) return;
        activeConv = Storage.getConversation(conv.id);
        Storage.setActiveId(conv.id);
        _renderMessages();
        _renderHistorySidebar();
        if (_isMobileViewport()) _closeSidebar();
      });

      const actions = document.createElement("div");
      actions.className = "history-item-actions";

      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "history-action-btn";
      renameBtn.title = "Đổi tên";
      renameBtn.textContent = "✏️";
      renameBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const nextTitle = global.prompt("Nhập tên mới cho cuộc trò chuyện:", conv.title);
        if (nextTitle && nextTitle.trim()) {
          Storage.renameConversation(conv.id, nextTitle);
          if (activeConv && activeConv.id === conv.id) {
            activeConv.title = nextTitle.trim().slice(0, 60);
          }
          _renderHistorySidebar();
        }
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "history-action-btn";
      delBtn.title = "Xóa";
      delBtn.textContent = "🗑️";
      delBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        const remaining = Storage.deleteConversation(conv.id);
        if (activeConv && activeConv.id === conv.id) {
          activeConv = remaining[0] || null;
        }
        _renderMessages();
        _renderHistorySidebar();
      });

      actions.appendChild(renameBtn);
      actions.appendChild(delBtn);
      item.appendChild(icon);
      item.appendChild(mainBtn);
      item.appendChild(actions);
      historyList.appendChild(item);
    }
  }

  function _renderMessages() {
    _hideError();
    messagesContainer.innerHTML = "";

    const msgs = activeConv ? activeConv.messages : [];
    const hasMessages = msgs.length > 0;

    mainArea.classList.toggle("has-messages", hasMessages);
    welcomeHero.classList.toggle("hidden", hasMessages);
    heroQuickCards.classList.toggle("hidden", hasMessages);
    messagesContainer.classList.toggle("hidden", !hasMessages);
    compactQuickBar.classList.toggle("hidden", !hasMessages);

    if (!hasMessages) {
      return;
    }

    for (const m of msgs) {
      messagesContainer.appendChild(_createMessageElement(m));
    }
    _scrollToBottom();
  }

  function _showError(msg) {
    errorText.textContent = msg;
    errorBanner.classList.remove("hidden");
    _scrollToBottom();
  }

  function _hideError() {
    errorBanner.classList.add("hidden");
  }

  function _setSending(sending) {
    isSending = sending;
    sendBtn.disabled = sending;
    chatInput.disabled = sending;
  }

  function _startNewConversation() {
    if (isSending) return;
    activeConv = Storage.createConversation("Cuộc trò chuyện mới");
    _renderMessages();
    _renderHistorySidebar();
    if (_isMobileViewport()) _closeSidebar();
    chatInput.focus();
  }

  function _autoResizeInput() {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 140) + "px";
    const len = chatInput.value.length;
    charHint.textContent = len >= 750 ? `${len}/1000` : "";
  }

  async function _sendMessage(text, overrideMode, isRetry) {
    const cleanText = (text || "").trim();
    if (!cleanText || isSending) return;

    _hideError();

    if (!activeConv) {
      activeConv = Storage.createConversation(cleanText.slice(0, 42));
    }

    if (!isRetry) {
      if (activeConv.messages.length === 0 && activeConv.title === "Cuộc trò chuyện mới") {
        activeConv.title = cleanText.slice(0, 42) + (cleanText.length > 42 ? "…" : "");
      }
      activeConv.messages.push({
        role: "user",
        content: cleanText,
        createdAt: Date.now(),
      });
      Storage.saveConversation(activeConv);
      _renderMessages();
      _renderHistorySidebar();
    }

    const modeToUse = overrideMode || modeSelect.value || "auto";
    lastFailedPayload = { text: cleanText, mode: modeToUse };

    const typingRow = _createMessageElement({
      role: "assistant",
      content: "",
      type: modeToUse === "auto" ? "ly_thuyet" : modeToUse,
      isTyping: true,
    });
    messagesContainer.appendChild(typingRow);
    _scrollToBottom();

    const metaEl = typingRow.querySelector(".bubble-meta");
    const bodyEl = typingRow.querySelector(".bubble-body");

    _setSending(true);

    const apiMessages = activeConv.messages.map((m) => ({
      role: m.role,
      content: m.content,
    }));

    let streamCategory = "ly_thuyet";

    await Chat.sendChatStream({
      messages: apiMessages,
      mode: modeToUse,
      onMeta: (ev) => {
        streamCategory = ev.category || streamCategory;
        metaEl.textContent = CATEGORY_LABELS[streamCategory] || "🌸 Thầy/Cô AI KHTN 8";
      },
      onChunk: (accumulatedText) => {
        if (streamCategory === "mindmap") {
          bodyEl.innerHTML =
            '<div class="typing-dots"><span class="typing-label">Đang vẽ sơ đồ tư duy</span><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>';
        } else {
          bodyEl.innerHTML =
            Chat.formatChemAndMarkdown(accumulatedText) +
            '<span class="streaming-cursor" aria-hidden="true"></span>';
        }
        _scrollToBottom();
      },
      onDone: ({ reply, category }) => {
        const finalType = category || streamCategory;
        metaEl.textContent = CATEGORY_LABELS[finalType] || "🌸 Thầy/Cô AI KHTN 8";
        bodyEl.innerHTML = "";

        if (_looksLikeMindmap(finalType, reply)) {
          _attachMindmapCard(bodyEl, reply);
        } else {
          bodyEl.innerHTML = Chat.formatChemAndMarkdown(reply);
        }

        activeConv.messages.push({
          role: "assistant",
          content: reply,
          type: finalType,
          createdAt: Date.now(),
        });
        Storage.saveConversation(activeConv);
        _renderHistorySidebar();
        lastFailedPayload = null;
        _setSending(false);
        _scrollToBottom();
      },
      onError: (errMsg) => {
        typingRow.remove();
        _showError(errMsg);
        _setSending(false);
      },
    });
  }

  // ==========================================================================
  // MODAL ĐĂNG NHẬP / ĐĂNG KÝ
  // ==========================================================================

  function _setAuthTab(mode) {
    authMode = mode;
    const isRegister = mode === "register";
    tabLogin.classList.toggle("active", !isRegister);
    tabRegister.classList.toggle("active", isRegister);
    tabLogin.setAttribute("aria-selected", String(!isRegister));
    tabRegister.setAttribute("aria-selected", String(isRegister));
    authDisplayNameField.classList.toggle("hidden", !isRegister);
    authSubmitBtn.textContent = isRegister ? "Đăng ký & Lưu chat" : "Đăng nhập";
    authPassword.setAttribute("autocomplete", isRegister ? "new-password" : "current-password");
    authError.classList.add("hidden");
  }

  function _openAuthModal() {
    _setAuthTab("login");
    authForm.reset();
    const fbReady = Storage.isFirebaseConfigured();
    if (googleAuthWrap) googleAuthWrap.classList.toggle("hidden", !fbReady);
    if (authProviderNote) {
      authProviderNote.textContent = fbReady
        ? "🔥 Đang kết nối Firebase Auth & Cloud Firestore."
        : "💾 Chưa điền cấu hình Firebase (public/js/firebase-config.js) — đang lưu cục bộ trên trình duyệt.";
    }
    authModal.classList.remove("hidden");
    authEmail.focus();
  }

  function _closeAuthModal() {
    authModal.classList.add("hidden");
  }

  async function _handleAuthTrigger() {
    if (isSending) return;
    if (Storage.isLoggedIn()) {
      await Storage.logout();
      activeConv = null;
      _renderAuthUI();
      _renderMessages();
      _renderHistorySidebar();
    } else {
      _openAuthModal();
    }
  }

  // ==========================================================================
  // MODAL PHÓNG TO MIND MAP & HƯỚNG DẪN
  // ==========================================================================

  function _applyModalZoom() {
    const svg = modalStage.querySelector("svg");
    if (!svg) return;
    svg.style.transform = `scale(${modalZoom})`;
    zoomResetBtn.textContent = `${Math.round(modalZoom * 100)}%`;
  }

  function _openMindmapModal(mdText) {
    currentModalMarkdown = mdText;
    modalZoom = 1;
    modalStage.innerHTML = "";
    modal.classList.remove("hidden");
    _ensureMindmapLoaded().then((mm) => {
      const svg = mm.renderMindmapSVG(mdText);
      modalStage.innerHTML = "";
      modalStage.appendChild(svg);
      _applyModalZoom();
    });
  }

  function _closeMindmapModal() {
    modal.classList.add("hidden");
  }

  // ==========================================================================
  // GẮN SỰ KIỆN
  // ==========================================================================

  openSidebarBtn.addEventListener("click", _openSidebar);
  toggleSidebarBtn.addEventListener("click", _toggleSidebar);
  sidebarBackdrop.addEventListener("click", _closeSidebar);

  newChatBtn.addEventListener("click", _startNewConversation);
  topNewChatBtn.addEventListener("click", _startNewConversation);
  composerNewBtn.addEventListener("click", _startNewConversation);

  searchChatsInput.addEventListener("input", (e) => {
    searchQuery = e.target.value.trim();
    _renderHistorySidebar();
  });

  sidebarLoginCta.addEventListener("click", _openAuthModal);
  authActionBtn.addEventListener("click", _handleAuthTrigger);
  topAuthPill.addEventListener("click", _handleAuthTrigger);

  tabLogin.addEventListener("click", () => _setAuthTab("login"));
  tabRegister.addEventListener("click", () => _setAuthTab("register"));
  authCloseBtn.addEventListener("click", _closeAuthModal);
  authModalBackdrop.addEventListener("click", _closeAuthModal);

  function _applyLoggedInSession() {
    _closeAuthModal();
    const savedId = Storage.getActiveId();
    activeConv = Storage.getConversation(savedId) || Storage.listConversations()[0] || null;
    if (activeConv) Storage.setActiveId(activeConv.id);
    _renderAuthUI();
    _renderMessages();
    _renderHistorySidebar();
  }

  authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    authError.classList.add("hidden");
    const email = authEmail.value;
    const p = authPassword.value;
    const d = authDisplayName.value;

    authSubmitBtn.disabled = true;
    const res =
      authMode === "register"
        ? await Storage.register(email, d, p)
        : await Storage.login(email, p);
    authSubmitBtn.disabled = false;

    if (!res.ok) {
      authError.textContent = res.error;
      authError.classList.remove("hidden");
      return;
    }

    _applyLoggedInSession();
  });

  if (googleLoginBtn) {
    googleLoginBtn.addEventListener("click", async () => {
      authError.classList.add("hidden");
      googleLoginBtn.disabled = true;
      const res = await Storage.loginWithGoogle();
      googleLoginBtn.disabled = false;
      if (!res.ok) {
        authError.textContent = res.error;
        authError.classList.remove("hidden");
        return;
      }
      _applyLoggedInSession();
    });
  }

  chatInput.addEventListener("input", _autoResizeInput);
  chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      chatForm.requestSubmit();
    }
  });

  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = chatInput.value;
    if (!val.trim() || isSending) return;
    chatInput.value = "";
    _autoResizeInput();
    _sendMessage(val);
  });

  function _handleQuickClick(e) {
    const btn = e.target.closest("[data-prompt]");
    if (!btn || isSending) return;
    const promptText = btn.getAttribute("data-prompt");
    const chipMode = btn.getAttribute("data-mode") || "auto";
    modeSelect.value = chipMode;
    _sendMessage(promptText, chipMode);
  }

  heroQuickCards.addEventListener("click", _handleQuickClick);
  compactQuickBar.addEventListener("click", _handleQuickClick);

  retryBtn.addEventListener("click", () => {
    if (!lastFailedPayload || isSending) return;
    _sendMessage(lastFailedPayload.text, lastFailedPayload.mode, true);
  });

  helpFab.addEventListener("click", () => helpModal.classList.remove("hidden"));
  if (topHelpBtn) {
    topHelpBtn.addEventListener("click", () => helpModal.classList.remove("hidden"));
  }
  helpCloseBtn.addEventListener("click", () => helpModal.classList.add("hidden"));
  helpModalBackdrop.addEventListener("click", () => helpModal.classList.add("hidden"));

  modalCloseBtn.addEventListener("click", _closeMindmapModal);
  modalBackdrop.addEventListener("click", _closeMindmapModal);
  zoomInBtn.addEventListener("click", () => {
    modalZoom = Math.min(2.2, modalZoom + 0.2);
    _applyModalZoom();
  });
  zoomOutBtn.addEventListener("click", () => {
    modalZoom = Math.max(0.6, modalZoom - 0.2);
    _applyModalZoom();
  });
  zoomResetBtn.addEventListener("click", () => {
    modalZoom = 1;
    _applyModalZoom();
  });
  modalDownloadBtn.addEventListener("click", () => {
    _ensureMindmapLoaded().then((mm) => {
      const svg = modalStage.querySelector("svg") || mm.renderMindmapSVG(currentModalMarkdown);
      mm.downloadMindmapPng(svg, "mindmap-khtn8");
    });
  });

  // Khởi tạo giao diện ban đầu qua initAuth (hỗ trợ cả Firebase Auth lẫn cục bộ)
  function init() {
    Storage.initAuth(() => {
      if (Storage.isLoggedIn()) {
        const savedId = Storage.getActiveId();
        activeConv = Storage.getConversation(savedId) || Storage.listConversations()[0] || null;
        if (activeConv) Storage.setActiveId(activeConv.id);
      } else {
        activeConv = null;
      }
      _renderAuthUI();
      _renderMessages();
      _renderHistorySidebar();
    });
  }

  init();
})(window);
