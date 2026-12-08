/* MWN PWA Registration, Install Prompt & Analytics Tracking */
(function () {
  if (window.__mwnPwaLoaded) return;
  window.__mwnPwaLoaded = true;

  let deferredPrompt = null;
  let lastClickMeta = null;
  const INSTALLED_KEY = "mwn_pwa_installed";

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

  function syncInstalledClass() {
    if (isStandalone()) setInstalledFlag(true);
    document.documentElement.classList.toggle(
      "mwn-pwa-installed",
      isStandalone() || hasInstalledFlag()
    );
  }

  syncInstalledClass();

  function trackPwaEvent(eventName, platform, meta) {
    const m = meta || getPageMeta(null);
    const cat = m.category || "Alerts & Tool";
    const slugCat = cat.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "general";
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", eventName, {
          event_category: "pwa",
          event_label: platform,
          page_path: m.page_path,
          article_slug: m.article_slug,
          article_title: m.article_title,
          category: cat
        });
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

    const platform = deferredPrompt ? "android_chrome_prompt" : isIos() ? "ios_safari_guide" : "browser_menu_guide";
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

    if (isIos()) {
      showGuide(
        btn,
        '<strong>iPhone / iPad Safari (2 steps):</strong><br>1. Tap the <strong>Share</strong> button (⎋) at the bottom of Safari.<br>2. Scroll down and tap <strong>"Add to Home Screen"</strong>.'
      );
      return;
    }

    showGuide(
      btn,
      '<strong>Save to Home Screen (2 steps):</strong><br>1. Open your browser menu (<strong>⋮</strong> or <strong>⋯</strong>).<br>2. Tap <strong>"Install App"</strong> or <strong>"Add to Home Screen"</strong>.'
    );
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", updateButtons);
  } else {
    updateButtons();
  }
})();
