/* Plug-and-play lightweight analytics loader (supports GA4 & GoatCounter) */
(function () {
  if (window.__mwnAnalyticsLoaded) return;
  window.__mwnAnalyticsLoaded = true;

  var GA4_MEASUREMENT_ID = "G-F5M4BLSZRD";

  if (window.__MWN_SKIP_ANALYTICS === true) {
    return;
  }

  // Skip local/preview/non-HTTP(S) environments
  try {
    var proto = window.location.protocol || "";
    var host = (window.location.hostname || "").toLowerCase();
    if (
      proto === "file:" ||
      !host ||
      host === "localhost" ||
      host === "127.0.0.1" ||
      host === "0.0.0.0" ||
      host === "::1" ||
      host === "[::1]" ||
      /\.local$/i.test(host) ||
      /^10\./.test(host) ||
      /^192\.168\./.test(host) ||
      /^172\.(1[6-9]|2\d|3[0-1])\./.test(host)
    ) {
      return;
    }
  } catch (e) {}

  var hash = window.location.hash || "";
  var search = window.location.search || "";
  try {
    var params = new URLSearchParams(search);
    if (
      params.get("skip_analytics") === "1" ||
      params.get("skipgc") === "1" ||
      hash === "#skip-analytics"
    ) {
      try {
        if (window.localStorage) window.localStorage.setItem("skipgc", "t");
      } catch (e) {}
      return;
    }
    if (params.get("enable_analytics") === "1" || hash === "#enable-analytics") {
      try {
        if (window.localStorage) window.localStorage.removeItem("skipgc");
      } catch (e) {}
    }
    if (params.get("notrack") === "1" || hash === "#notrack") {
      return;
    }
  } catch (e) {}

  if (hash !== "#toggle-goatcounter") {
    try {
      if (window.localStorage && window.localStorage.getItem("skipgc") === "t") {
        return;
      }
    } catch (e) {}
  }

  // Client-side bot, crawler, and headless browser filter
  try {
    var ua = navigator.userAgent || "";
    var hasAutomationGlobal = Boolean(
      window._phantom ||
      window.callPhantom ||
      window.__nightmare ||
      window.Cypress ||
      window.__playwright__binding__ ||
      window.__pwInitScripts ||
      window.domAutomation ||
      window.domAutomationController ||
      navigator.headless === true
    );
    var hasAutomationDocKey = false;
    try {
      var docKeys = Object.keys(document);
      for (var k = 0; k < docKeys.length; k++) {
        if (/^(\$cdc_|__webdriver|__selenium|__fxdriver)/.test(docKeys[k])) {
          hasAutomationDocKey = true;
          break;
        }
      }
    } catch (e) {}
    if (
      navigator.webdriver === true ||
      hasAutomationGlobal ||
      hasAutomationDocKey ||
      document.visibilityState === "prerender" ||
      /(bot|crawl|spider|slurp|mediapartners|adsbot|google-inspectiontool|googleother|google-extended|lighthouse|pagespeed|gtmetrix|pingdom|uptime|headlesschrome|phantomjs|playwright|puppeteer|selenium|curl|wget|python-requests|python-urllib|axios|node-fetch|facebookexternalhit|facebot|meta-externalagent|meta-externalfetcher|meta-webindexer|facebookcatalog|instagrambot|twitterbot|linkedinbot|whatsapp|telegrambot|discordbot|applebot|bingbot|duckduckbot|yandexbot|baiduspider|semrush|ahrefs|mj12bot|dotbot|petalbot|bytespider|gptbot|claudebot|ccbot)/i.test(ua)
    ) {
      return;
    }
  } catch (e) {}

  function initGa4(id) {
    if (!id || !/^G-[A-Z0-9]+$/i.test(id)) return;
    if (window.__mwnGa4Initialized) return;
    window.__mwnGa4Initialized = true;

    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id);
    document.head.appendChild(s);

    window.dataLayer = window.dataLayer || [];
    function gtag() { window.dataLayer.push(arguments); }
    window.gtag = window.gtag || gtag;
    window.gtag("js", new Date());
    window.gtag("config", id);
  }

  function whenVisible(fn) {
    if (document.visibilityState !== "hidden") {
      fn();
      return;
    }
    var done = false;
    function onVis() {
      if (done || document.visibilityState === "hidden") return;
      done = true;
      document.removeEventListener("visibilitychange", onVis);
      fn();
    }
    document.addEventListener("visibilitychange", onVis);
  }

  whenVisible(function () {
    initGa4(GA4_MEASUREMENT_ID);
  });

  function initBehaviorTracking() {
    var deepReadSent = false;
    var scrollTicking = false;
    var observer = null;
    var sentinel = null;

    function getScrollPercent() {
      var docHeight = Math.max(
        document.documentElement.scrollHeight || 0,
        document.body ? document.body.scrollHeight || 0 : 0
      );
      if (docHeight <= 0) return 0;
      return Math.min(100, Math.max(0, Math.round(((window.scrollY + window.innerHeight) / docHeight) * 100)));
    }

    function onScroll() {
      if (deepReadSent || scrollTicking) return;
      scrollTicking = true;
      var schedule = window.requestAnimationFrame || function (cb) { return setTimeout(cb, 100); };
      schedule(function () {
        scrollTicking = false;
        if (!deepReadSent && getScrollPercent() >= 60) {
          fireDeepRead("scroll_60");
        }
      });
    }

    function fireDeepRead(trigger) {
      if (deepReadSent) return;
      deepReadSent = true;
      window.removeEventListener("scroll", onScroll);
      if (observer) {
        observer.disconnect();
        observer = null;
      }
      if (sentinel && sentinel.parentNode) {
        sentinel.parentNode.removeChild(sentinel);
        sentinel = null;
      }
      if (typeof window.gtag === "function") {
        window.gtag("event", "deep_read_scroll", {
          page_path: window.location.pathname || "/",
          scroll_percent: getScrollPercent(),
          trigger: trigger
        });
      }
    }

    window.addEventListener("scroll", onScroll, { passive: true });

    function setupContentEndObserver() {
      if (deepReadSent) return;
      var container =
        document.querySelector(".art-body") ||
        document.querySelector("main.alerts-main") ||
        document.querySelector("article") ||
        document.querySelector("main");

      if (container && "IntersectionObserver" in window) {
        sentinel = document.createElement("span");
        sentinel.setAttribute("aria-hidden", "true");
        sentinel.style.cssText = "display:block;width:1px;height:1px;pointer-events:none;";
        container.appendChild(sentinel);

        observer = new IntersectionObserver(function (entries) {
          for (var i = 0; i < entries.length; i++) {
            if (entries[i].isIntersecting) {
              fireDeepRead("content_end");
              break;
            }
          }
        }, { threshold: 0 });
        observer.observe(sentinel);
      } else if (getScrollPercent() >= 60) {
        fireDeepRead("scroll_60");
      }
    }

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", setupContentEndObserver);
    } else {
      setupContentEndObserver();
    }

    function detectPlacement(link) {
      if (link.id === "es-d-cta") return "sticky_sidebar";
      if (link.id === "es-m-cta") return "mobile_in_article";
      if (link.id === "es-ms-cta") return "mobile_bottom_bar";
      if ((link.classList && link.classList.contains("gear-cta")) || (link.closest && link.closest("#gear-grid"))) {
        return "alerts_gear_card";
      }
      if (link.closest && link.closest("header, nav.bbc-nav, .nav-links")) return "header_nav";
      if (link.closest && link.closest("footer")) return "footer_nav";
      try {
        var medium = new URL(link.href, window.location.origin).searchParams.get("utm_medium");
        if (medium) return medium;
      } catch (e) {}
      return "inline_link";
    }

    document.addEventListener("click", function (e) {
      var target = e.target;
      if (target && target.nodeType === 3) {
        target = target.parentElement;
      }
      if (!target || typeof target.closest !== "function") return;
      var link = target.closest('a[href*="elesurvivor.com"]');
      if (!link) return;
      if (typeof window.gtag === "function") {
        window.gtag("event", "elesurvivor_click", {
          link_url: link.href,
          placement: detectPlacement(link),
          page_path: window.location.pathname || "/",
          transport_type: "beacon"
        });
      }
    }, true);
  }

  initBehaviorTracking();

  var isSub = window.location.pathname.indexOf("/articles/") !== -1;
  var cfgUrl = (isSub ? "../" : "./") + "data/analytics_config.json";
  fetch(cfgUrl)
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (cfg) {
      if (!cfg) return;
      if (cfg.ga4_id && /^G-[A-Z0-9]+$/i.test(cfg.ga4_id.trim())) {
        whenVisible(function () {
          initGa4(cfg.ga4_id.trim());
        });
      }
      if (cfg.goatcounter_site && /^[a-z0-9-]+$/i.test(cfg.goatcounter_site.trim())) {
        whenVisible(function () {
          if (window.__mwnGoatCounterInitialized) return;
          window.__mwnGoatCounterInitialized = true;
          var site = cfg.goatcounter_site.trim().toLowerCase();
          var g = document.createElement("script");
          g.async = true;
          g.src = "//gc.zgo.at/count.js";
          g.setAttribute("data-goatcounter", "https://" + site + ".goatcounter.com/count");
          document.head.appendChild(g);
        });
      }
    })
    .catch(function () {});
})();
