/* MWN PWA Registration, Install Prompt & Analytics Tracking */
(function () {
  if (window.__mwnPwaLoaded) return;
  window.__mwnPwaLoaded = true;

  let deferredPrompt = null;
  let lastClickMeta = null;
  const INSTALLED_KEY = "mwn_pwa_installed";
  const SESSION_TRACKED_KEY = "mwn_pwa_session_tracked";

  function getPageMeta(el) {
    const pagePath = window.location.pathname || "/";
    const slugHost = el && el.closest ? el.closest("[data-article-slug]") : null;
    const titleHost = el && el.closest ? el.closest("[data-article-title]") : null;
    const catHost = el && el.closest ? el.closest("[data-pwa-category]") : null;
    const metaSec = document.querySelector('meta[property="article:section"]');
    const h1El = document.querySelector(".article-main h1, h1");

    let articleSlug = (slugHost && slugHost.getAttribute("data-article-slug")) || "";
    if (!articleSlug) {
      const m = pagePath.match(/^\/articles\/([^/]+?)(?:\.html)?$/);
      if (m) articleSlug = m[1];
    }

    const articleTitle = (
      (titleHost && titleHost.getAttribute("data-article-title")) ||
      (h1El && h1El.textContent) ||
      (document.title || "").replace(/\s+[—–-]\s+MWN$/i, "")
    ).trim();

    const category = (
      (el && el.getAttribute && el.getAttribute("data-pwa-category")) ||
      (catHost && catHost.getAttribute("data-pwa-category")) ||
      (metaSec && metaSec.content) ||
      "Alerts & Tool"
    ).trim();

    return {
      page_path: pagePath,
      article_slug: articleSlug,
      article_title: articleTitle,
      category: category
    };
  }

  function isIos() {
    const ua = navigator.userAgent || "";
    const iDevice = /iPad|iPhone|iPod/.test(ua);
    const iPadOs = navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
    return iDevice || iPadOs;
  }

  function detectInAppBrowser() {
    const ua = navigator.userAgent || "";
    const os = isIos() ? "ios" : (/Android/i.test(ua) ? "android" : "other");
    let app = "";

    if (/FBAN|FBAV|FB_IAB|FBIOS/i.test(ua)) app = "facebook";
    else if (/Instagram/i.test(ua)) app = "instagram";
    else if (/Twitter/i.test(ua)) app = "twitter";
    else if (/Bluesky/i.test(ua)) app = "bluesky";
    else if (/Threads/i.test(ua)) app = "threads";
    else if (/TikTok/i.test(ua)) app = "tiktok";
    else if (/Snapchat/i.test(ua)) app = "snapchat";
    else if (/Pinterest/i.test(ua)) app = "pinterest";
    else if (/LinkedInApp/i.test(ua)) app = "linkedin";
    else if (/Line\//i.test(ua)) app = "line";
    else if (/WhatsApp/i.test(ua)) app = "whatsapp";
    else if (/Reddit/i.test(ua)) app = "reddit";
    else if (os === "android" && (/;\s*wv\)/i.test(ua) || /Version\/[\d.]+.*Chrome\/[\d.]+/i.test(ua))) {
      app = "android_webview";
    } else if (os === "ios" && !/Safari/i.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS/i.test(ua)) {
      app = "ios_webview";
    }

    return { isInApp: Boolean(app), app: app, os: os };
  }

  function isIosInAppBrowser() {
    const info = detectInAppBrowser();
    return info.isInApp && info.os === "ios";
  }

  function isAnalyticsSkipped() {
    try {
      return window.localStorage && window.localStorage.getItem("skipgc") === "t";
    } catch (_) {
      return false;
    }
  }

  function isStandalone() {
    return (
      (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) ||
      window.navigator.standalone === true
    );
  }

  function hasInstalledFlag() {
    try {
      return localStorage.getItem(INSTALLED_KEY) === "1";
    } catch (_) {
      return false;
    }
  }

  function setInstalledFlag(val) {
    try {
      if (val) {
        localStorage.setItem(INSTALLED_KEY, "1");
      } else {
        localStorage.removeItem(INSTALLED_KEY);
      }
    } catch (_) {}
  }

  function trackStandaloneLaunch() {
    if (!isStandalone()) return;
    const platform = isIos() ? "ios_standalone" : "android_standalone";
    const meta = getPageMeta(null);

    if (!hasInstalledFlag()) {
      trackPwaEvent("pwa_app_installed", platform, meta);
      setInstalledFlag(true);
      syncInstalledClass();
    }

    let sessionTracked = false;
    try {
      sessionTracked =
        Boolean(window.sessionStorage) &&
        window.sessionStorage.getItem(SESSION_TRACKED_KEY) === "1";
    } catch (_) {}

    if (!sessionTracked) {
      trackPwaEvent("pwa_standalone_open", platform, meta);
      try {
        if (window.sessionStorage) {
          window.sessionStorage.setItem(SESSION_TRACKED_KEY, "1");
        }
      } catch (_) {}
    }
  }

  function syncInstalledClass() {
    document.documentElement.classList.toggle(
      "mwn-pwa-installed",
      isStandalone() || hasInstalledFlag()
    );
  }

  syncInstalledClass();

  function trackPwaEvent(eventName, platform, meta, extraParams) {
    if (isAnalyticsSkipped()) return;
    const m = meta || getPageMeta(null);
    const cat = m.category || "Alerts & Tool";
    const slugCat = cat.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "general";
    try {
      if (typeof window.gtag === "function") {
        const payload = Object.assign({
          event_category: "pwa",
          event_label: platform,
          platform: platform,
          page_path: m.page_path,
          article_slug: m.article_slug,
          article_title: m.article_title,
          category: cat
        }, extraParams || {});
        window.gtag("event", eventName, payload);
      }
    } catch (_) {}
    try {
      if (window.goatcounter && typeof window.goatcounter.count === "function") {
        window.goatcounter.count({
          path: eventName + "/" + slugCat,
          title: eventName + " (" + cat + (m.article_slug ? " · " + m.article_slug : "") + ")",
          event: true
        });
      }
    } catch (_) {}
  }

  function trackStandaloneLaunch() {
    if (!isStandalone()) return;
    const platform = isIos() ? "ios_standalone" : "android_standalone";
    const meta = getPageMeta(null);

    if (!hasInstalledFlag()) {
      trackPwaEvent("pwa_app_installed", platform, meta);
      setInstalledFlag(true);
      syncInstalledClass();
    }

    let sessionTracked = false;
    try {
      sessionTracked =
        Boolean(window.sessionStorage) &&
        window.sessionStorage.getItem(SESSION_TRACKED_KEY) === "1";
    } catch (_) {}

    if (!sessionTracked) {
      trackPwaEvent("pwa_standalone_open", platform, meta);
      try {
        if (window.sessionStorage) {
          window.sessionStorage.setItem(SESSION_TRACKED_KEY, "1");
        }
      } catch (_) {}
    }
  }

  function updateButtons() {
    const btns = document.querySelectorAll("[data-pwa-install-btn]");
    const standalone = isStandalone();
    if (standalone) {
      const isAlertsPage = window.location.pathname.endsWith("/alerts.html");
      document.querySelectorAll(".mwn-pwa-banner").forEach((banner) => {
        banner.classList.add("is-standalone");
        banner.innerHTML = isAlertsPage
          ? '<span class="mwn-pwa-standalone-text">✓ Offline Storm &amp; Blackout Tool Ready</span>'
          : '<span class="mwn-pwa-standalone-text">✓ Offline Storm &amp; Blackout Tool Ready</span><a class="mwn-pwa-link" href="/alerts.html">Open Tool →</a>';
      });
      return;
    }
    btns.forEach((btn) => {
      btn.hidden = false;
      const banner = btn.closest(".mwn-pwa-banner");
      if (banner) banner.hidden = false;
      if (!btn.dataset.defaultLabel) {
        btn.dataset.defaultLabel = (btn.textContent || "").trim() || "Save Tool to Phone";
      }
      if (deferredPrompt) {
        btn.textContent = "Install Free App";
      } else if (isIos()) {
        btn.textContent = "Save to iPhone Home Screen";
      } else {
        btn.textContent = btn.dataset.defaultLabel;
      }
    });
  }

  function ensureIosModalStyles() {
    if (document.getElementById("mwn-ios-pwa-modal-styles")) return;
    const style = document.createElement("style");
    style.id = "mwn-ios-pwa-modal-styles";
    style.textContent = [
      ".mwn-ios-modal-backdrop{position:fixed;inset:0;z-index:99999;background:rgba(15,23,42,.62);backdrop-filter:blur(2px);-webkit-backdrop-filter:blur(2px);display:flex;align-items:flex-end;justify-content:center;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Inter,sans-serif}",
      "@media(min-width:520px){.mwn-ios-modal-backdrop{align-items:center;padding:16px}}",
      ".mwn-ios-modal-card{width:100%;max-width:420px;background:#fff;color:#0f172a;border-radius:16px 16px 0 0;padding:18px 18px calc(18px + env(safe-area-inset-bottom,0px));box-shadow:0 20px 44px rgba(15,23,42,.28);box-sizing:border-box}",
      "@media(min-width:520px){.mwn-ios-modal-card{border-radius:14px;padding:20px}}",
      ".mwn-ios-modal-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px}",
      ".mwn-ios-modal-brand{display:flex;align-items:center;gap:10px;min-width:0}",
      ".mwn-ios-modal-brand img{width:36px;height:36px;border-radius:8px;flex-shrink:0;border:1px solid #e2e8f0}",
      ".mwn-ios-modal-title{margin:0;font-size:16px;font-weight:700;line-height:1.25;color:#0f172a}",
      ".mwn-ios-modal-sub{margin:2px 0 0;font-size:12.5px;color:#475569;line-height:1.3}",
      ".mwn-ios-modal-x{width:32px;height:32px;border-radius:999px;border:none;background:#f1f5f9;color:#334155;font-size:20px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex-shrink:0}",
      ".mwn-ios-modal-x:hover{background:#e2e8f0}",
      ".mwn-ios-steps{display:flex;flex-direction:column;gap:10px;margin:0 0 16px;padding:0;list-style:none}",
      ".mwn-ios-step{display:flex;align-items:flex-start;gap:11px;padding:10px 12px;border-radius:10px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13.5px;line-height:1.45;color:#1e293b}",
      ".mwn-ios-step-warn{background:#fffbeb;border-color:#fde68a;color:#78350f}",
      ".mwn-ios-step-icon{width:24px;height:24px;flex-shrink:0;margin-top:1px;display:inline-flex;align-items:center;justify-content:center}",
      ".mwn-ios-modal-close{width:100%;padding:11px 14px;border-radius:10px;border:1px solid #cbd5e1;background:#f8fafc;color:#0f172a;font-size:14px;font-weight:600;cursor:pointer}",
      ".mwn-ios-modal-close:hover{background:#f1f5f9}"
    ].join("");
    document.head.appendChild(style);
  }

  function openIosInstallModal(triggerBtn) {
    ensureIosModalStyles();
    const existing = document.getElementById("mwn-ios-pwa-modal");
    if (existing) existing.remove();

    const inApp = isIosInAppBrowser();
    const compassSvg =
      '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#b45309" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/>' +
      "</svg>";
    const shareSvg =
      '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#007aff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M12 3v12"/><path d="M8 7l4-4 4 4"/><path d="M4 13v6a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6"/>' +
      "</svg>";
    const addSvg =
      '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#0f172a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M12 8v8"/><path d="M8 12h8"/>' +
      "</svg>";

    const step0Html = inApp
      ? '<li class="mwn-ios-step mwn-ios-step-warn">' +
        '<span class="mwn-ios-step-icon">' + compassSvg + "</span>" +
        '<span><strong>Step 0:</strong> You\'re in an in-app browser. Tap the menu (<strong>⋯</strong>) or compass icon and choose <strong>"Open in Safari"</strong> first.</span>' +
        "</li>"
      : "";

    const backdrop = document.createElement("div");
    backdrop.id = "mwn-ios-pwa-modal";
    backdrop.className = "mwn-ios-modal-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-labelledby", "mwn-ios-modal-title");

    backdrop.innerHTML =
      '<div class="mwn-ios-modal-card">' +
      '<div class="mwn-ios-modal-head">' +
      '<div class="mwn-ios-modal-brand">' +
      '<img src="/brand/apple-touch-icon.png?v=2" alt="MWN Alerts icon" width="36" height="36" />' +
      "<div>" +
      '<h2 id="mwn-ios-modal-title" class="mwn-ios-modal-title">Add MWN Alerts to Home Screen</h2>' +
      '<p class="mwn-ios-modal-sub">Quick offline access from your iPhone</p>' +
      "</div>" +
      "</div>" +
      '<button type="button" class="mwn-ios-modal-x" data-mwn-ios-close aria-label="Close">&times;</button>' +
      "</div>" +
      '<ul class="mwn-ios-steps">' +
      step0Html +
      '<li class="mwn-ios-step">' +
      '<span class="mwn-ios-step-icon">' + shareSvg + "</span>" +
      "<span><strong>Step 1:</strong> Tap the <strong>Share</strong> icon (square with up arrow) at the bottom of Safari.</span>" +
      "</li>" +
      '<li class="mwn-ios-step">' +
      '<span class="mwn-ios-step-icon">' + addSvg + "</span>" +
      "<span><strong>Step 2:</strong> Scroll down and tap <strong>Add to Home Screen</strong>, then tap <strong>Add</strong>.</span>" +
      "</li>" +
      "</ul>" +
      '<button type="button" class="mwn-ios-modal-close" data-mwn-ios-close>Close</button>' +
      "</div>";

    function closeModal() {
      document.removeEventListener("keydown", onKeyDown);
      if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
      if (triggerBtn && typeof triggerBtn.focus === "function") {
        triggerBtn.focus();
      }
    }

    function onKeyDown(ev) {
      if (ev.key === "Escape") closeModal();
    }

    backdrop.addEventListener("click", function (ev) {
      if (ev.target === backdrop || (ev.target && ev.target.closest("[data-mwn-ios-close]"))) {
        closeModal();
      }
    });
    document.addEventListener("keydown", onKeyDown);
    document.body.appendChild(backdrop);

    const closeBtn = backdrop.querySelector(".mwn-ios-modal-x");
    if (closeBtn && typeof closeBtn.focus === "function") {
      closeBtn.focus();
    }
  }

  function openInAppInstallModal(triggerBtn, inApp) {
    ensureIosModalStyles();
    const existing = document.getElementById("mwn-inapp-pwa-modal");
    if (existing) existing.remove();

    const isIosDevice = inApp && inApp.os === "ios";
    const line1 = "In-app browsers block direct app installs.";
    const line2 = isIosDevice
      ? "Tap <strong>⋯</strong> or <strong>Share</strong> → <strong>Open in Safari</strong>, then tap <strong>Share</strong> → <strong>Add to Home Screen</strong>."
      : "Tap <strong>⋯</strong> (top right) → <strong>Open in Chrome / Browser</strong> to install the offline alert app.";

    const backdrop = document.createElement("div");
    backdrop.id = "mwn-inapp-pwa-modal";
    backdrop.className = "mwn-ios-modal-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-labelledby", "mwn-inapp-modal-title");

    backdrop.innerHTML =
      '<div class="mwn-ios-modal-card">' +
      '<div class="mwn-ios-modal-head">' +
      '<div class="mwn-ios-modal-brand">' +
      '<img src="/brand/apple-touch-icon.png?v=2" alt="MWN Alerts icon" width="36" height="36" />' +
      "<div>" +
      '<h2 id="mwn-inapp-modal-title" class="mwn-ios-modal-title">Open in System Browser to Install</h2>' +
      '<p class="mwn-ios-modal-sub">' + line1 + "</p>" +
      "</div>" +
      "</div>" +
      '<button type="button" class="mwn-ios-modal-x" data-mwn-inapp-close aria-label="Close">&times;</button>' +
      "</div>" +
      '<div class="mwn-ios-step mwn-ios-step-warn" style="margin-bottom:14px;">' +
      '<span>' + line2 + "</span>" +
      "</div>" +
      '<button type="button" class="mwn-ios-modal-close" data-mwn-inapp-close>Got it</button>' +
      "</div>";

    function closeModal() {
      document.removeEventListener("keydown", onKeyDown);
      if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
      if (triggerBtn && typeof triggerBtn.focus === "function") {
        triggerBtn.focus();
      }
    }

    function onKeyDown(ev) {
      if (ev.key === "Escape") closeModal();
    }

    backdrop.addEventListener("click", function (ev) {
      if (ev.target === backdrop || (ev.target && ev.target.closest("[data-mwn-inapp-close]"))) {
        closeModal();
      }
    });
    document.addEventListener("keydown", onKeyDown);
    document.body.appendChild(backdrop);

    const closeBtn = backdrop.querySelector(".mwn-ios-modal-x");
    if (closeBtn && typeof closeBtn.focus === "function") {
      closeBtn.focus();
    }
  }

  function showGuide(btn, html) {
    const banner = btn.closest(".mwn-pwa-banner") || document;
    const guide = banner.querySelector("[data-pwa-ios-guide]");
    if (!guide) return;
    guide.innerHTML = html;
    guide.hidden = false;
  }

  if ("serviceWorker" in navigator) {
    const hadController = !!navigator.serviceWorker.controller;
    let refreshing = false;

    navigator.serviceWorker.addEventListener("controllerchange", function () {
      if (!hadController || refreshing) return;
      refreshing = true;
      window.location.reload();
    });

    window.addEventListener("load", function () {
      navigator.serviceWorker
        .register("/sw.js", { scope: "/", updateViaCache: "none" })
        .then(function (reg) {
          let lastCheck = Date.now();
          const CHECK_INTERVAL_MS = 30 * 60 * 1000;
          document.addEventListener("visibilitychange", function () {
            if (document.visibilityState !== "visible") return;
            const now = Date.now();
            if (now - lastCheck < CHECK_INTERVAL_MS) return;
            lastCheck = now;
            reg.update().catch(function () {});
          });
        })
        .catch(function () {});
    });
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredPrompt = e;
    setInstalledFlag(false);
    syncInstalledClass();
    updateButtons();
  });

  window.addEventListener("appinstalled", function () {
    deferredPrompt = null;
    setInstalledFlag(true);
    syncInstalledClass();
    const meta = lastClickMeta || getPageMeta(document.querySelector(".mwn-pwa-banner"));
    trackPwaEvent("pwa_app_installed", "browser_appinstalled", meta);
    updateButtons();
  });

  document.addEventListener("click", async function (e) {
    const btn = e.target.closest("[data-pwa-install-btn]");
    if (!btn) return;

    const inApp = detectInAppBrowser();
    const platform = deferredPrompt
      ? "android_chrome_prompt"
      : inApp.isInApp
        ? "inapp_" + inApp.os + "_" + inApp.app
        : isIos()
          ? "ios_safari"
          : "browser_menu_guide";
    const meta = getPageMeta(btn);
    lastClickMeta = meta;
    trackPwaEvent("pwa_install_click", platform, meta);

    if (isStandalone()) {
      updateButtons();
      return;
    }

    if (deferredPrompt) {
      try {
        deferredPrompt.prompt();
        await deferredPrompt.userChoice;
      } catch (_) {}
      deferredPrompt = null;
      updateButtons();
      return;
    }

    if (inApp.isInApp) {
      openInAppInstallModal(btn, inApp);
      trackPwaEvent("pwa_inapp_prompt_shown", inApp.os + "_" + inApp.app, meta, {
        inapp_browser: inApp.app,
        os: inApp.os
      });
      return;
    }

    if (isIos()) {
      openIosInstallModal(btn);
      return;
    }

    showGuide(
      btn,
      '<strong>Save to Home Screen (2 steps):</strong><br>1. Open your browser menu (<strong>⋮</strong> or <strong>⋯</strong>).<br>2. Tap <strong>"Install App"</strong> or <strong>"Add to Home Screen"</strong>.'
    );
  });

  function initPwaUi() {
    trackStandaloneLaunch();
    updateButtons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPwaUi);
  } else {
    initPwaUi();
  }
})();
