/**
 * Quản lý tài khoản (Firebase Auth hoặc cục bộ dự phòng) và lưu trữ lịch sử trò chuyện.
 * - Khi ĐÃ ĐĂNG NHẬP:
 *   + Nếu đã điền `window.FIREBASE_CONFIG`: lưu lịch sử lên Cloud Firestore (`users/{uid}/conversations`)
 *     kèm bộ nhớ đệm `localStorage` theo `uid`.
 *   + Nếu chưa điền `FIREBASE_CONFIG`: lưu tài khoản & lịch sử cục bộ theo Email trong `localStorage`.
 * - Khi ở chế độ KHÁCH (Guest): chat bình thường trong RAM, KHÔNG lưu vào Firestore hay `localStorage`.
 */
(function (global) {
  const USERS_KEY = "khtn8_users_v2";
  const SESSION_KEY = "khtn8_session_v2";
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  const FIREBASE_SDK_VER = "10.14.1";

  let currentUser = null;
  let memoryConversations = [];
  let firebaseLoadPromise = null;
  let fbApp = null;
  let fbAuth = null;
  let fbDb = null;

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
   * Kiểm tra người dùng đã điền thông số Firebase trong `firebase-config.js` chưa.
   */
  function isFirebaseConfigured() {
    const cfg = global.FIREBASE_CONFIG;
    if (!cfg || typeof cfg !== "object") return false;
    const required = ["apiKey", "authDomain", "projectId", "appId"];
    return required.every((k) => {
      const v = String(cfg[k] || "").trim();
      return v.length > 0 && !v.startsWith("DÁN_") && !v.startsWith("<");
    });
  }

  function _loadScript(url) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = url;
      s.async = true;
      s.onload = resolve;
      s.onerror = () => reject(new Error("Không tải được SDK: " + url));
      document.head.appendChild(s);
    });
  }

  async function _ensureFirebaseReady() {
    if (!isFirebaseConfigured()) return false;
    if (fbAuth) return true;
    if (firebaseLoadPromise) return firebaseLoadPromise;

    firebaseLoadPromise = (async () => {
      if (!global.firebase || !global.firebase.auth) {
        const base = `https://www.gstatic.com/firebasejs/${FIREBASE_SDK_VER}`;
        await _loadScript(`${base}/firebase-app-compat.js`);
        await _loadScript(`${base}/firebase-auth-compat.js`);
        await _loadScript(`${base}/firebase-firestore-compat.js`);
      }

      if (!global.firebase.apps.length) {
        fbApp = global.firebase.initializeApp(global.FIREBASE_CONFIG);
      } else {
        fbApp = global.firebase.app();
      }
      fbAuth = global.firebase.auth();
      if (typeof global.firebase.firestore === "function") {
        fbDb = global.firebase.firestore();
      }
      return true;
    })();

    return firebaseLoadPromise;
  }

  function _mapFirebaseError(err) {
    const code = (err && err.code) || "";
    const map = {
      "auth/email-already-in-use": "Email này đã được đăng ký. Em hãy chuyển sang tab Đăng nhập nhé!",
      "auth/invalid-email": "Email chưa đúng định dạng.",
      "auth/weak-password": "Mật khẩu quá yếu (cần ít nhất 6 ký tự trên Firebase).",
      "auth/user-not-found": "Email chưa được đăng ký. Em hãy chọn Đăng ký mới nhé!",
      "auth/wrong-password": "Mật khẩu chưa đúng. Em kiểm tra lại nhé!",
      "auth/invalid-credential": "Email hoặc mật khẩu chưa đúng.",
      "auth/too-many-requests": "Thử sai quá nhiều lần. Em đợi vài phút rồi thử lại nhé!",
      "auth/popup-closed-by-user": "Em đã đóng cửa sổ đăng nhập Google.",
      "auth/operation-not-allowed": "Chức năng đăng nhập này chưa được bật trong Firebase Console.",
      "auth/unauthorized-domain": "Tên miền hiện tại chưa được thêm vào Authorized domains trong Firebase Auth.",
      "auth/network-request-failed": "Lỗi mạng khi kết nối tới Firebase.",
    };
    return map[code] || (err && err.message) || "Không thể xác thực tài khoản Firebase.";
  }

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
        // Fallback bên dưới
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
  // ĐỒNG BỘ FIRESTORE + LOCALSTORAGE CACHE
  // ==========================================================================

  function _userScope() {
    if (!currentUser) return null;
    return encodeURIComponent(currentUser.uid || currentUser.email);
  }

  function _convKey() {
    const scope = _userScope();
    return scope ? `khtn8_convs_${scope}_v2` : null;
  }

  function _activeKey() {
    const scope = _userScope();
    return scope ? `khtn8_active_${scope}_v2` : null;
  }

  async function _loadUserConversations() {
    if (!currentUser) {
      memoryConversations = [];
      return [];
    }
    const localBackup = _readJson(_convKey(), []);
    const safeLocal = Array.isArray(localBackup) ? localBackup : [];

    if (fbDb && currentUser.uid) {
      try {
        const snap = await fbDb
          .collection("users")
          .doc(currentUser.uid)
          .collection("conversations")
          .orderBy("updatedAt", "desc")
          .limit(50)
          .get();

        const cloudList = [];
        snap.forEach((doc) => {
          const data = doc.data();
          if (data && data.id) cloudList.push(data);
        });
        memoryConversations = cloudList;
        _writeJson(_convKey(), cloudList);
        return cloudList;
      } catch (err) {
        // Nếu Firestore chưa bật hoặc thiếu rule, dùng tạm cache local theo uid để không gián đoạn
        if (global.console && global.console.warn) {
          global.console.warn("Firestore chưa sẵn sàng, dùng bộ nhớ đệm cục bộ:", err.message || err);
        }
      }
    }

    memoryConversations = safeLocal;
    return memoryConversations;
  }

  function _syncConvToCloud(conv) {
    if (!fbDb || !currentUser || !currentUser.uid || !conv) return;
    fbDb
      .collection("users")
      .doc(currentUser.uid)
      .collection("conversations")
      .doc(conv.id)
      .set(conv, { merge: true })
      .catch(() => {});
  }

  function _deleteConvFromCloud(convId) {
    if (!fbDb || !currentUser || !currentUser.uid || !convId) return;
    fbDb
      .collection("users")
      .doc(currentUser.uid)
      .collection("conversations")
      .doc(convId)
      .delete()
      .catch(() => {});
  }

  // ==========================================================================
  // KHỞI TẠO & QUẢN LÝ ĐĂNG NHẬP / ĐĂNG XUẤT
  // ==========================================================================

  async function initAuth(onUserChange) {
    if (isFirebaseConfigured()) {
      try {
        await _ensureFirebaseReady();
        fbAuth.onAuthStateChanged(async (fbUser) => {
          if (fbUser) {
            currentUser = {
              uid: fbUser.uid,
              email: fbUser.email || "",
              displayName: fbUser.displayName || (fbUser.email || "").split("@")[0] || "Học sinh",
              provider: "firebase",
            };
            await _loadUserConversations();
          } else {
            currentUser = null;
            memoryConversations = [];
          }
          if (typeof onUserChange === "function") {
            onUserChange(currentUser);
          }
        });
        return;
      } catch (err) {
        if (global.console && global.console.warn) {
          global.console.warn("Không khởi tạo được Firebase, chuyển sang chế độ cục bộ:", err);
        }
      }
    }

    // Chế độ cục bộ khi chưa cấu hình Firebase
    const session = _readJson(SESSION_KEY, null);
    currentUser = session && session.email ? { ...session, provider: "local" } : null;
    await _loadUserConversations();
    if (typeof onUserChange === "function") {
      onUserChange(currentUser);
    }
  }

  function getCurrentUser() {
    if (currentUser) return currentUser;
    if (!isFirebaseConfigured()) {
      const session = _readJson(SESSION_KEY, null);
      if (session && session.email) {
        currentUser = { ...session, provider: "local" };
        return currentUser;
      }
    }
    return null;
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
      return { ok: false, error: "Email chưa đúng định dạng (ví dụ: minhanh@gmail.com)." };
    }

    if (isFirebaseConfigured()) {
      if (cleanPass.length < 6) {
        return { ok: false, error: "Mật khẩu Firebase cần ít nhất 6 ký tự." };
      }
      try {
        await _ensureFirebaseReady();
        const cred = await fbAuth.createUserWithEmailAndPassword(cleanEmail, cleanPass);
        if (cred.user && cleanName) {
          await cred.user.updateProfile({ displayName: cleanName.slice(0, 32) });
        }
        currentUser = {
          uid: cred.user.uid,
          email: cred.user.email || cleanEmail,
          displayName: cleanName.slice(0, 32),
          provider: "firebase",
        };
        await _loadUserConversations();
        return { ok: true, user: currentUser };
      } catch (err) {
        return { ok: false, error: _mapFirebaseError(err) };
      }
    }

    // Chế độ cục bộ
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

    const session = { email: newUser.email, displayName: newUser.displayName, provider: "local" };
    _writeJson(SESSION_KEY, session);
    currentUser = session;
    await _loadUserConversations();
    return { ok: true, user: session };
  }

  async function login(email, password) {
    const cleanEmail = (email || "").trim().toLowerCase();
    const cleanPass = String(password || "");
    if (!EMAIL_RE.test(cleanEmail) || !cleanPass) {
      return { ok: false, error: "Vui lòng nhập email hợp lệ và mật khẩu." };
    }

    if (isFirebaseConfigured()) {
      try {
        await _ensureFirebaseReady();
        const cred = await fbAuth.signInWithEmailAndPassword(cleanEmail, cleanPass);
        currentUser = {
          uid: cred.user.uid,
          email: cred.user.email || cleanEmail,
          displayName: cred.user.displayName || cleanEmail.split("@")[0],
          provider: "firebase",
        };
        await _loadUserConversations();
        return { ok: true, user: currentUser };
      } catch (err) {
        return { ok: false, error: _mapFirebaseError(err) };
      }
    }

    // Chế độ cục bộ
    const users = _readJson(USERS_KEY, []);
    const found = users.find((u) => u.email === cleanEmail);
    if (!found) {
      return { ok: false, error: "Email chưa được đăng ký. Em hãy chọn Đăng ký mới nhé!" };
    }
    const passwordHash = await _hashPassword(cleanPass);
    if (found.passwordHash !== passwordHash) {
      return { ok: false, error: "Mật khẩu chưa đúng. Em kiểm tra lại nhé!" };
    }
    const session = { email: found.email, displayName: found.displayName, provider: "local" };
    _writeJson(SESSION_KEY, session);
    currentUser = session;
    await _loadUserConversations();
    return { ok: true, user: session };
  }

  async function loginWithGoogle() {
    if (!isFirebaseConfigured()) {
      return {
        ok: false,
        error: "Cần điền thông số Firebase trong public/js/firebase-config.js để đăng nhập Google.",
      };
    }
    try {
      await _ensureFirebaseReady();
      const provider = new global.firebase.auth.GoogleAuthProvider();
      const cred = await fbAuth.signInWithPopup(provider);
      currentUser = {
        uid: cred.user.uid,
        email: cred.user.email || "",
        displayName: cred.user.displayName || (cred.user.email || "").split("@")[0] || "Học sinh",
        provider: "firebase",
      };
      await _loadUserConversations();
      return { ok: true, user: currentUser };
    } catch (err) {
      return { ok: false, error: _mapFirebaseError(err) };
    }
  }

  async function logout() {
    if (fbAuth && isFirebaseConfigured()) {
      try {
        await fbAuth.signOut();
      } catch {
        // Bỏ qua lỗi mạng khi thoát
      }
    }
    _removeKey(SESSION_KEY);
    currentUser = null;
    memoryConversations = [];
  }

  // ==========================================================================
  // LỊCH SỬ TRÒ CHUYỆN (CHỈ LƯU KHI ĐÃ ĐĂNG NHẬP)
  // ==========================================================================

  function _commitLocalCache() {
    const key = _convKey();
    if (!key) return;
    _writeJson(key, memoryConversations);
  }

  function listConversations() {
    if (!isLoggedIn()) return [];
    if (!isFirebaseConfigured() && memoryConversations.length === 0) {
      const stored = _readJson(_convKey(), []);
      if (Array.isArray(stored)) memoryConversations = stored;
    }
    return [...memoryConversations].sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
  }

  function getConversation(id) {
    if (!id || !isLoggedIn()) return null;
    return listConversations().find((c) => c.id === id) || null;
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
      // Chế độ Khách: chỉ tạo trong RAM, không ghi Firestore hay localStorage
      return conv;
    }
    memoryConversations.unshift(conv);
    _commitLocalCache();
    _syncConvToCloud(conv);
    setActiveId(conv.id);
    return conv;
  }

  function saveConversation(conv) {
    if (!conv || !isLoggedIn()) return conv;
    conv.updatedAt = Date.now();
    const idx = memoryConversations.findIndex((c) => c.id === conv.id);
    if (idx >= 0) {
      memoryConversations[idx] = conv;
    } else {
      memoryConversations.unshift(conv);
    }
    _commitLocalCache();
    _syncConvToCloud(conv);
    return conv;
  }

  function renameConversation(id, newTitle) {
    if (!isLoggedIn()) return null;
    const clean = (newTitle || "").trim();
    if (!clean) return null;
    const conv = memoryConversations.find((c) => c.id === id);
    if (!conv) return null;
    conv.title = clean.slice(0, 60);
    conv.updatedAt = Date.now();
    _commitLocalCache();
    _syncConvToCloud(conv);
    return conv;
  }

  function deleteConversation(id) {
    if (!isLoggedIn()) return [];
    memoryConversations = memoryConversations.filter((c) => c.id !== id);
    _commitLocalCache();
    _deleteConvFromCloud(id);
    if (getActiveId() === id) {
      setActiveId(memoryConversations[0] ? memoryConversations[0].id : null);
    }
    return listConversations();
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
    isFirebaseConfigured,
    initAuth,
    getCurrentUser,
    isLoggedIn,
    register,
    login,
    loginWithGoogle,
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
