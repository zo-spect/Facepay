/* Shared API client, session helpers, and Verhoeff Aadhaar checker for FacePay */

const VERHOEFF_D = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
  [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
  [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
  [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
  [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
  [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
  [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
  [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
  [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
];

const VERHOEFF_P = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
  [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
  [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
  [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
  [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
  [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
  [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
];

const VERHOEFF_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9];

window.FacePay = {
  async api(path, options = {}) {
    const res = await fetch(path, {
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  },

  async requireSession() {
    try {
      return await this.api("/api/me");
    } catch (err) {
      if (err.status === 401) {
        window.location.href = "/activate";
      }
      throw err;
    }
  },

  async logout() {
    await this.api("/api/auth/logout", { method: "POST", body: "{}" }).catch(() => {});
    window.location.href = "/activate";
  },

  bindLogoutButton(id = "logoutBtn") {
    const btn = document.getElementById(id);
    if (btn) {
      btn.addEventListener("click", () => this.logout());
    }
  },

  showAlert(el, msg, kind = "error") {
    if (!el) return;
    el.className = `alert alert-${kind}`;
    el.textContent = msg;
    el.classList.remove("hidden");
  },

  hideAlert(el) {
    if (!el) return;
    el.classList.add("hidden");
  },

  validateAadhaar(raw) {
    const digits = String(raw || "").replace(/\D/g, "");
    if (digits.length !== 12) return { ok: false, reason: "Enter 12 digits." };
    if (digits[0] === "0" || digits[0] === "1") {
      return { ok: false, reason: "Aadhaar cannot start with 0 or 1." };
    }
    let c = 0;
    const rev = digits.split("").reverse();
    for (let i = 0; i < rev.length; i++) {
      c = VERHOEFF_D[c][VERHOEFF_P[i % 8][Number(rev[i])]];
    }
    if (c !== 0) {
      return { ok: false, reason: "Verhoeff checksum mismatch." };
    }
    return { ok: true, digits };
  },

  generateDemoAadhaar() {
    const first = String(Math.floor(2 + Math.random() * 7));
    let prefix = first;
    for (let i = 0; i < 10; i++) {
      prefix += String(Math.floor(Math.random() * 10));
    }
    let c = 0;
    const rev = prefix.split("").reverse();
    for (let i = 0; i < rev.length; i++) {
      c = VERHOEFF_D[c][VERHOEFF_P[(i + 1) % 8][Number(rev[i])]];
    }
    return prefix + String(VERHOEFF_INV[c]);
  },

  formatAadhaarDisplay(digits) {
    const clean = String(digits || "").replace(/\D/g, "").slice(0, 12);
    return clean.replace(/(\d{4})(?=\d)/g, "$1 ");
  },

  buildDemoDescriptor(seedStr) {
    // Deterministic 64-d normalized vector for camera-less demo testing.
    const vec = [];
    let hash = 2166136261;
    for (let i = 0; i < seedStr.length; i++) {
      hash ^= seedStr.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }
    for (let i = 0; i < 64; i++) {
      hash ^= i + 17;
      hash = Math.imul(hash, 16777619);
      vec.push(((hash >>> 0) % 2000) / 1000 - 1.0);
    }
    return vec;
  },

  captureVideoDescriptor(videoEl) {
    if (window.FacePayCamera && window.FacePayCamera.extractFaceDescriptor) {
      return window.FacePayCamera.extractFaceDescriptor(videoEl);
    }
    const canvas = document.createElement("canvas");
    canvas.width = 8;
    canvas.height = 8;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(videoEl, 0, 0, 8, 8);
    const data = ctx.getImageData(0, 0, 8, 8).data;
    const vec = [];
    for (let i = 0; i < data.length; i += 4) {
      const lum = (0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]) / 255;
      vec.push(Number((lum * 2 - 1).toFixed(4)));
    }
    return vec;
  },

  esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.entries(attrs).forEach(([k, v]) => {
        if (v == null || v === false) return;
        if (k === "class") node.className = String(v);
        else if (k === "text") node.textContent = String(v);
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else if (k === "dataset" && typeof v === "object") {
          Object.entries(v).forEach(([dk, dv]) => {
            node.dataset[dk] = String(dv);
          });
        } else node.setAttribute(k, v === true ? "" : String(v));
      });
    }
    children.flat().forEach((ch) => {
      if (ch == null || ch === false) return;
      node.appendChild(typeof ch === "string" ? document.createTextNode(ch) : ch);
    });
    return node;
  },

  makeInitialsAvatar(name, seed = "", size = 48) {
    const initials = String(name || "FP")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((s) => (s[0] || "").toUpperCase())
      .join("") || "FP";
    const s = String(seed || name || "fp");
    let h = 0;
    for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    const bgPalette = ["#17243A", "#223350", "#702D3A", "#2C353D"];
    const bg = bgPalette[h % bgPalette.length];
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 64 64"><rect width="64" height="64" rx="4" fill="${bg}" stroke="#B08D57" stroke-width="2"/><rect x="4" y="4" width="56" height="56" rx="2" fill="none" stroke="#B08D57" stroke-width="0.7" stroke-opacity="0.65"/><text x="32" y="38" text-anchor="middle" font-family="Georgia,Times New Roman,serif" font-size="22" font-weight="600" letter-spacing="1" fill="#F5F0E6">${this.esc(initials)}</text></svg>`;
    return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
  },

  buildDemoFacePhoto(name, userId) {
    return this.makeInitialsAvatar(name, userId, 96);
  },

  buildPalmDescriptor(seedKey) {
    return this.buildDemoDescriptor(`palm-impression:${String(seedKey || "default")}`);
  },

  toast(msg, kind = "info") {
    let host = document.getElementById("fpToastHost");
    if (!host) {
      host = this.el("div", { id: "fpToastHost", class: "toast-host", "aria-live": "polite" });
      document.body.appendChild(host);
    }
    const toast = this.el("div", { class: `toast-pill toast-${kind}`, text: msg });
    host.appendChild(toast);
    setTimeout(() => {
      toast.classList.add("toast-out");
      setTimeout(() => toast.remove(), 260);
    }, 3200);
  },
};

(function initFacePayAppShell() {
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  let deferredPrompt = null;
  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

  function updateInstallButtonState(btn) {
    if (!btn) return;
    if (isStandalone) {
      btn.textContent = "App Mode";
      btn.classList.add("is-standalone");
      btn.title = "Running as installed FacePay App";
      return;
    }
    btn.textContent = deferredPrompt ? "Install App" : "Get App";
    btn.title = deferredPrompt
      ? "Install FacePay to your device home screen / desktop"
      : "How to install FacePay as an app";
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredPrompt = e;
    updateInstallButtonState(document.getElementById("fpInstallAppBtn"));
  });

  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    updateInstallButtonState(document.getElementById("fpInstallAppBtn"));
    FacePay.toast("FacePay installed! Launch it anytime from your Home Screen / Apps.", "success");
  });

  document.addEventListener("DOMContentLoaded", () => {
    // 1. Tactile micro-haptics on app buttons
    document.body.addEventListener(
      "click",
      (ev) => {
        const target = ev.target.closest(".btn, .chip, .mobile-bottom-nav a, .quick-tile");
        if (target && navigator.vibrate) {
          navigator.vibrate(10);
        }
      },
      { passive: true }
    );

    // 2. Mount Install App pill in topbar
    const topInner = document.querySelector(".topbar-inner");
    if (topInner && !document.getElementById("fpInstallAppBtn")) {
      const installBtn = FacePay.el("button", {
        id: "fpInstallAppBtn",
        type: "button",
        class: "app-install-btn",
        text: isStandalone ? "App Mode" : "Get App",
      });
      updateInstallButtonState(installBtn);
      installBtn.addEventListener("click", async () => {
        if (isStandalone) {
          FacePay.toast("FacePay is running as a standalone installed app.", "success");
          return;
        }
        if (deferredPrompt) {
          deferredPrompt.prompt();
          const choice = await deferredPrompt.userChoice.catch(() => ({ outcome: "dismissed" }));
          if (choice.outcome === "accepted") {
            FacePay.toast("Installing FacePay App...", "success");
          }
          deferredPrompt = null;
          updateInstallButtonState(installBtn);
        } else {
          const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
          FacePay.toast(
            isIOS
              ? "In Safari: tap Share \u2192 'Add to Home Screen' to install FacePay App."
              : "In Chrome/Edge: click the Install icon in the address bar (or Menu \u2192 Install FacePay).",
            "info"
          );
        }
      });
      topInner.appendChild(installBtn);
    }

    // 3. Sticky mobile bottom tab bar
    if (!document.querySelector(".mobile-bottom-nav")) {
      const path = window.location.pathname || "/activate";
      const items = [
        { href: "/terminal.html", label: "Pay", icon: "\u25CE" },
        { href: "/qr.html", label: "QR", icon: "\u229E" },
        { href: "/dashboard.html", label: "Wallet", icon: "\u25C8" },
        { href: "/profile.html", label: "Profile", icon: "\u25C9" },
        { href: "/database.html", label: "Admin", icon: "\u2699" },
      ];
      const nav = document.createElement("nav");
      nav.className = "mobile-bottom-nav";
      nav.setAttribute("aria-label", "Mobile Navigation");
      items.forEach((item) => {
        const a = document.createElement("a");
        a.href = item.href;
        a.className = path === item.href ? "active" : "";
        const ic = document.createElement("span");
        ic.className = "mb-icon";
        ic.textContent = item.icon;
        const lb = document.createElement("span");
        lb.textContent = item.label;
        a.append(ic, lb);
        nav.appendChild(a);
      });
      document.body.appendChild(nav);
    }

    // 4. Classic editorial footer (mounted once per page)
    if (!document.querySelector(".classic-footer")) {
      const footer = document.createElement("footer");
      footer.className = "classic-footer";
      footer.innerHTML = `
        <div class="classic-footer-inner">
          <div>
            <h4>FacePay</h4>
            <p>A research prototype demonstrating multimodal biometric authentication—combining facial geometry, palm verification, and intentional gesture confirmation with an internal NR token ledger.</p>
          </div>
          <div>
            <h4>Navigation</h4>
            <ul>
              <li><a href="/activate">Activation Gateway</a></li>
              <li><a href="/terminal.html">Payment Terminal</a></li>
              <li><a href="/qr.html">Signed QR Ledger</a></li>
              <li><a href="/dashboard.html">Client Ledger</a></li>
            </ul>
          </div>
          <div>
            <h4>Governance</h4>
            <ul>
              <li><a href="/profile.html">Biometric Controls</a></li>
              <li><a href="/merchant.html">Merchant House</a></li>
              <li><a href="/database.html">Host Administration</a></li>
              <li><a href="/enroll.html">Identity Enrollment</a></li>
            </ul>
          </div>
        </div>
        <div class="classic-footer-bottom">
          <span>FACEPAY &mdash; BIOMETRIC AUTHENTICATION PROTOTYPE</span>
          <span>NR denotes an internal demonstration token, not sovereign currency.</span>
        </div>
      `;
      document.body.appendChild(footer);
    }
  });
})();
