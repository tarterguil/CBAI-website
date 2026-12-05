/**
 * Quản lý tài khoản đăng nhập bằng Email (lưu cục bộ) và lưu trữ lịch sử trò chuyện.
 * - Khi ĐÃ ĐĂNG NHẬP: lịch sử chat được lưu riêng theo Email trong localStorage.
 * - Khi ở chế độ KHÁCH (Guest): trò chuyện bình thường nhưng KHÔNG lưu vào localStorage.
 */
(function (global) {
  const USERS_KEY = "khtn8_users_v2";
  const SESSION_KEY = "khtn8_session_v2";
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

  function _readJson(key, fallback) {
    try {
      const raw = global.localStorage.getItem(key);
      if (!raw) return fallback;
      return JSON.parse(raw);
    } catch {
      return fallback;
    }
  }

  function _writeJson(key, value) {
    try {
      global.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // Bỏ qua nếu localStorage đầy hoặc bị chặn
    }
  }

  function _removeKey(key) {
    try {
      global.localStorage.removeItem(key);
    } catch {
      // Bỏ qua
    }
  }

  /**
   * Băm mật khẩu (dùng Web Crypto SHA-256 khi có HTTPS/localhost, fallback JS thuần cho HTTP LAN).
   */
  async function _hashPassword(password) {
    const raw = "khtn8_salt_" + String(password || "");
    if (global.crypto && global.crypto.subtle && global.TextEncoder) {
      try {
        const bytes = new TextEncoder().encode(raw);
        const buf = await global.crypto.subtle.digest("SHA-256", bytes);
        return Array.from(new Uint8Array(buf))
          .map((b) => b.toString(16).padStart(2, "0"))
          .join("");
      } catch {
        // Fallback bên dưới nếu môi trường không cho phép subtle
      }
    }
    let h1 = 0x811c9dc5;
    for (let i = 0; i < raw.length; i++) {
      h1 ^= raw.charCodeAt(i);
      h1 = Math.imul(h1, 0x01000193);
    }
    return "fb_" + (h1 >>> 0).toString(16);
  }

  // ==========================================================================
  // QUẢN LÝ TÀI KHOẢN EMAIL (ĐĂNG KÝ / ĐĂNG NHẬP / ĐĂNG XUẤT / KHÁCH)
  // ==========================================================================

  function getCurrentUser() {
    const session = _readJson(SESSION_KEY, null);
    if (!session || !session.email) return null;
    return session;
  }

  function isLoggedIn() {
    return getCurrentUser() !== null;
  }

  async function register(email, displayName, password) {
    const cleanEmail = (email || "").trim().toLowerCase();
    const fallbackName = cleanEmail.split("@")[0] || "Học sinh";
    const cleanName = (displayName || "").trim() || fallbackName;
    const cleanPass = String(password || "");

    if (!EMAIL_RE.test(cleanEmail)) {
      return {
        ok: false,
        error: "Email chưa đúng định dạng (ví dụ: minhanh@gmail.com).",
      };
    }
    if (cleanPass.length < 4) {
      return { ok: false, error: "Mật khẩu cần ít nhất 4 ký tự." };
    }

    const users = _readJson(USERS_KEY, []);
    if (users.some((u) => u.email === cleanEmail)) {
      return { ok: false, error: "Email này đã được đăng ký. Em hãy chuyển sang tab Đăng nhập nhé!" };
    }

    const passwordHash = await _hashPassword(cleanPass);
    const newUser = {
      email: cleanEmail,
      displayName: cleanName.slice(0, 32),
      passwordHash,
      createdAt: Date.now(),
    };
    users.push(newUser);
    _writeJson(USERS_KEY, users);

    const session = { email: newUser.email, displayName: newUser.displayName };
    _writeJson(SESSION_KEY, session);
    return { ok: true, user: session };
  }

  async function login(email, password) {
    const cleanEmail = (email || "").trim().toLowerCase();
    const cleanPass = String(password || "");
    if (!EMAIL_RE.test(cleanEmail) || !cleanPass) {
      return { ok: false, error: "Vui lòng nhập email hợp lệ và mật khẩu." };
    }

    const users = _readJson(USERS_KEY, []);
    const found = users.find((u) => u.email === cleanEmail);
    if (!found) {
      return { ok: false, error: "Email chưa được đăng ký. Em hãy chọn Đăng ký mới nhé!" };
    }

    const passwordHash = await _hashPassword(cleanPass);
    if (found.passwordHash !== passwordHash) {
      return { ok: false, error: "Mật khẩu chưa đúng. Em kiểm tra lại nhé!" };
    }

    const session = { email: found.email, displayName: found.displayName };
    _writeJson(SESSION_KEY, session);
    return { ok: true, user: session };
  }

  function logout() {
    _removeKey(SESSION_KEY);
  }

  // ==========================================================================
  // LỊCH SỬ TRÒ CHUYỆN (CHỈ LƯU KHI ĐÃ ĐĂNG NHẬP)
  // ==========================================================================

  function _userScope() {
    const user = getCurrentUser();
    return user ? encodeURIComponent(user.email) : null;
  }

  function _convKey() {
    const scope = _userScope();
    return scope ? `khtn8_convs_${scope}_v2` : null;
  }

  function _activeKey() {
    const scope = _userScope();
    return scope ? `khtn8_active_${scope}_v2` : null;
  }

  function _readAll() {
    const key = _convKey();
    if (!key) return [];
    const parsed = _readJson(key, []);
    return Array.isArray(parsed) ? parsed : [];
  }

  function _writeAll(list) {
    const key = _convKey();
    if (!key) return; // Khách không lưu vào localStorage
    _writeJson(key, list);
  }

  function listConversations() {
    if (!isLoggedIn()) return [];
    return _readAll().sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
  }

  function getConversation(id) {
    if (!id || !isLoggedIn()) return null;
    return _readAll().find((c) => c.id === id) || null;
  }

  function createConversation(title) {
    const now = Date.now();
    const conv = {
      id: "conv_" + now + "_" + Math.random().toString(36).slice(2, 7),
      title: title || "Cuộc trò chuyện mới",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    if (!isLoggedIn()) {
      // Ở chế độ Khách chỉ tạo đối tượng tạm trong RAM, không ghi localStorage
      return conv;
    }
    const all = _readAll();
    all.unshift(conv);
    _writeAll(all);
    setActiveId(conv.id);
    return conv;
  }

  function saveConversation(conv) {
    if (!conv || !isLoggedIn()) return conv;
    const all = _readAll();
    const idx = all.findIndex((c) => c.id === conv.id);
    conv.updatedAt = Date.now();
    if (idx >= 0) {
      all[idx] = conv;
    } else {
      all.unshift(conv);
    }
    _writeAll(all);
    return conv;
  }

  function renameConversation(id, newTitle) {
    if (!isLoggedIn()) return null;
    const clean = (newTitle || "").trim();
    if (!clean) return null;
    const all = _readAll();
    const conv = all.find((c) => c.id === id);
    if (!conv) return null;
    conv.title = clean.slice(0, 60);
    conv.updatedAt = Date.now();
    _writeAll(all);
    return conv;
  }

  function deleteConversation(id) {
    if (!isLoggedIn()) return [];
    const filtered = _readAll().filter((c) => c.id !== id);
    _writeAll(filtered);
    if (getActiveId() === id) {
      setActiveId(filtered[0] ? filtered[0].id : null);
    }
    return filtered;
  }

  function getActiveId() {
    const key = _activeKey();
    if (!key) return null;
    try {
      return global.localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function setActiveId(id) {
    const key = _activeKey();
    if (!key) return;
    try {
      if (id) {
        global.localStorage.setItem(key, id);
      } else {
        global.localStorage.removeItem(key);
      }
    } catch {
      // Bỏ qua
    }
  }

  global.KHTN8Storage = {
    getCurrentUser,
    isLoggedIn,
    register,
    login,
    logout,
    listConversations,
    getConversation,
    createConversation,
    saveConversation,
    renameConversation,
    deleteConversation,
    getActiveId,
    setActiveId,
  };
})(window);
