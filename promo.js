/* EleSurvivor Native Partner Unit — Topic-Matched Static Cards from data/gear.json */
(function () {
  const FALLBACK_GEAR = {
    scenarios: {
      winter_freeze: [
        {
          title: "Avero StormStove",
          tag: "HEAT & COOKING",
          price: "$59.99",
          why: "Compact off-grid stove for boiling water and warming meals during freezing blackouts.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/Edit-this-exact-image-Keep-everything-i.png?v=1795704252",
          url: "https://elesurvivor.com/products/avero-stormstove"
        },
        {
          title: "Auvely® Emergency Power Bank",
          tag: "BACKUP POWER",
          price: "$49.99",
          why: "Keeps phones, NOAA radios, and medical sensors charged when sub-zero storms knock out lines.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/341a07d5-0daf-4ae9-92dd-3ffe4dac94c8.png?v=1795704919",
          url: "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank"
        },
        {
          title: "VoltSafe 4-in-1 Jump Starter",
          tag: "VEHICLE & POWER",
          price: "$99.99",
          why: "Starts dead car batteries in deep freezes plus portable USB backup power.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/AE744687-BCF4-407F-8175-F20CCB475E58.jpg?v=1795703221",
          url: "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter"
        }
      ],
      hurricane: [
        {
          title: "Auvely® Emergency Power Bank",
          tag: "STORM POWER",
          price: "$49.99",
          why: "Essential phone & alert-radio backup during multi-day coastal hurricane outages.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/341a07d5-0daf-4ae9-92dd-3ffe4dac94c8.png?v=1795704919",
          url: "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank"
        },
        {
          title: "HIGHCOUNTRY COOK SYSTEM",
          tag: "72H MEAL PREP",
          price: "$199.00",
          why: "All-in-one storm cooking kit for safe hot meals and water purification after flooding.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/RR_PDPCallouts_HighcountryCookSystems_Product.jpg?v=1795757228",
          url: "https://elesurvivor.com/products/highcountry-cook-system"
        },
        {
          title: "VoltSafe 4-in-1 Jump Starter",
          tag: "EVACUATION READY",
          price: "$99.99",
          why: "Keep your evacuation vehicle ready with jump-start, tire inflation, and emergency light.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/AE744687-BCF4-407F-8175-F20CCB475E58.jpg?v=1795703221",
          url: "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter"
        }
      ],
      grid_outage: [
        {
          title: "Auvely® Emergency Power Bank",
          tag: "PHONE & LIGHT",
          price: "$49.99",
          why: "Compact reserve power for family communications during rolling blackouts.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/341a07d5-0daf-4ae9-92dd-3ffe4dac94c8.png?v=1795704919",
          url: "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank"
        },
        {
          title: "HIGHCOUNTRY COOK SYSTEM",
          tag: "OFF-GRID KITCHEN",
          price: "$199.00",
          why: "Reliable cooking & boiling setup when electric ranges and gas lines are disrupted.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/RR_PDPCallouts_HighcountryCookSystems_Product.jpg?v=1795757228",
          url: "https://elesurvivor.com/products/highcountry-cook-system"
        },
        {
          title: "Avero StormStove",
          tag: "COMPACT STOVE",
          price: "$59.99",
          why: "Lightweight backup stove for 72-hour household blackout readiness.",
          img: "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/Edit-this-exact-image-Keep-everything-i.png?v=1795704252",
          url: "https://elesurvivor.com/products/avero-stormstove"
        }
      ]
    }
  };

  let products = [];
  let idx = 0;
  const impressionsSent = {};

  function isAlertsPage() {
    const p = (window.location.pathname || "").toLowerCase();
    return p.indexOf("/alerts") !== -1 || p.endsWith("alerts.html") || Boolean(document.getElementById("gear-grid"));
  }

  function getArticleText() {
    const h1 = document.querySelector(".article-main h1, h1");
    const metaDesc = document.querySelector('meta[name="description"]');
    return (
      ((h1 && h1.textContent) || "") + " " +
      (document.title || "") + " " +
      ((metaDesc && metaDesc.content) || "")
    );
  }

  function isEmergencyArticle() {
    if (!document.querySelector(".art-body")) return false;
    const metaSec = document.querySelector('meta[property="article:section"]');
    const sec = (metaSec && metaSec.content ? metaSec.content : "").trim().toLowerCase();
    if (sec === "earth" || sec === "readiness") return true;
    return /\b(storm|tornado|hurricane|flood|blackout|outage|power grid|grid|utility|wildfire|blizzard|freeze|ice storm|heatwave|emergency|severe weather|earthquake|preparedness|72-hour|backup power)\b/i.test(getArticleText());
  }

  function detectTopicScenario() {
    const txt = getArticleText();
    if (/\b(winter|freeze|blizzard|snowstorm|snow|ice storm|cold snap|sub-zero|polar|heating|hypothermia)\b/i.test(txt)) {
      return { scenario: "winter_freeze", preferVehicle: false };
    }
    if (/\b(hurricane|tropical storm|cyclone|flood|tornado|coastal|evacuat|wildfire|severe storm)\b/i.test(txt)) {
      return { scenario: "hurricane", preferVehicle: /\b(evacuat|highway|road|traffic|stranded)\b/i.test(txt) };
    }
    if (/\b(roadside|highway|car battery|jump starter|stranded|winter driving|vehicle)\b/i.test(txt)) {
      return { scenario: "winter_freeze", preferVehicle: true };
    }
    return { scenario: "grid_outage", preferVehicle: false };
  }

  function getArticleCampaign() {
    const metaSec = document.querySelector('meta[property="article:section"]');
    const sec = (metaSec && metaSec.content ? metaSec.content : "general").trim().toLowerCase();
    return sec.replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "general";
  }

  function cleanBaseUrl(rawUrl) {
    try {
      const u = new URL(rawUrl);
      u.search = "";
      return u.toString();
    } catch (_) {
      return String(rawUrl || "").split("?")[0];
    }
  }

  function withUtm(url, medium) {
    const base = cleanBaseUrl(url);
    const camp = getArticleCampaign();
    let qs = "utm_source=mwnwire&utm_medium=" + encodeURIComponent(medium) + "&utm_campaign=" + encodeURIComponent(camp);
    try {
      if (window.mwnAttribution && typeof window.mwnAttribution.buildContentTag === "function") {
        const tag = window.mwnAttribution.buildContentTag(medium);
        if (tag) qs += "&utm_content=" + encodeURIComponent(tag);
      }
    } catch (_) {}
    return base + "?" + qs;
  }

  function hashPathname(path) {
    const str = String(path || "/");
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function buildGeneralNewsProducts(gearJson) {
    const scenarios = (gearJson && gearJson.scenarios) || FALLBACK_GEAR.scenarios;
    const pools = [
      scenarios.grid_outage,
      scenarios.winter_freeze,
      scenarios.hurricane,
      FALLBACK_GEAR.scenarios.winter_freeze,
      FALLBACK_GEAR.scenarios.grid_outage
    ];
    const matchers = [
      /auvely|power bank/i,
      /avero|stormstove/i,
      /voltsafe|jump/i
    ];
    return matchers.map(function (re) {
      for (let i = 0; i < pools.length; i++) {
        const arr = pools[i];
        if (!Array.isArray(arr)) continue;
        const found = arr.find(function (p) { return p && re.test(p.title || ""); });
        if (found) return found;
      }
      return null;
    }).filter(Boolean);
  }

  function pickProductsFromGear(gearJson) {
    const scenarios = (gearJson && gearJson.scenarios) || FALLBACK_GEAR.scenarios;
    const match = detectTopicScenario();
    const isContextual = isEmergencyArticle() || isAlertsPage() || match.scenario !== "grid_outage" || match.preferVehicle;
    if (isContextual) {
      const list = (scenarios[match.scenario] || scenarios.grid_outage || []).slice();
      if (match.preferVehicle) {
        const vIdx = list.findIndex(function (p) { return /voltsafe|jump/i.test(p.title || ""); });
        if (vIdx > 0) {
          const picked = list.splice(vIdx, 1)[0];
          list.unshift(picked);
        }
      }
      return list.length ? list : FALLBACK_GEAR.scenarios.grid_outage.slice();
    }

    const pool = buildGeneralNewsProducts(gearJson);
    if (!pool.length) return FALLBACK_GEAR.scenarios.grid_outage.slice();
    const offset = hashPathname(window.location.pathname) % pool.length;
    return pool.slice(offset).concat(pool.slice(0, offset));
  }

  function trackImpression(placement, product) {
    if (impressionsSent[placement]) return;
    impressionsSent[placement] = true;
    try {
      if (typeof window.gtag === "function") {
        const attr = (window.mwnAttribution && typeof window.mwnAttribution.get === "function")
          ? window.mwnAttribution.get()
          : {};
        window.gtag("event", "elesurvivor_impression", {
          placement: placement,
          product_title: (product && product.title) || "",
          campaign: getArticleCampaign(),
          origin_source: attr.utm_source || "(direct)",
          us_state: attr.us_state || "",
          page_path: window.location.pathname || "/"
        });
      }
    } catch (_) {}
  }

  function observeImpression(el, placement) {
    if (!el || impressionsSent[placement]) return;
    const fire = function () {
      const p = products[idx] || products[0];
      trackImpression(placement, p);
    };
    if ("IntersectionObserver" in window) {
      const obs = new IntersectionObserver(function (entries) {
        for (let i = 0; i < entries.length; i++) {
          if (entries[i].isIntersecting) {
            fire();
            obs.disconnect();
            break;
          }
        }
      }, { threshold: 0.25 });
      obs.observe(el);
    } else {
      fire();
    }
  }

  function bindClickTracking(el, placement) {
    if (!el || el.dataset.esTracked === "1") return;
    el.dataset.esTracked = "1";
    el.addEventListener("click", function () {
      try {
        if (window.goatcounter && typeof window.goatcounter.count === "function") {
          const p = products[idx] || products[0];
          window.goatcounter.count({
            path: "event/elesurvivor-click/" + placement,
            title: "EleSurvivor Click (" + placement + ": " + ((p && p.title) || "") + ")",
            event: true
          });
        }
      } catch (_) {}
    });
  }

  function mountDesktopRail() {
    const sidebar = document.querySelector(".article-sidebar");
    if (!sidebar || document.getElementById("es-rail-wrap")) return;
    const emergency = isEmergencyArticle();
    const wrap = document.createElement("div");
    wrap.id = "es-rail-wrap";
    wrap.className = "es-rail-wrap es-desktop-only" + (emergency ? " es-rail-top" : "");
    wrap.innerHTML = `
      <div class="es-rail-card">
        <div class="es-rail-head">
          <span class="es-live-badge"><span class="es-pulse-dot"></span> <span id="es-d-tag">STORM &amp; GRID READY</span></span>
          <span>PARTNER</span>
        </div>
        <div class="es-img-box">
          <img id="es-d-img" src="" alt="EleSurvivor Gear" loading="lazy" />
          <div id="es-d-price" class="es-price-pill"></div>
        </div>
        <div class="es-rail-body">
          <div class="es-kicker">EleSurvivor · U.S. Preparedness</div>
          <h3 id="es-d-title" class="es-prod-title"></h3>
          <p id="es-d-desc" class="es-desc">Field-tested gear for 72-hour blackouts, severe storms, and roadside emergencies.</p>
          <ul class="es-perks">
            <li>Fast U.S. shipping from EleSurvivor</li>
            <li>Built for real grid-down outages</li>
          </ul>
          <a id="es-d-cta" class="es-cta" href="#" target="_blank" rel="sponsored noopener noreferrer">Shop EleSurvivor Now ↗</a>
          <div class="es-dots" id="es-d-dots"></div>
        </div>
      </div>`;
    if (emergency && sidebar.firstChild) {
      sidebar.insertBefore(wrap, sidebar.firstChild);
    } else {
      sidebar.appendChild(wrap);
    }
    observeImpression(wrap, "sticky_sidebar");
  }

  function mountMobileInArticle() {
    const body = document.querySelector(".art-body");
    if (!body || document.getElementById("es-mob-inline")) return;
    const paras = body.querySelectorAll("p");
    if (!paras.length) return;
    const emergency = isEmergencyArticle();
    const card = document.createElement("div");
    card.id = "es-mob-inline";
    card.className = "es-mob-card es-mobile-only";
    card.innerHTML = `
      <div class="es-mob-top">
        <span class="es-live-badge"><span class="es-pulse-dot"></span> ${emergency ? "STORM &amp; OUTAGE GEAR" : "BE STORM READY"}</span>
        <span>PARTNER · ELESURVIVOR</span>
      </div>
      <div class="es-mob-row">
        <img id="es-m-img" class="es-mob-thumb" src="" alt="EleSurvivor" loading="lazy" />
        <div class="es-mob-info">
          <div id="es-m-title" class="es-mob-title"></div>
          <div id="es-m-sub" class="es-mob-sub"></div>
          <a id="es-m-cta" class="es-mob-cta" href="#" target="_blank" rel="sponsored noopener noreferrer">Shop Now ↗</a>
        </div>
      </div>`;
    const anchor = paras[Math.min(1, paras.length - 1)];
    anchor.insertAdjacentElement("afterend", card);
    observeImpression(card, "mobile_in_article");
  }

  function mountMobileStickyBar() {
    // Do not overlap alerts.html gear cards or interactive controls
    if (isAlertsPage()) return;
    if (sessionStorage.getItem("es_bar_closed") === "1") return;
    if (document.getElementById("es-mob-sticky")) return;
    const bar = document.createElement("div");
    bar.id = "es-mob-sticky";
    bar.className = "es-mob-sticky es-mobile-only";
    bar.innerHTML = `
      <img id="es-ms-img" src="" alt="EleSurvivor" />
      <div class="es-mob-sticky-txt">
        <strong id="es-ms-title"></strong>
        <span id="es-ms-price"></span>
      </div>
      <a id="es-ms-cta" href="#" target="_blank" rel="sponsored noopener noreferrer">Shop ↗</a>
      <button type="button" class="es-close" aria-label="Close">×</button>`;
    bar.querySelector(".es-close").addEventListener("click", function () {
      bar.remove();
      sessionStorage.setItem("es_bar_closed", "1");
    });
    document.body.appendChild(bar);
    observeImpression(bar, "mobile_bottom_bar");
  }

  function render() {
    const p = products[idx];
    if (!p) return;
    const set = function (id, fn) { const el = document.getElementById(id); if (el) fn(el); };
    set("es-d-tag", function (el) { el.textContent = p.tag || "STORM & GRID READY"; });
    set("es-d-img", function (el) { el.src = p.img; el.alt = p.title || "EleSurvivor Gear"; });
    set("es-d-price", function (el) { el.textContent = p.price; });
    set("es-d-title", function (el) { el.textContent = p.title; });
    set("es-d-desc", function (el) {
      el.textContent = p.why || "Field-tested gear for 72-hour blackouts, severe storms, and roadside emergencies.";
    });
    set("es-d-cta", function (el) {
      el.href = withUtm(p.url, "sticky_sidebar");
      bindClickTracking(el, "sticky_sidebar");
    });
    set("es-d-dots", function (el) {
      el.innerHTML = products.map(function (_, i) {
        return '<button type="button" class="es-dot ' + (i === idx ? "active" : "") + '" data-i="' + i + '" aria-label="Product ' + (i + 1) + '"></button>';
      }).join("");
      el.querySelectorAll(".es-dot").forEach(function (b) {
        b.addEventListener("click", function () { idx = Number(b.dataset.i); render(); });
      });
    });

    set("es-m-img", function (el) { el.src = p.img; el.alt = p.title || "EleSurvivor"; });
    set("es-m-title", function (el) { el.textContent = p.title; });
    set("es-m-sub", function (el) { el.textContent = p.price + " · " + (p.tag || "Ready for blackouts & storms"); });
    set("es-m-cta", function (el) {
      el.href = withUtm(p.url, "mobile_in_article");
      bindClickTracking(el, "mobile_in_article");
    });

    set("es-ms-img", function (el) { el.src = p.img; el.alt = p.title || "EleSurvivor"; });
    set("es-ms-title", function (el) { el.textContent = p.title; });
    set("es-ms-price", function (el) { el.textContent = p.price + " · EleSurvivor"; });
    set("es-ms-cta", function (el) {
      el.href = withUtm(p.url, "mobile_bottom_bar");
      bindClickTracking(el, "mobile_bottom_bar");
    });
  }

  function init() {
    products = pickProductsFromGear(FALLBACK_GEAR);
    mountDesktopRail();
    mountMobileInArticle();
    mountMobileStickyBar();
    render();

    fetch("/data/gear.json")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.scenarios) {
          products = pickProductsFromGear(d);
          idx = 0;
          render();
        }
      })
      .catch(function () {});
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
