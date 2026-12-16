/* MWN Contextual Partner Router — 4-Store Native Partner Unit (EleSurvivor, Lumivorah, Lojesi, Shoulder Sleeper) */
(function () {
  const ES_META = {
    store: "elesurvivor",
    brand: "EleSurvivor",
    brand_sub: "ELESURVIVOR · U.S. PREPAREDNESS",
    perks: ["Fast U.S. shipping from EleSurvivor", "Built for real grid-down outages"],
    cta_label: "Shop EleSurvivor ↗"
  };
  const LUMI_META = {
    store: "lumivorah",
    brand: "Lumivorah",
    brand_sub: "LUMIVORAH · TRAVEL COMFORT",
    perks: ["Fast U.S. shipping from Lumivorah", "Designed for cold drives & long trips"],
    cta_label: "Shop Lumivorah ↗"
  };
  const LOJESI_META = {
    store: "lojesi",
    brand: "Lojesi",
    brand_sub: "LOJESI · HOME & DIY TOOLS",
    perks: ["Fast U.S. shipping from Lojesi", "Jobsite-grade cordless power & DIY reliability"],
    cta_label: "Shop Lojesi ↗"
  };
  const SLEEP_META = {
    store: "sleepershoulder",
    brand: "Shoulder Sleeper",
    brand_sub: "SHOULDER SLEEPER · SLEEP & RELIEF",
    perks: ["Fast U.S. shipping from Shoulder Sleeper", "Ergonomic neck & shoulder pain relief"],
    cta_label: "Shop Shoulder Sleeper ↗"
  };

  function withMeta(meta, item) {
    return Object.assign({}, meta, item);
  }

  const CATALOG = {
    /* EleSurvivor (9 SKUs) */
    "tarnwild-cairn-solar-hand-crank-radio": withMeta(ES_META, {
      handle: "tarnwild-cairn-solar-hand-crank-radio",
      title: "Tarnwild Cairn™ – Solar Hand-Crank Radio",
      tag: "NOAA WEATHER RADIO",
      price: "$64.95",
      why: "Solar & hand-crank NOAA weather radio with flashlight and USB phone charging for severe storms.",
      img: "/assets/gear/tarnwild-cairn-solar-hand-crank-radio.webp",
      url: "https://elesurvivor.com/products/tarnwild-cairn%E2%84%A2-solar-hand-crank-radio"
    }),
    "solarshield-solar-power-bank": withMeta(ES_META, {
      handle: "solarshield-solar-power-bank",
      title: "SolarShield™ Solar Power Bank",
      tag: "SOLAR POWER BANK",
      price: "$59.99",
      why: "Waterproof high-capacity solar power bank built to keep phones and alerts alive off-grid.",
      img: "/assets/gear/solarshield-solar-power-bank.webp",
      url: "https://elesurvivor.com/products/solarshield%E2%84%A2-solar-power-bank"
    }),
    "auvely-emergency-power-bank": withMeta(ES_META, {
      handle: "auvely-emergency-power-bank",
      title: "Auvely® Emergency Power Bank",
      tag: "BACKUP POWER",
      price: "$49.99",
      why: "Compact emergency power reserve for phones, NOAA alerts, and lights during multi-day outages.",
      img: "/assets/gear/auvely-emergency-power-bank.webp",
      url: "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank"
    }),
    "portable-power-station-1024wh-1800w-home-rv-backup": withMeta(ES_META, {
      handle: "portable-power-station-1024wh-1800w-home-rv-backup",
      title: "Portable Power Station 1024Wh 1800W, Home & RV Backup",
      tag: "HOME BACKUP POWER",
      price: "$429.00",
      why: "1024Wh LiFePO4 1800W power station to run essentials, routers, and medical gear through long blackouts.",
      img: "/assets/gear/portable-power-station-1024wh-1800w-home-rv-backup.webp",
      url: "https://elesurvivor.com/products/portable-power-station-1024wh-1800w-home-rv-backup"
    }),
    "avero-stormstove": withMeta(ES_META, {
      handle: "avero-stormstove",
      title: "Avero StormStove",
      tag: "HEAT & COOKING",
      price: "$59.99",
      why: "Compact off-grid stove for boiling water and warming meals during freezing grid blackouts.",
      img: "/assets/gear/avero-stormstove.webp",
      url: "https://elesurvivor.com/products/avero-stormstove"
    }),
    "voltsafe-4-in-1-jump-starter": withMeta(ES_META, {
      handle: "voltsafe-4-in-1-jump-starter",
      title: "VoltSafe 4-in-1 Jump Starter",
      tag: "ROADSIDE & POWER",
      price: "$99.99",
      why: "4-in-1 car jump starter, tire inflator, LED floodlight, and USB power bank for roadside emergencies.",
      img: "/assets/gear/voltsafe-4-in-1-jump-starter.webp",
      url: "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter"
    }),
    "highcountry-cook-system": withMeta(ES_META, {
      handle: "highcountry-cook-system",
      title: "Highcountry Compact Camp Cook System",
      tag: "OFF-GRID KITCHEN",
      price: "$199.00",
      why: "All-in-one camp and emergency cooking system for hot meals and safe boiled water anywhere.",
      img: "/assets/gear/highcountry-cook-system.webp",
      url: "https://elesurvivor.com/products/highcountry-cook-system"
    }),
    "double-helix-spare-bed": withMeta(ES_META, {
      handle: "double-helix-spare-bed",
      title: "Double Helix™ Spare Bed",
      tag: "CAMP & SHELTER",
      price: "$69.00",
      why: "Portable inflatable camp and emergency shelter bed for wilderness trips or sudden evacuations.",
      img: "/assets/gear/double-helix-spare-bed.webp",
      url: "https://elesurvivor.com/products/double-helix%E2%84%A2-spare-bed"
    }),
    "bysun-beacon": withMeta(ES_META, {
      handle: "bysun-beacon",
      title: "BYSUN BEACON",
      tag: "30W SOLAR KIT",
      price: "$164.95",
      why: "Portable 30W solar generator and power bank for multi-day off-grid storms and extended blackouts.",
      img: "/assets/gear/bysun-beacon.webp",
      url: "https://elesurvivor.com/products/bysun-beacon"
    }),

    /* Lumivorah (2 SKUs) */
    "lumivorah-heated-shawl-blanket": withMeta(LUMI_META, {
      handle: "lumivorah-heated-shawl-blanket",
      title: "Lumivorah Heated Shawl Blanket",
      tag: "HEATED TRAVEL BLANKET",
      price: "$59.90",
      why: "Cordless wearable heated blanket built for freezing commutes, road trips, and drafty cabins.",
      img: "/assets/gear/lumivorah-heated-shawl-blanket.webp",
      url: "https://lumivorah.com/products/lumivorah-heated-shawl-blanket"
    }),
    "smart-car-hud-display-wireless-charger": withMeta(LUMI_META, {
      handle: "smart-car-hud-display-wireless-charger",
      title: "Smart Car HUD Display & Wireless Charger",
      tag: "CAR TRAVEL TECH",
      price: "$49.99",
      why: "Heads-up windshield navigation display with fast wireless phone charging for safer highway driving.",
      img: "/assets/gear/smart-car-hud-display-wireless-charger.webp",
      url: "https://lumivorah.com/products/smart-car-hud-display-wireless-charger"
    }),

    /* Lojesi (3 SKUs) */
    "brushless-1-4-in-quiet-hydraulic-impact-driver-tool-only": withMeta(LOJESI_META, {
      handle: "brushless-1-4-in-quiet-hydraulic-impact-driver-tool-only",
      title: "DeWalt 20V Brushless 1/4-in. Quiet Hydraulic Impact Driver",
      tag: "CORDLESS IMPACT DRIVER",
      price: "$219.00",
      why: "Ultra-compact 20V brushless quiet hydraulic impact driver (tool only) for home repairs, cabinetry, and tight-space DIY builds.",
      img: "/assets/gear/lojesi-dcf850-impact-driver.webp",
      url: "https://lojesi.com/products/brushless-1-4-in-quiet-hydraulic-impact-driver-tool-only"
    }),
    "usb-rechargeable-4v-cordless-dual-drive-ratchet-wrench-with-10-piece-set": withMeta(LOJESI_META, {
      handle: "usb-rechargeable-4v-cordless-dual-drive-ratchet-wrench-with-10-piece-set",
      title: "SKIL 4V USB-C Cordless Dual-Drive Ratchet Wrench (10-Pc Set)",
      tag: "DIY POWER TOOL KIT",
      price: "$169.00",
      why: "USB-C rechargeable cordless dual-drive ratchet wrench with 10-piece bit & socket set for quick household fixes and assembly.",
      img: "/assets/gear/lojesi-skil-4v-wrench-set.webp",
      url: "https://lojesi.com/products/usb-rechargeable-4v-cordless-dual-drive-ratchet-wrench-with-10-piece-set"
    }),
    "high-output-cp-2-5ah-battery-pack": withMeta(LOJESI_META, {
      handle: "high-output-cp-2-5ah-battery-pack",
      title: "Milwaukee M12 REDLITHIUM High Output CP 2.5Ah Battery Pack",
      tag: "TOOL BATTERY PACK",
      price: "$79.00",
      why: "Compact Milwaukee M12 REDLITHIUM high-output lithium battery pack for longer runtime on cordless DIY tools.",
      img: "/assets/gear/lojesi-cp25-battery-pack.webp",
      url: "https://lojesi.com/products/high-output-cp-2-5ah-battery-pack"
    }),

    /* Shoulder Sleeper (3 SKUs) */
    "contoured-cervical-support-pillow-with-removable-cover": withMeta(SLEEP_META, {
      handle: "contoured-cervical-support-pillow-with-removable-cover",
      title: "Contoured Ergonomic Neck Support Pillow",
      tag: "ERGONOMIC SLEEP PILLOW",
      price: "$109.00",
      why: "Orthopedic memory-foam cervical pillow engineered to align neck and shoulders for deeper sleep.",
      img: "/assets/gear/sleepershoulder-cervical-pillow.webp",
      url: "https://sleepershoulder.com/products/contoured-cervical-support-pillow-with-removable-cover"
    }),
    "cordless-red-light-shoulder-wrap": withMeta(SLEEP_META, {
      handle: "cordless-red-light-shoulder-wrap",
      title: "Cordless Heated Red Light Shoulder Wrap",
      tag: "HEATED SHOULDER RELIEF",
      price: "$140.00",
      why: "Cordless soothing heat, red-light therapy, and vibration wrap for daily shoulder and upper-back relief.",
      img: "/assets/gear/sleepershoulder-heated-wrap.webp",
      url: "https://sleepershoulder.com/products/cordless-red-light-shoulder-wrap"
    }),
    "adjustable-shoulder-support-pillow-arm-strap": withMeta(SLEEP_META, {
      handle: "adjustable-shoulder-support-pillow-arm-strap",
      title: "Adjustable Shoulder Support Pillow with Arm Strap",
      tag: "SIDE SLEEPER SUPPORT",
      price: "$93.00",
      why: "Stabilizing side-sleeper shoulder pillow with arm strap to ease rotator cuff pressure overnight.",
      img: "/assets/gear/sleepershoulder-support-pillow.webp",
      url: "https://sleepershoulder.com/products/adjustable-shoulder-support-pillow-arm-strap"
    })
  };

  const STORE_HANDLES = {
    elesurvivor: [
      "tarnwild-cairn-solar-hand-crank-radio",
      "solarshield-solar-power-bank",
      "auvely-emergency-power-bank",
      "portable-power-station-1024wh-1800w-home-rv-backup",
      "avero-stormstove",
      "voltsafe-4-in-1-jump-starter",
      "highcountry-cook-system",
      "double-helix-spare-bed",
      "bysun-beacon"
    ],
    lumivorah: [
      "lumivorah-heated-shawl-blanket",
      "smart-car-hud-display-wireless-charger"
    ],
    lojesi: [
      "brushless-1-4-in-quiet-hydraulic-impact-driver-tool-only",
      "usb-rechargeable-4v-cordless-dual-drive-ratchet-wrench-with-10-piece-set",
      "high-output-cp-2-5ah-battery-pack"
    ],
    sleepershoulder: [
      "contoured-cervical-support-pillow-with-removable-cover",
      "cordless-red-light-shoulder-wrap",
      "adjustable-shoulder-support-pillow-arm-strap"
    ]
  };

  const GENERAL_FALLBACK_STORES = ["lojesi", "sleepershoulder", "lumivorah"];

  let products = [];
  let idx = 0;
  const impressionsSent = {};

  function isHomePage() {
    const p = (window.location.pathname || "/").toLowerCase();
    return p === "" || p === "/" || p === "/index.html" || p.endsWith("/index.html");
  }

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
    return /\b(storm|tornado|hurricane|flood|blackout|power outage|grid outage|electrical outage|water outage|power grid|grid|utility|wildfire|blizzard|freeze|ice storm|heatwave|emergency|severe weather|earthquake|preparedness|readiness|72-hour|backup power|generator|solar|home battery|substation|ercot|nerc|ferc|fema|noaa|evacuation|boil water)\b/i.test(getArticleText());
  }

  function detectDirectStore() {
    if (isAlertsPage() || isGuidesPage() || isEmergencyArticle()) {
      return "elesurvivor";
    }
    const txt = getArticleText();
    if (/\b(winter driving|road|roads|highway|highways|car|cars|driver|drivers|driving|motorist|travel|traveler|flight|flights|airline|commute|commuter|snow|ice|freeze)\b/i.test(txt)) {
      return "lumivorah";
    }
    if (/\b(home repair|housing|renovation|construction|diy|tools|tool|drill|infrastructure|homeowner|homeowners)\b/i.test(txt)) {
      return "lojesi";
    }
    if (/\b(sleep|sleeping|sleeper|insomnia|pillow|mattress|neck pain|shoulder pain|rotator cuff|back pain|posture|ergonomic|orthopedic|chiropractor|physical therapy)\b/i.test(txt)) {
      return "sleepershoulder";
    }
    return null;
  }

  function detectEleSurvivorTopic() {
    const txt = getArticleText();
    if (/\b(road|roads|roadside|highway|highways|interstate|car|cars|driver|drivers|driving|traffic|vehicle|vehicles|motorist|stranded)\b/i.test(txt)) {
      return {
        primary: ["voltsafe-4-in-1-jump-starter"],
        secondary: ["auvely-emergency-power-bank", "tarnwild-cairn-solar-hand-crank-radio"]
      };
    }
    if (/\b(blackout|blackouts|power outage|grid outage|electrical outage|water outage|grid|power grid|blizzard|blizzards|freeze|freezing|winter|ice storm|snowstorm|sub-zero|polar vortex|power cut|utility)\b/i.test(txt)) {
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
    const store = (product && product.store) || "partner";
    const camp = store + "_" + getArticleCampaign();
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

  function rotateByHash(list, hash) {
    if (!list.length) return [];
    const offset = hash % list.length;
    return list.slice(offset).concat(list.slice(0, offset));
  }

  function pickProducts(allowGeneralFallback) {
    const hash = hashPathname(window.location.pathname);
    const store = detectDirectStore();
    if (store === "elesurvivor") {
      const topic = detectEleSurvivorTopic();
      if (topic) {
        const rotatedPrimary = rotateByHash(toProducts(topic.primary), hash);
        return {
          products: rotatedPrimary.concat(toProducts(topic.secondary)),
          isFallback: false
        };
      }
      return {
        products: rotateByHash(toProducts(STORE_HANDLES.elesurvivor), hash),
        isFallback: false
      };
    }
    if (store) {
      const handles = STORE_HANDLES[store];
      if (!handles || !handles.length) return { products: [], isFallback: false };
      return {
        products: rotateByHash(toProducts(handles), hash),
        isFallback: false
      };
    }
    if (!allowGeneralFallback) {
      return { products: [], isFallback: false };
    }
    const fallbackStore = GENERAL_FALLBACK_STORES[hash % GENERAL_FALLBACK_STORES.length];
    const fallbackHandles = STORE_HANDLES[fallbackStore] || [];
    if (!fallbackHandles.length) return { products: [], isFallback: false };
    const skuHash = Math.floor(hash / GENERAL_FALLBACK_STORES.length);
    const rotated = rotateByHash(toProducts(fallbackHandles), skuHash);
    return {
      products: rotated.slice(0, 1),
      isFallback: true
    };
  }

  function buildEventPayload(placement, product) {
    const attr = (window.mwnAttribution && typeof window.mwnAttribution.get === "function")
      ? window.mwnAttribution.get()
      : {};
    const store = (product && product.store) || "partner";
    return {
      store: store,
      brand: (product && product.brand) || store,
      placement: placement,
      product_title: (product && product.title) || "",
      product_handle: (product && product.handle) || "",
      campaign: store + "_" + getArticleCampaign(),
      origin_source: attr.utm_source || "(direct)",
      us_state: attr.us_state || "",
      page_path: window.location.pathname || "/"
    };
  }

  function trackImpression(placement, product) {
    if (impressionsSent[placement]) return;
    impressionsSent[placement] = true;
    try {
      if (typeof window.gtag === "function") {
        const payload = buildEventPayload(placement, product);
        window.gtag("event", "partner_impression", payload);
        if (payload.store === "elesurvivor") {
          window.gtag("event", "elesurvivor_impression", payload);
        }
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
      const p = products[idx] || products[0];
      const store = (p && p.store) || "partner";
      try {
        if (typeof window.gtag === "function") {
          const payload = buildEventPayload(placement, p);
          window.gtag("event", "partner_click", payload);
        }
      } catch (_) {}
      try {
        if (window.goatcounter && typeof window.goatcounter.count === "function") {
          window.goatcounter.count({
            path: "partner_click/" + store + "/" + placement,
            title: ((p && p.brand) || store) + " Click (" + placement + ": " + ((p && p.title) || "") + ")",
            event: true
          });
        }
      } catch (_) {}
    });
  }

  function mountDesktopRail() {
    const sidebar = document.querySelector(".article-sidebar");
    if (!sidebar || document.getElementById("es-rail-wrap")) return;
    const wrap = document.createElement("div");
    wrap.id = "es-rail-wrap";
    wrap.className = "es-rail-wrap es-rail-top es-desktop-only";
    wrap.innerHTML = `
      <div class="es-rail-card">
        <div class="es-rail-head">
          <span class="es-live-badge"><span class="es-pulse-dot"></span> <span id="es-d-tag"></span></span>
          <span>PARTNER</span>
        </div>
        <div class="es-img-box">
          <img id="es-d-img" src="" alt="" loading="lazy" />
          <div id="es-d-price" class="es-price-pill"></div>
        </div>
        <div class="es-rail-body">
          <div id="es-d-kicker" class="es-kicker"></div>
          <h3 id="es-d-title" class="es-prod-title"></h3>
          <p id="es-d-desc" class="es-desc"></p>
          <ul id="es-d-perks" class="es-perks"></ul>
          <a id="es-d-cta" class="es-cta" href="#" target="_blank" rel="sponsored noopener noreferrer"></a>
          <div class="es-dots" id="es-d-dots"></div>
        </div>
      </div>`;
    if (typeof sidebar.prepend === "function") {
      sidebar.prepend(wrap);
    } else if (sidebar.firstChild) {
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
    const card = document.createElement("div");
    card.id = "es-mob-inline";
    card.className = "es-mob-card es-mobile-only";
    card.innerHTML = `
      <div class="es-mob-top">
        <span class="es-live-badge"><span class="es-pulse-dot"></span> <span id="es-m-tag"></span></span>
        <span id="es-m-partner"></span>
      </div>
      <div class="es-mob-row">
        <img id="es-m-img" class="es-mob-thumb" src="" alt="" loading="lazy" />
        <div class="es-mob-info">
          <div id="es-m-title" class="es-mob-title"></div>
          <div id="es-m-sub" class="es-mob-sub"></div>
          <a id="es-m-cta" class="es-mob-cta" href="#" target="_blank" rel="sponsored noopener noreferrer"></a>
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
      <img id="es-ms-img" src="" alt="" />
      <div class="es-mob-sticky-txt">
        <span class="es-ms-partner" style="display:inline-block;font-size:9px;font-weight:700;letter-spacing:.06em;color:#94a3b8;text-transform:uppercase;margin-right:4px;">PARTNER</span>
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
    const brandName = p.brand || "Partner";
    const ctaText = p.cta_label || ("Shop " + brandName + " ↗");

    set("es-d-tag", function (el) { el.textContent = p.tag || "PARTNER PICK"; });
    set("es-d-img", function (el) { el.src = p.img; el.alt = p.title || brandName; });
    set("es-d-price", function (el) { el.textContent = p.price; });
    set("es-d-kicker", function (el) { el.textContent = p.brand_sub || brandName.toUpperCase(); });
    set("es-d-title", function (el) { el.textContent = p.title; });
    set("es-d-desc", function (el) { el.textContent = p.why || ""; });
    set("es-d-perks", function (el) {
      el.innerHTML = "";
      const list = Array.isArray(p.perks) ? p.perks : [];
      for (let i = 0; i < list.length; i++) {
        const li = document.createElement("li");
        li.textContent = list[i];
        el.appendChild(li);
      }
    });
    set("es-d-cta", function (el) {
      el.textContent = ctaText;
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

    set("es-m-tag", function (el) { el.textContent = p.tag || "PARTNER PICK"; });
    set("es-m-partner", function (el) { el.textContent = "PARTNER · " + brandName.toUpperCase(); });
    set("es-m-img", function (el) { el.src = p.img; el.alt = p.title || brandName; });
    set("es-m-title", function (el) { el.textContent = p.title; });
    set("es-m-sub", function (el) { el.textContent = p.price + " · " + (p.tag || brandName); });
    set("es-m-cta", function (el) {
      el.textContent = ctaText;
      el.href = withUtm(p, "mobile_in_article");
      bindClickTracking(el, "mobile_in_article");
    });

    set("es-ms-img", function (el) { el.src = p.img; el.alt = p.title || brandName; });
    set("es-ms-title", function (el) { el.textContent = p.title; });
    set("es-ms-price", function (el) { el.textContent = p.price + " · " + brandName; });
    set("es-ms-cta", function (el) {
      el.href = withUtm(p, "mobile_bottom_bar");
      bindClickTracking(el, "mobile_bottom_bar");
    });
  }

  function init() {
    if (isHomePage()) return;
    const artBody = document.querySelector(".art-body");
    const hasArticle = Boolean(artBody && (window.location.pathname.indexOf("/articles/") === 0 || (artBody.textContent || "").trim().length > 0));
    if (!isAlertsPage() && !isGuidesPage() && !hasArticle) return;
    const hasSidebar = Boolean(document.querySelector(".article-sidebar"));
    const selection = pickProducts(hasArticle && hasSidebar);
    products = selection.products;
    if (!products || !products.length) return;
    idx = 0;
    mountDesktopRail();
    if (!selection.isFallback) {
      mountMobileInArticle();
    }
    mountMobileStickyBar();
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
