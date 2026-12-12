/* EleSurvivor Native Partner Unit — 9-SKU Topic-Matched Static Cards & Hash-Rotated Fallback */
(function () {
  const CATALOG = {
    "tarnwild-cairn-solar-hand-crank-radio": {
      handle: "tarnwild-cairn-solar-hand-crank-radio",
      title: "Tarnwild Cairn™ – Solar Hand-Crank Radio",
      tag: "NOAA WEATHER RADIO",
      price: "$64.95",
      why: "Solar & hand-crank NOAA weather radio with flashlight and USB phone charging for severe storms.",
      img: "/assets/gear/tarnwild-cairn-solar-hand-crank-radio.webp",
      url: "https://elesurvivor.com/products/tarnwild-cairn%E2%84%A2-solar-hand-crank-radio"
    },
    "solarshield-solar-power-bank": {
      handle: "solarshield-solar-power-bank",
      title: "SolarShield™ Solar Power Bank",
      tag: "SOLAR POWER BANK",
      price: "$59.99",
      why: "Waterproof high-capacity solar power bank built to keep phones and alerts alive off-grid.",
      img: "/assets/gear/solarshield-solar-power-bank.webp",
      url: "https://elesurvivor.com/products/solarshield%E2%84%A2-solar-power-bank"
    },
    "auvely-emergency-power-bank": {
      handle: "auvely-emergency-power-bank",
      title: "Auvely® Emergency Power Bank",
      tag: "BACKUP POWER",
      price: "$49.99",
      why: "Compact emergency power reserve for phones, NOAA alerts, and lights during multi-day outages.",
      img: "/assets/gear/auvely-emergency-power-bank.webp",
      url: "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank"
    },
    "portable-power-station-1024wh-1800w-home-rv-backup": {
      handle: "portable-power-station-1024wh-1800w-home-rv-backup",
      title: "Portable Power Station 1024Wh 1800W, Home & RV Backup",
      tag: "HOME BACKUP POWER",
      price: "$429.00",
      why: "1024Wh LiFePO4 1800W power station to run essentials, routers, and medical gear through long blackouts.",
      img: "/assets/gear/portable-power-station-1024wh-1800w-home-rv-backup.webp",
      url: "https://elesurvivor.com/products/portable-power-station-1024wh-1800w-home-rv-backup"
    },
    "avero-stormstove": {
      handle: "avero-stormstove",
      title: "Avero StormStove",
      tag: "HEAT & COOKING",
      price: "$59.99",
      why: "Compact off-grid stove for boiling water and warming meals during freezing grid blackouts.",
      img: "/assets/gear/avero-stormstove.webp",
      url: "https://elesurvivor.com/products/avero-stormstove"
    },
    "voltsafe-4-in-1-jump-starter": {
      handle: "voltsafe-4-in-1-jump-starter",
      title: "VoltSafe 4-in-1 Jump Starter",
      tag: "ROADSIDE & POWER",
      price: "$99.99",
      why: "4-in-1 car jump starter, tire inflator, LED floodlight, and USB power bank for roadside emergencies.",
      img: "/assets/gear/voltsafe-4-in-1-jump-starter.webp",
      url: "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter"
    },
    "highcountry-cook-system": {
      handle: "highcountry-cook-system",
      title: "HIGHCOUNTRY COOK SYSTEM",
      tag: "OFF-GRID KITCHEN",
      price: "$199.00",
      why: "All-in-one camp and emergency cooking system for hot meals and safe boiled water anywhere.",
      img: "/assets/gear/highcountry-cook-system.webp",
      url: "https://elesurvivor.com/products/highcountry-cook-system"
    },
    "double-helix-spare-bed": {
      handle: "double-helix-spare-bed",
      title: "Double Helix™ Spare Bed",
      tag: "CAMP & SHELTER",
      price: "$69.00",
      why: "Portable inflatable camp and emergency shelter bed for wilderness trips or sudden evacuations.",
      img: "/assets/gear/double-helix-spare-bed.webp",
      url: "https://elesurvivor.com/products/double-helix%E2%84%A2-spare-bed"
    },
    "bysun-beacon": {
      handle: "bysun-beacon",
      title: "BYSUN BEACON",
      tag: "30W SOLAR KIT",
      price: "$164.95",
      why: "Portable 30W solar generator and power bank for multi-day off-grid storms and extended blackouts.",
      img: "/assets/gear/bysun-beacon.webp",
      url: "https://elesurvivor.com/products/bysun-beacon"
    }
  };

  const GENERAL_FALLBACK_HANDLES = [
    "auvely-emergency-power-bank",
    "solarshield-solar-power-bank",
    "avero-stormstove",
    "tarnwild-cairn-solar-hand-crank-radio",
    "voltsafe-4-in-1-jump-starter"
  ];

  let products = [];
  let idx = 0;
  const impressionsSent = {};

  function isAlertsPage() {
    const p = (window.location.pathname || "").toLowerCase();
    return p.indexOf("/alerts") !== -1 || p.endsWith("alerts.html") || Boolean(document.getElementById("gear-grid"));
  }

  function isGuidesPage() {
    const p = (window.location.pathname || "").toLowerCase();
    return p.indexOf("/guides") !== -1;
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
    if (sec === "sport" || sec === "sports" || sec === "culture" || sec === "entertainment" || sec === "lifestyle") {
      return false;
    }
    if (sec === "earth" || sec === "readiness") return true;
    return /\b(storm|tornado|hurricane|flood|blackout|outage|power grid|grid|utility|wildfire|blizzard|freeze|ice storm|heatwave|emergency|severe weather|earthquake|preparedness|readiness|72-hour|backup power|generator|substation|ercot|nerc|ferc|fema|noaa|evacuation|boil water)\b/i.test(getArticleText());
  }

  function isRelevantPage() {
    return isAlertsPage() || isGuidesPage() || isEmergencyArticle();
  }

  function detectTopicCategory() {
    const txt = getArticleText();
    if (/\b(road|roads|roadside|highway|highways|interstate|car|cars|driver|drivers|driving|traffic|vehicle|vehicles|motorist|stranded)\b/i.test(txt)) {
      return {
        primary: ["voltsafe-4-in-1-jump-starter"],
        secondary: ["auvely-emergency-power-bank", "tarnwild-cairn-solar-hand-crank-radio"]
      };
    }
    if (/\b(blackout|blackouts|power outage|outage|outages|grid|power grid|blizzard|blizzards|freeze|freezing|winter|ice storm|snowstorm|sub-zero|polar vortex|power cut|utility)\b/i.test(txt)) {
      return {
        primary: ["portable-power-station-1024wh-1800w-home-rv-backup", "avero-stormstove"],
        secondary: ["bysun-beacon", "auvely-emergency-power-bank"]
      };
    }
    if (isAlertsPage() || /\b(storm|storms|hurricane|hurricanes|tornado|tornadoes|flood|floods|flooding|weather|alert|alerts|noaa|cyclone|wildfire|severe)\b/i.test(txt)) {
      return {
        primary: [
          "tarnwild-cairn-solar-hand-crank-radio",
          "solarshield-solar-power-bank",
          "auvely-emergency-power-bank"
        ],
        secondary: ["bysun-beacon"]
      };
    }
    if (/\b(camp|camping|campsite|wilderness|park|parks|hiking|hike|hiker|outdoor|outdoors|backpacking|trail|trails)\b/i.test(txt)) {
      return {
        primary: ["highcountry-cook-system", "double-helix-spare-bed"],
        secondary: ["solarshield-solar-power-bank", "bysun-beacon"]
      };
    }
    return null;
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

  function withUtm(product, medium) {
    const base = cleanBaseUrl(product && product.url);
    const camp = getArticleCampaign();
    const handle = (product && product.handle) || "unknown";
    const qs =
      "utm_source=mwnwire" +
      "&utm_medium=" + encodeURIComponent(medium) +
      "&utm_campaign=" + encodeURIComponent(camp) +
      "&utm_content=" + encodeURIComponent(handle);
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

  function toProducts(handles) {
    return handles.map(function (h) { return CATALOG[h]; }).filter(Boolean);
  }

  function pickProducts() {
    const hash = hashPathname(window.location.pathname);
    const topic = detectTopicCategory();
    if (topic) {
      const pList = toProducts(topic.primary);
      const offset = pList.length ? (hash % pList.length) : 0;
      const rotatedPrimary = pList.slice(offset).concat(pList.slice(0, offset));
      return rotatedPrimary.concat(toProducts(topic.secondary));
    }

    const pool = toProducts(GENERAL_FALLBACK_HANDLES);
    const offset = hash % pool.length;
    return pool.slice(offset).concat(pool.slice(0, offset));
  }

  const SESSION_PRODUCT_KEY = "es_session_product";

  function pickSessionRandomProducts() {
    const handles = Object.keys(CATALOG);
    if (!handles.length) return [];
    let chosen = "";
    try {
      const saved = sessionStorage.getItem(SESSION_PRODUCT_KEY);
      if (saved && CATALOG[saved]) {
        chosen = saved;
      } else {
        chosen = handles[Math.floor(Math.random() * handles.length)];
        sessionStorage.setItem(SESSION_PRODUCT_KEY, chosen);
      }
    } catch (_) {
      chosen = handles[Math.floor(Math.random() * handles.length)];
    }
    return CATALOG[chosen] ? [CATALOG[chosen]] : [];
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
          product_handle: (product && product.handle) || "",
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
    try {
      if (sessionStorage.getItem("es_bar_closed") === "1") return;
    } catch (_) {}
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
      try {
        sessionStorage.setItem("es_bar_closed", "1");
      } catch (_) {}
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
      el.href = withUtm(p, "sticky_sidebar");
      bindClickTracking(el, "sticky_sidebar");
    });
    set("es-d-dots", function (el) {
      if (products.length <= 1) {
        el.innerHTML = "";
        return;
      }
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
      el.href = withUtm(p, "mobile_in_article");
      bindClickTracking(el, "mobile_in_article");
    });

    set("es-ms-img", function (el) { el.src = p.img; el.alt = p.title || "EleSurvivor"; });
    set("es-ms-title", function (el) { el.textContent = p.title; });
    set("es-ms-price", function (el) { el.textContent = p.price + " · EleSurvivor"; });
    set("es-ms-cta", function (el) {
      el.href = withUtm(p, "mobile_bottom_bar");
      bindClickTracking(el, "mobile_bottom_bar");
    });
  }

  function init() {
    const relevant = isRelevantPage();
    const isArticle = Boolean(document.querySelector(".art-body"));
    if (!relevant && !isArticle) return;

    if (relevant) {
      products = pickProducts();
      idx = 0;
      mountDesktopRail();
      mountMobileInArticle();
      mountMobileStickyBar();
    } else {
      products = pickSessionRandomProducts();
      idx = 0;
      mountDesktopRail();
      mountMobileStickyBar();
    }
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
