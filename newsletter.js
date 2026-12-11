/* MWN Automatic Email / Newsletter Capture Widget (Static GitHub Pages + AJAX) */
(function () {
  const DEFAULT_CFG = {
    enabled: true,
    provider: "formsubmit",
    beehiiv_form_id: "",
    beehiiv_loader_src: "https://subscribe-forms.beehiiv.com/v3/loader.js",
    beehiiv_attribution_src: "https://subscribe-forms.beehiiv.com/attribution.js",
    beehiiv_embed_url: "",
    endpoint: "https://formsubmit.co/ajax/contact@mwnwire.live",
    headline: "Get the 7:00 AM U.S. Morning Briefing",
    grid_headline: "Get the 7:00 AM U.S. Morning & Grid Alert Briefing",
    subtext: "Free 3-minute daily briefing on U.S. economy, severe weather, power grid risks, and major tech shifts. Zero spam — unsubscribe anytime.",
    cta_text: "Subscribe Free"
  };

  function loadBeehiivAttribution(src) {
    if (!src || window.__mwnBeehiivAttrLoaded) return;
    if (!/^https:\/\/subscribe-forms\.beehiiv\.com\//i.test(src)) return;
    window.__mwnBeehiivAttrLoaded = true;
    const s = document.createElement("script");
    s.type = "text/javascript";
    s.async = true;
    s.src = src;
    (document.body || document.head).appendChild(s);
  }

  function getArticleCategory() {
    const meta = document.querySelector('meta[property="article:section"]');
    if (meta && meta.content) return meta.content.trim();
    if (!document.getElementById("home-view")) {
      const pill = document.querySelector(".header-right .sync-pill");
      if (pill && pill.textContent) return pill.textContent.trim();
    }
    return "";
  }

  function isGridArticle() {
    if (document.getElementById("home-view")) return false;
    const cat = getArticleCategory().toLowerCase();
    if (cat === "earth" || cat === "readiness") return true;
    const h1 = document.querySelector(".article-main h1, h1");
    const txt = ((h1 && h1.textContent) || "") + " " + (document.title || "");
    return /\b(storm|tornado|hurricane|flood|blackout|outage|power grid|grid|utility|wildfire|blizzard|freeze|ice storm|heatwave|emergency|severe weather|earthquake|preparedness|72-hour|backup power)\b/i.test(txt);
  }

  function escHtml(str) {
    return String(str || "").replace(/[&<>"']/g, function (m) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m];
    });
  }

  function injectStyles() {
    if (document.getElementById("mwn-nl-style")) return;
    const style = document.createElement("style");
    style.id = "mwn-nl-style";
    style.textContent = `
      .mwn-nl-box {
        margin: 14px 0 20px;
        padding: 14px 18px;
        background: #ffffff;
        color: #0f172a;
        border: 1px solid #e2e8f0;
        border-radius: 6px;
        font-family: Inter, system-ui, -apple-system, sans-serif;
        box-shadow: none;
      }
      .mwn-nl-box.mwn-nl-subscribed {
        padding: 10px 14px;
        margin: 14px 0 18px;
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        border-left: 3px solid #16a34a;
        box-shadow: none;
      }
      .mwn-nl-subscribed-bar {
        font-size: 13px;
        font-weight: 600;
        color: #166534;
        line-height: 1.35;
      }
      .mwn-nl-box h3 {
        margin: 0 0 3px 0;
        font-family: Newsreader, Georgia, serif;
        font-size: 16.5px;
        line-height: 1.25;
        color: #0f172a;
      }
      .mwn-nl-box p {
        margin: 0 0 10px 0;
        font-size: 12.5px;
        line-height: 1.35;
        color: #475569;
      }
      .mwn-nl-form {
        display: flex;
        flex-wrap: wrap;
        align-items: stretch;
        gap: 8px;
      }
      .mwn-nl-form input[type="email"] {
        flex: 1 1 200px;
        min-width: 0;
        padding: 8px 11px;
        border: 1px solid #cbd5e1;
        border-radius: 4px;
        background: #ffffff;
        color: #0f172a;
        font-size: 13.5px;
        outline: none;
      }
      .mwn-nl-form input.mwn-nl-zip {
        flex: 0 0 112px;
        min-width: 0;
        padding: 8px 10px;
        border: 1px solid #cbd5e1;
        border-radius: 4px;
        background: #ffffff;
        color: #0f172a;
        font-size: 13px;
        outline: none;
      }
      .mwn-nl-form input.mwn-nl-zip:focus {
        border-color: #0f172a;
        box-shadow: 0 0 0 2px rgba(15, 23, 42, 0.12);
      }
      .mwn-nl-beehiiv-frame {
        width: 100%;
        height: 54px;
        border: 0;
        background: transparent;
      }
      .mwn-nl-form input[type="email"]::placeholder {
        color: #64748b;
        opacity: 1;
      }
      .mwn-nl-form input[type="email"]:focus {
        border-color: #0f172a;
        box-shadow: 0 0 0 2px rgba(15, 23, 42, 0.12);
      }
      .mwn-nl-form button {
        flex: 0 0 auto;
        white-space: nowrap;
        padding: 8px 14px;
        border: none;
        border-radius: 4px;
        background: #0f172a;
        color: #ffffff;
        font-size: 13px;
        font-weight: 700;
        cursor: pointer;
        transition: background 0.15s ease;
      }
      .mwn-nl-form button:hover {
        background: #1e293b;
      }
      .mwn-nl-form button:disabled {
        opacity: 0.65;
        cursor: wait;
      }
      .mwn-nl-msg {
        margin-top: 8px;
        font-size: 12.5px;
        font-weight: 600;
        line-height: 1.4;
      }
      .mwn-nl-msg:empty { display: none; }
      .mwn-nl-msg.ok { color: #15803d; }
      .mwn-nl-msg.err { color: #b91c1c; }
      .mwn-nl-home-wrap {
        max-width: 1200px;
        margin: 24px auto 0 auto;
        padding: 0 16px;
      }
    `;
    document.head.appendChild(style);
  }

  async function parseJsonResponse(res) {
    const rawText = await res.text();
    if (!rawText || !rawText.trim()) return null;
    try {
      const parsed = JSON.parse(rawText);
      return parsed && typeof parsed === "object" ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function getAttributionData() {
    try {
      if (window.mwnAttribution && typeof window.mwnAttribution.get === "function") {
        return window.mwnAttribution.get() || {};
      }
    } catch (_) {}
    return {};
  }

  async function submitEmail(cfg, email, category, extra) {
    const provider = (cfg.provider || "").toLowerCase();
    const endpoint = cfg.endpoint || "";
    const attr = getAttributionData();
    const opts = extra || {};
    const zipClean = String(opts.zip || "").replace(/\D+/g, "").slice(0, 5);
    const stateClean = String(opts.us_state || attr.us_state || "").trim().toUpperCase().slice(0, 2);
    const basePayload = {
      email: email,
      zip: zipClean,
      us_state: stateClean,
      source_page: window.location.href,
      article_title: document.title,
      category: category || "General",
      utm_source: attr.utm_source || "",
      utm_medium: attr.utm_medium || "",
      utm_campaign: attr.utm_campaign || "",
      utm_content: attr.utm_content || "",
      first_source: attr.first_source || ""
    };

    if (provider === "apps_script" || endpoint.indexOf("script.google.com") !== -1) {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(basePayload)
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await parseJsonResponse(res);
      if (!data) {
        throw new Error("Invalid non-JSON response from signup webhook");
      }
      if (data.ok === false || data.success === false || data.status === "error") {
        throw new Error(data.message || data.error || "Signup rejected");
      }
      const confirmed = (
        data.ok === true ||
        data.success === true ||
        data.status === "ok" ||
        data.status === "success" ||
        data.result === "success"
      );
      if (!confirmed) {
        throw new Error(data.message || "Signup not confirmed by webhook");
      }
      return;
    }

    if (provider === "formspree" || endpoint.indexOf("formspree.io") !== -1) {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify(basePayload)
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await parseJsonResponse(res);
      if (!data || data.errors || data.ok === false) {
        throw new Error("Formspree error");
      }
      return;
    }

    if (provider === "formsubmit" || endpoint.indexOf("formsubmit.co") !== -1) {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify(Object.assign({}, basePayload, {
          _subject: "New MWN Newsletter Subscriber: " + email,
          _captcha: "false",
          _template: "table"
        }))
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await parseJsonResponse(res);
      if (!(data && (data.success === "true" || data.success === true))) {
        throw new Error((data && data.message) || "Signup not confirmed");
      }
      return;
    }

    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(basePayload)
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await parseJsonResponse(res);
    if (!data || data.ok === false || data.success === false) {
      throw new Error((data && data.message) || "Signup not confirmed");
    }
  }

  function isConfirmedBeehiivSignup(raw) {
    const IGNORE_RE = /(resize|height|width|ready|loaded|load|init|iframe|mount|render|focus|blur|scroll|view|impression|open|close)/i;
    const CONFIRMED_EVENT_RE = /^(beehiiv[:._-]?)?(form_submitted|subscribe_success|subscription_created|submitted|signup_success|sign_up_success|newsletter_subscribed)$/i;
    const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    let obj = null;
    if (typeof raw === "string") {
      const str = raw.trim();
      if (!str) return false;
      if (str[0] === "{" || str[0] === "[") {
        try {
          const parsed = JSON.parse(str);
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
            obj = parsed;
          } else {
            return false;
          }
        } catch (_) {
          if (/https?:\/\//i.test(str) || IGNORE_RE.test(str)) return false;
          return CONFIRMED_EVENT_RE.test(str);
        }
      } else {
        if (/https?:\/\//i.test(str) || IGNORE_RE.test(str)) return false;
        return CONFIRMED_EVENT_RE.test(str);
      }
    } else if (raw && typeof raw === "object" && !Array.isArray(raw)) {
      obj = raw;
    } else {
      return false;
    }

    const evName = String(obj.event || obj.type || obj.action || obj.eventName || obj.name || "").trim();
    if (evName && IGNORE_RE.test(evName)) return false;
    if (obj.success === false || String(obj.status || "").trim().toLowerCase() === "error") return false;
    if (evName && CONFIRMED_EVENT_RE.test(evName)) return true;
    if (!evName && ("height" in obj || "iframeHeight" in obj || "frameHeight" in obj || "width" in obj)) return false;

    const sub = (obj.data && typeof obj.data === "object")
      ? obj.data
      : ((obj.payload && typeof obj.payload === "object") ? obj.payload : null);
    const status = String(obj.status || (sub && sub.status) || "").trim().toLowerCase();
    const okFlag = status === "success" || obj.success === true || (sub && sub.success === true);
    const emailVal = String(obj.email || (sub && sub.email) || "").trim();
    if (okFlag && EMAIL_RE.test(emailVal)) return true;

    return false;
  }

  function bindBeehiivTracking(box, category, placement) {
    if (!box || box.dataset.bhTracked === "1") return;
    box.dataset.bhTracked = "1";
    window.addEventListener("message", function (ev) {
      if (!ev || !ev.origin || !/^https:\/\/([a-z0-9-]+\.)?beehiiv\.com$/i.test(ev.origin)) return;
      if (window.__mwnNlSignupTracked) return;
      if (!isConfirmedBeehiivSignup(ev.data)) return;
      window.__mwnNlSignupTracked = true;
      try { localStorage.setItem("mwn_newsletter_subscribed", "beehiiv"); } catch (_) {}
      const attr = getAttributionData();
      if (typeof window.gtag === "function") {
        window.gtag("event", "newsletter_signup", {
          page_path: window.location.pathname || "/",
          category: category || "General",
          placement: placement || "article_bottom",
          origin_source: attr.utm_source || "(direct)",
          us_state: attr.us_state || "",
          provider: "beehiiv"
        });
      }
      if (window.goatcounter && typeof window.goatcounter.count === "function") {
        window.goatcounter.count({ path: "event/newsletter-signup", title: "Newsletter Signup", event: true });
      }
    });
  }

  function buildWidget(cfg) {
    const box = document.createElement("section");
    box.className = "mwn-nl-box";
    box.id = "mwn-newsletter-box";

    const category = getArticleCategory();
    const gridMode = isGridArticle();
    const headline = gridMode
      ? (cfg.grid_headline || DEFAULT_CFG.grid_headline)
      : (cfg.headline || DEFAULT_CFG.headline);
    const subline = gridMode
      ? "Free 72-hour storm alerts, grid risks &amp; U.S. morning briefing. Zero spam."
      : "3-minute daily economy &amp; grid alerts. Zero spam.";

    function renderCollapsed() {
      box.className = "mwn-nl-box mwn-nl-subscribed";
      box.innerHTML = '<div class="mwn-nl-subscribed-bar">✓ Subscribed to the 7:00 AM U.S. Briefing</div>';
    }

    const already = localStorage.getItem("mwn_newsletter_subscribed");
    if (already) {
      renderCollapsed();
      return box;
    }

    const beehiivFormId = String(cfg.beehiiv_form_id || "").trim();
    const beehiivLoader = String(cfg.beehiiv_loader_src || DEFAULT_CFG.beehiiv_loader_src).trim();
    if (beehiivFormId && /^[a-z0-9-]+$/i.test(beehiivFormId) && /^https:\/\/subscribe-forms\.beehiiv\.com\//i.test(beehiivLoader)) {
      box.style.padding = "10px 12px";
      const s = document.createElement("script");
      s.async = true;
      s.src = beehiivLoader;
      s.setAttribute("data-beehiiv-form", beehiivFormId);
      box.appendChild(s);
      loadBeehiivAttribution(String(cfg.beehiiv_attribution_src || DEFAULT_CFG.beehiiv_attribution_src).trim());
      bindBeehiivTracking(box, category, gridMode ? "in_article_contextual" : "article_bottom");
      return box;
    }

    const beehiivUrl = String(cfg.beehiiv_embed_url || "").trim();
    if (beehiivUrl && /^https:\/\/embeds\.beehiiv\.com\//i.test(beehiivUrl)) {
      box.innerHTML = `
        <h3>${escHtml(headline)}</h3>
        <p>${subline}</p>
        <iframe class="mwn-nl-beehiiv-frame" src="${escHtml(beehiivUrl)}" title="Meridian World News Briefing Signup" loading="lazy"></iframe>
      `;
      return box;
    }

    const showZip = gridMode || window.location.pathname.toLowerCase().indexOf("alerts") !== -1;
    box.innerHTML = `
      <h3>${escHtml(headline)}</h3>
      <p>${subline}</p>
      <form class="mwn-nl-form" id="mwn-nl-form">
        <input type="email" id="mwn-nl-email" name="email" placeholder="Your email address" required autocomplete="email" />
        ${showZip ? '<input type="text" id="mwn-nl-zip" class="mwn-nl-zip" name="zip" inputmode="numeric" maxlength="5" placeholder="ZIP (opt.)" aria-label="U.S. ZIP code (optional)" />' : ""}
        <button type="submit" id="mwn-nl-btn">Subscribe</button>
      </form>
      <div class="mwn-nl-msg" id="mwn-nl-msg"></div>
    `;

    const form = box.querySelector("#mwn-nl-form");
    const emailEl = box.querySelector("#mwn-nl-email");
    const zipEl = box.querySelector("#mwn-nl-zip");
    const btnEl = box.querySelector("#mwn-nl-btn");
    const msgEl = box.querySelector("#mwn-nl-msg");

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      const email = (emailEl.value || "").trim();
      const zip = zipEl ? (zipEl.value || "").replace(/\D+/g, "").slice(0, 5) : "";
      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        msgEl.className = "mwn-nl-msg err";
        msgEl.textContent = "Please enter a valid email address.";
        return;
      }
      if (zip && zip.length !== 5) {
        msgEl.className = "mwn-nl-msg err";
        msgEl.textContent = "Please enter a 5-digit U.S. ZIP code or leave it blank.";
        return;
      }
      btnEl.disabled = true;
      btnEl.textContent = "Subscribing...";
      msgEl.className = "mwn-nl-msg";
      msgEl.textContent = "";

      try {
        await submitEmail(cfg, email, category, { zip: zip });
        localStorage.setItem("mwn_newsletter_subscribed", email);
        if (zip) {
          try { localStorage.setItem("mwn_alerts_zip", zip); } catch (_) {}
        }
        const attr = getAttributionData();
        if (typeof window.gtag === "function") {
          window.gtag("event", "newsletter_signup", {
            page_path: window.location.pathname || "/",
            category: category || "General",
            placement: gridMode ? "in_article_contextual" : "article_bottom",
            origin_source: attr.utm_source || "(direct)",
            us_state: attr.us_state || "",
            has_zip: Boolean(zip)
          });
        }
        if (window.goatcounter && typeof window.goatcounter.count === "function") {
          window.goatcounter.count({ path: "event/newsletter-signup", title: "Newsletter Signup", event: true });
        }
        renderCollapsed();
        return;
      } catch (err) {
        msgEl.className = "mwn-nl-msg err";
        msgEl.textContent = "Could not complete signup right now. Please try again in a moment.";
      } finally {
        btnEl.disabled = false;
        btnEl.textContent = "Subscribe";
      }
    });

    return box;
  }

  async function init() {
    const existingBox = document.getElementById("mwn-newsletter-box");
    if (existingBox) {
      const cat = existingBox.getAttribute("data-nl-category") || getArticleCategory();
      const placement = existingBox.getAttribute("data-nl-placement") || "article_bottom";
      try {
        if (localStorage.getItem("mwn_newsletter_subscribed")) {
          existingBox.className = "mwn-nl-box mwn-nl-subscribed";
          existingBox.innerHTML = '<div class="mwn-nl-subscribed-bar">✓ Subscribed to the 7:00 AM U.S. Briefing</div>';
          return;
        }
      } catch (_) {}
      bindBeehiivTracking(existingBox, cat, placement);
      return;
    }
    let cfg = DEFAULT_CFG;
    try {
      const r = await fetch("/data/newsletter_config.json", { cache: "no-cache" });
      if (r.ok) cfg = Object.assign({}, DEFAULT_CFG, await r.json());
    } catch (_) {}
    if (!cfg.enabled || (!cfg.endpoint && !cfg.beehiiv_embed_url && !cfg.beehiiv_form_id)) return;

    injectStyles();
    const widget = buildWidget(cfg);

    const isSpaHome = !!document.getElementById("home-view");
    if (!isSpaHome) {
      if (isGridArticle()) {
        const artBody = document.querySelector(".article-main .art-body");
        const paras = artBody ? artBody.querySelectorAll("p") : null;
        if (paras && paras.length) {
          const anchor = paras[Math.min(3, paras.length - 1)];
          anchor.insertAdjacentElement("afterend", widget);
          return;
        }
      }
      const pwaBanner = document.querySelector(".article-main .mwn-pwa-banner");
      if (pwaBanner && pwaBanner.parentNode) {
        pwaBanner.parentNode.insertBefore(widget, pwaBanner.nextSibling);
        return;
      }
      const attrBox = document.querySelector(".article-main .source-attribution-box");
      if (attrBox && attrBox.parentNode) {
        attrBox.parentNode.insertBefore(widget, attrBox.nextSibling);
        return;
      }
    }

    const footer = document.querySelector("footer.bbc-footer");
    if (footer && footer.parentNode) {
      const wrap = document.createElement("div");
      wrap.className = "mwn-nl-home-wrap";
      wrap.appendChild(widget);
      footer.parentNode.insertBefore(wrap, footer);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
