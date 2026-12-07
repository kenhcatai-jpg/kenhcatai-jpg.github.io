/* Plug-and-play lightweight analytics loader (supports GA4 & GoatCounter) */
(function () {
  if (window.__mwnAnalyticsLoaded) return;
  window.__mwnAnalyticsLoaded = true;

  var GA4_MEASUREMENT_ID = "G-F5M4BLSZRD";

  var hash = window.location.hash || "";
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
    if (
      navigator.webdriver === true ||
      document.visibilityState === "prerender" ||
      /(bot|crawl|spider|slurp|mediapartners|adsbot|google-inspectiontool|googleother|google-extended|lighthouse|pagespeed|gtmetrix|pingdom|uptime|headlesschrome|phantomjs|playwright|puppeteer|selenium|curl|wget|python-requests|python-urllib|axios|node-fetch|facebookexternalhit|facebot|twitterbot|linkedinbot|whatsapp|telegrambot|discordbot|applebot|bingbot|duckduckbot|yandexbot|baiduspider|semrush|ahrefs|mj12bot|dotbot|petalbot|bytespider|gptbot|claudebot|ccbot)/i.test(ua)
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

  initGa4(GA4_MEASUREMENT_ID);

  var isSub = window.location.pathname.indexOf("/articles/") !== -1;
  var cfgUrl = (isSub ? "../" : "./") + "data/analytics_config.json";
  fetch(cfgUrl)
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (cfg) {
      if (!cfg) return;
      if (cfg.ga4_id && /^G-[A-Z0-9]+$/i.test(cfg.ga4_id.trim())) {
        initGa4(cfg.ga4_id.trim());
      }
      if (cfg.goatcounter_site && /^[a-z0-9-]+$/i.test(cfg.goatcounter_site.trim())) {
        if (window.__mwnGoatCounterInitialized) return;
        window.__mwnGoatCounterInitialized = true;
        var site = cfg.goatcounter_site.trim().toLowerCase();
        var g = document.createElement("script");
        g.async = true;
        g.src = "//gc.zgo.at/count.js";
        g.setAttribute("data-goatcounter", "https://" + site + ".goatcounter.com/count");
        document.head.appendChild(g);
      }
    })
    .catch(function () {});
})();
