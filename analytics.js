/* Plug-and-play lightweight analytics loader (supports GA4 & GoatCounter) */
(function () {
  var isSub = window.location.pathname.indexOf("/articles/") !== -1;
  var cfgUrl = (isSub ? "../" : "./") + "data/analytics_config.json";
  fetch(cfgUrl)
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (cfg) {
      if (!cfg) return;
      if (cfg.ga4_id && /^G-[A-Z0-9]+$/i.test(cfg.ga4_id.trim())) {
        var id = cfg.ga4_id.trim();
        var s = document.createElement("script");
        s.async = true;
        s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id);
        document.head.appendChild(s);
        window.dataLayer = window.dataLayer || [];
        function gtag() { window.dataLayer.push(arguments); }
        window.gtag = gtag;
        gtag("js", new Date());
        gtag("config", id);
      }
      if (cfg.goatcounter_site && /^[a-z0-9-]+$/i.test(cfg.goatcounter_site.trim())) {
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
