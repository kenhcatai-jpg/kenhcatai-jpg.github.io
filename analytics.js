/* Plug-and-play lightweight analytics loader (supports GA4 & GoatCounter) */
(function () {
  try {
    if ((window.location.pathname || "").toLowerCase().indexOf("dashboard") !== -1) {
      return;
    }
  } catch (e) {}

  // Always expose lightweight UTM & US-state attribution helper (first_touch 7d + session_touch)
  (function initAttribution() {
    if (window.mwnAttribution) return;
    var FIRST_KEY = "mwn_first_touch_v1";
    var SESS_KEY = "mwn_session_touch_v1";
    var TTL_MS = 7 * 24 * 60 * 60 * 1000;

    function cleanVal(v, maxLen) {
      return String(v || "").trim().replace(/[^a-zA-Z0-9._:-]+/g, "_").replace(/^_+|_+$/g, "").slice(0, maxLen || 64);
    }

    function readJson(storage, key) {
      try {
        if (!storage) return null;
        var raw = storage.getItem(key);
        return raw ? JSON.parse(raw) : null;
      } catch (e) {
        return null;
      }
    }

    function writeJson(storage, key, obj) {
      try {
        if (storage) storage.setItem(key, JSON.stringify(obj));
      } catch (e) {}
    }

    function capture() {
      var now = Date.now();
      var utm = null;
      try {
        var sp = new URLSearchParams(window.location.search || "");
        var src = cleanVal(sp.get("utm_source"), 48);
        var med = cleanVal(sp.get("utm_medium"), 48);
        var camp = cleanVal(sp.get("utm_campaign"), 64);
        var cont = cleanVal(sp.get("utm_content"), 64);
        var st = cleanVal(sp.get("state"), 4).toUpperCase();
        if (/^[A-Z]{2}$/.test(st)) {
          try { if (window.localStorage) window.localStorage.setItem("mwn_alerts_state", st); } catch (e) {}
        }
        if (src || med || camp || cont) {
          utm = {
            utm_source: src,
            utm_medium: med,
            utm_campaign: camp,
            utm_content: cont,
            landing_path: (window.location.pathname || "/").slice(0, 120),
            ts: now
          };
          writeJson(window.sessionStorage, SESS_KEY, utm);
          var existingFirst = readJson(window.localStorage, FIRST_KEY);
          if (!existingFirst || !existingFirst.ts || (now - existingFirst.ts) > TTL_MS) {
            writeJson(window.localStorage, FIRST_KEY, utm);
          }
        }
      } catch (e) {}
    }

    function get() {
      var now = Date.now();
      var sess = readJson(window.sessionStorage, SESS_KEY) || {};
      var first = readJson(window.localStorage, FIRST_KEY) || {};
      if (first.ts && (now - first.ts) > TTL_MS) {
        first = {};
      }
      var state = "";
      try {
        var sp = new URLSearchParams(window.location.search || "");
        var qSt = cleanVal(sp.get("state"), 4).toUpperCase();
        if (/^[A-Z]{2}$/.test(qSt)) state = qSt;
        else if (window.localStorage) state = cleanVal(window.localStorage.getItem("mwn_alerts_state"), 4).toUpperCase();
      } catch (e) {}
      return {
        utm_source: sess.utm_source || first.utm_source || "",
        utm_medium: sess.utm_medium || first.utm_medium || "",
        utm_campaign: sess.utm_campaign || first.utm_campaign || "",
        utm_content: sess.utm_content || first.utm_content || "",
        first_source: first.utm_source || "",
        first_medium: first.utm_medium || "",
        first_campaign: first.utm_campaign || "",
        us_state: /^[A-Z]{2}$/.test(state) ? state : ""
      };
    }

    function buildContentTag(placement, extra) {
      var attr = get();
      var parts = [];
      if (attr.utm_source) parts.push(attr.utm_source);
      if (attr.us_state) parts.push(attr.us_state);
      if (placement) parts.push(cleanVal(placement, 32));
      if (extra) parts.push(cleanVal(extra, 32));
      return parts.join("__").slice(0, 96);
    }

    capture();
    window.mwnAttribution = {
      capture: capture,
      get: get,
      buildContentTag: buildContentTag
    };
  })();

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

  function ensureGtagStub() {
    window.dataLayer = window.dataLayer || [];
    if (typeof window.gtag !== "function") {
      window.gtag = function () { window.dataLayer.push(arguments); };
    }
  }

  ensureGtagStub();

  function initGa4(id) {
    if (!id || !/^G-[A-Z0-9]+$/i.test(id)) return;
    ensureGtagStub();
    if (window.__mwnGa4Initialized) return;
    window.__mwnGa4Initialized = true;

    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id);
    document.head.appendChild(s);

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
      if (link.dataset && link.dataset.gaPlacement) return link.dataset.gaPlacement;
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

    function handleOutboundInteraction(e) {
      if (e.type === "auxclick" && e.button !== 1) return;
      var target = e.target;
      if (target && target.nodeType === 3) {
        target = target.parentElement;
      }
      if (!target || typeof target.closest !== "function") return;
      ensureGtagStub();
      initGa4(GA4_MEASUREMENT_ID);

      var esLink = target.closest('a[href*="elesurvivor.com"]');
      if (esLink) {
        var esPlacement = detectPlacement(esLink);
        if (typeof window.gtag === "function") {
          var attr = (window.mwnAttribution && typeof window.mwnAttribution.get === "function")
            ? window.mwnAttribution.get()
            : {};
          window.gtag("event", "elesurvivor_click", {
            link_url: esLink.href,
            placement: esPlacement,
            page_path: window.location.pathname || "/",
            origin_source: attr.utm_source || "(direct)",
            origin_medium: attr.utm_medium || "(none)",
            origin_campaign: attr.utm_campaign || "",
            origin_content: attr.utm_content || "",
            first_source: attr.first_source || "",
            us_state: attr.us_state || "",
            transport_type: "beacon"
          });
        }
        try {
          if (
            !esLink.closest("#es-rail-wrap, #es-mob-inline, #es-mob-sticky") &&
            window.goatcounter &&
            typeof window.goatcounter.count === "function"
          ) {
            window.goatcounter.count({
              path: "elesurvivor_click/" + esPlacement,
              title: "EleSurvivor Click (" + esPlacement + ")",
              event: true
            });
          }
        } catch (_) {}
        return;
      }

      var partnerLink = target.closest('a[href*="lojesi.com"], a[href*="lumivorah.com"], a[href*="sleepershoulder.com"]');
      if (partnerLink) {
        if (partnerLink.closest("#es-rail-wrap, #es-mob-inline, #es-mob-sticky")) return;
        if (typeof window.gtag === "function") {
          var attrP = (window.mwnAttribution && typeof window.mwnAttribution.get === "function")
            ? window.mwnAttribution.get()
            : {};
          var hrefLow = (partnerLink.href || "").toLowerCase();
          var storeName = hrefLow.indexOf("lojesi.com") !== -1 ? "lojesi" : (hrefLow.indexOf("lumivorah.com") !== -1 ? "lumivorah" : "sleepershoulder");
          window.gtag("event", "partner_click", {
            store: storeName,
            link_url: partnerLink.href,
            placement: detectPlacement(partnerLink),
            page_path: window.location.pathname || "/",
            origin_source: attrP.utm_source || "(direct)",
            origin_medium: attrP.utm_medium || "(none)",
            origin_campaign: attrP.utm_campaign || "",
            origin_content: attrP.utm_content || "",
            first_source: attrP.first_source || "",
            us_state: attrP.us_state || "",
            transport_type: "beacon"
          });
        }
        return;
      }

      var extLink = target.closest('a[href^="http://"], a[href^="https://"]');
      if (!extLink) return;
      try {
        var parsedUrl = new URL(extLink.href, window.location.origin);
        var extHost = (parsedUrl.hostname || "").toLowerCase();
        var curHost = (window.location.hostname || "").toLowerCase();
        if (!extHost || extHost === curHost) return;
        if (typeof window.gtag === "function") {
          var attrO = (window.mwnAttribution && typeof window.mwnAttribution.get === "function")
            ? window.mwnAttribution.get()
            : {};
          window.gtag("event", "outbound_click", {
            link_url: extLink.href,
            link_domain: extHost,
            placement: detectPlacement(extLink),
            page_path: window.location.pathname || "/",
            origin_source: attrO.utm_source || "(direct)",
            origin_medium: attrO.utm_medium || "(none)",
            origin_campaign: attrO.utm_campaign || "",
            us_state: attrO.us_state || "",
            transport_type: "beacon"
          });
        }
      } catch (_) {}
    }

    document.addEventListener("click", handleOutboundInteraction, true);
    document.addEventListener("auxclick", handleOutboundInteraction, true);
  }

  initBehaviorTracking();

  var cfgUrl = "/data/analytics_config.json";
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
