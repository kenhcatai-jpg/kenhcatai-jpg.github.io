/* EleSurvivor Native Partner Unit — Sticky Desktop Rail + Mobile In-Article & Bottom Bar */
(function () {
  const PRODUCTS = [{"title": "HIGHCOUNTRY COOK SYSTEM", "price": "$199.00", "url": "https://elesurvivor.com/products/highcountry-cook-system", "img": "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/RR_PDPCallouts_HighcountryCookSystems_Product.jpg?v=1795757228"}, {"title": "Auvely® Emergency Power Bank", "price": "$49.99", "url": "https://elesurvivor.com/products/auvely%C2%AE-emergency-power-bank", "img": "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/341a07d5-0daf-4ae9-92dd-3ffe4dac94c8.png?v=1795704919"}, {"title": "Avero StormStove", "price": "$59.99", "url": "https://elesurvivor.com/products/avero-stormstove", "img": "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/Edit-this-exact-image-Keep-everything-i.png?v=1795704252"}, {"title": "VoltSafe 4-in-1 Jump Starter", "price": "$99.99", "url": "https://elesurvivor.com/products/voltsafe-4-in-1-jump-starter", "img": "https://cdn.shopify.com/s/files/1/0975/4899/2809/files/AE744687-BCF4-407F-8175-F20CCB475E58.jpg?v=1795703221"}];
  if (!PRODUCTS.length) return;
  let idx = 0;

  function isEmergencyArticle() {
    if (!document.querySelector(".art-body")) return false;
    const metaSec = document.querySelector('meta[property="article:section"]');
    const sec = (metaSec && metaSec.content ? metaSec.content : "").trim().toLowerCase();
    if (sec === "earth" || sec === "readiness") return true;
    const h1 = document.querySelector(".article-main h1, h1");
    const txt = ((h1 && h1.textContent) || "") + " " + (document.title || "");
    return /\b(storm|tornado|hurricane|flood|blackout|outage|power grid|grid|utility|wildfire|blizzard|freeze|ice storm|heatwave|emergency|severe weather|earthquake|preparedness|72-hour|backup power)\b/i.test(txt);
  }

  function getArticleCampaign() {
    const metaSec = document.querySelector('meta[property="article:section"]');
    const sec = (metaSec && metaSec.content ? metaSec.content : "general").trim().toLowerCase();
    return sec.replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "general";
  }

  function withUtm(url, medium) {
    const camp = getArticleCampaign();
    return url + (url.indexOf("?") === -1 ? "?" : "&") + "utm_source=mwnwire&utm_medium=" + encodeURIComponent(medium) + "&utm_campaign=" + encodeURIComponent(camp);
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
          <span class="es-live-badge"><span class="es-pulse-dot"></span> STORM &amp; GRID READY</span>
          <span>PARTNER</span>
        </div>
        <div class="es-img-box">
          <img id="es-d-img" src="" alt="EleSurvivor Gear" loading="lazy" />
          <div id="es-d-price" class="es-price-pill"></div>
        </div>
        <div class="es-rail-body">
          <div class="es-kicker">EleSurvivor · U.S. Preparedness</div>
          <h3 id="es-d-title" class="es-prod-title"></h3>
          <p class="es-desc">Field-tested gear for 72-hour blackouts, severe storms, and roadside emergencies.</p>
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
  }

  function mountMobileStickyBar() {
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
  }

  function render() {
    const p = PRODUCTS[idx];
    if (!p) return;
    const set = (id, fn) => { const el = document.getElementById(id); if (el) fn(el); };
    set("es-d-img", el => el.src = p.img);
    set("es-d-price", el => el.textContent = p.price);
    set("es-d-title", el => el.textContent = p.title);
    set("es-d-cta", el => el.href = withUtm(p.url, "sticky_sidebar"));
    set("es-d-dots", el => {
      el.innerHTML = PRODUCTS.map((_, i) =>
        `<button type="button" class="es-dot ${i === idx ? "active" : ""}" data-i="${i}" aria-label="Product ${i+1}"></button>`
      ).join("");
      el.querySelectorAll(".es-dot").forEach(b => b.addEventListener("click", () => { idx = Number(b.dataset.i); render(); }));
    });

    set("es-m-img", el => el.src = p.img);
    set("es-m-title", el => el.textContent = p.title);
    set("es-m-sub", el => el.textContent = p.price + " · Ready for blackouts & storms");
    set("es-m-cta", el => el.href = withUtm(p.url, "mobile_in_article"));

    set("es-ms-img", el => el.src = p.img);
    set("es-ms-title", el => el.textContent = p.title);
    set("es-ms-price", el => el.textContent = p.price + " · EleSurvivor");
    set("es-ms-cta", el => el.href = withUtm(p.url, "mobile_bottom_bar"));
  }

  function init() {
    mountDesktopRail();
    mountMobileInArticle();
    mountMobileStickyBar();
    render();
    setInterval(() => {
      if (document.getElementById("es-rail-wrap") || document.getElementById("es-mob-inline") || document.getElementById("es-mob-sticky")) {
        idx = (idx + 1) % PRODUCTS.length;
        render();
      }
    }, 5000);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
