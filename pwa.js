/* MWN PWA Registration, Install Prompt & Analytics Tracking */
(function () {
  if (window.__mwnPwaLoaded) return;
  window.__mwnPwaLoaded = true;

  let deferredPrompt = null;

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

  function trackInstallClick(platform, category) {
    const cat = category || "Alerts & Tool";
    const slugCat = cat.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "general";
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", "pwa_install_click", {
          event_category: "pwa",
          event_label: platform,
          category: cat,
          page_path: window.location.pathname
        });
      }
    } catch (_) {}
    try {
      if (window.goatcounter && typeof window.goatcounter.count === "function") {
        window.goatcounter.count({
          path: "pwa_install_click/" + slugCat,
          title: "PWA Install Click (" + cat + ")",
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
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {});
    });
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredPrompt = e;
    updateButtons();
  });

  window.addEventListener("appinstalled", function () {
    deferredPrompt = null;
    updateButtons();
  });

  document.addEventListener("click", async function (e) {
    const btn = e.target.closest("[data-pwa-install-btn]");
    if (!btn) return;

    const platform = deferredPrompt ? "android_chrome_prompt" : isIos() ? "ios_safari_guide" : "browser_menu_guide";
    const metaSec = document.querySelector('meta[property="article:section"]');
    const parentCat = btn.closest("[data-pwa-category]");
    const category = btn.getAttribute("data-pwa-category") ||
      (parentCat && parentCat.getAttribute("data-pwa-category")) ||
      (metaSec && metaSec.content) ||
      "Alerts & Tool";
    trackInstallClick(platform, category);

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
