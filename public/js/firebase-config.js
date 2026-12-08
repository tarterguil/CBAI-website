/**
 * ============================================================================
 * CẤU HÌNH FIREBASE CHO KHTN8 AI TUTOR
 * ============================================================================
 * Hướng dẫn lấy thông số:
 * 1. Vào Firebase Console (https://console.firebase.google.com) -> chọn Project.
 * 2. Vào Project Settings (⚙️) -> mục "Your apps" -> chọn Web App (</>).
 * 3. Copy các giá trị trong firebaseConfig dán vào bên dưới.
 * 4. Trong Firebase Console -> Authentication -> Sign-in method:
 *    - Bật "Email/Password" (bắt buộc để đăng nhập/đăng ký bằng email).
 *    - (Tuỳ chọn) Bật "Google" để học sinh bấm đăng nhập nhanh bằng Google.
 * 5. Trong Firebase Console -> Firestore Database -> Rules, dán luật sau để mỗi
 *    người dùng chỉ đọc/ghi được lịch sử trò chuyện của chính mình:
 *
 *    rules_version = '2';
 *    service cloud.firestore {
 *      match /databases/{database}/documents {
 *        match /users/{userId}/conversations/{convId} {
 *          allow read, write: if request.auth != null && request.auth.uid == userId;
 *        }
 *      }
 *    }
 *
 * Lưu ý: Nếu bạn để trống các trường dưới đây, web sẽ tự chạy ở chế độ cục bộ
 * (tài khoản lưu trên trình duyệt hiện tại). Khi điền đủ apiKey, authDomain,
 * projectId và appId, web sẽ tự động kích hoạt Firebase Auth + Firestore.
 */

import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.0/firebase-app.js";
import { getAuth } from "https://www.gstatic.com/firebasejs/10.12.0/firebase-auth.js";
import { getFirestore } from "https://www.gstatic.com/firebasejs/10.12.0/firebase-firestore.js"

window.FIREBASE_CONFIG = {
  apiKey: "AIzaSyClJ6UuF4ZXkssAkYlBrifOZtbYh599nRo",
  authDomain: "triple-tguil.firebaseapp.com",
  projectId: "triple-tguil",
  storageBucket: "triple-tguil.firebasestorage.app",
  messagingSenderId: "556051573264",
  appId: "1:556051573264:web:d7e90f5dd8e62b9840b895",
  measurementId: "G-0WETZKRMWF"
};

const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
export const db = getFirestore(app);