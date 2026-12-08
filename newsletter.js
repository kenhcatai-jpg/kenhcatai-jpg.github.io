/* MWN Automatic Email / Newsletter Capture Widget (Static GitHub Pages + AJAX) */
(function () {
  const DEFAULT_CFG = {
    enabled: true,
    provider: "formsubmit",
    endpoint: "https://formsubmit.co/ajax/contact@mwnwire.live",
    headline: "Get the 7:00 AM U.S. Morning Briefing",
    grid_headline: "Get the 7:00 AM U.S. Morning & Grid Alert Briefing",
    subtext: "Free 3-minute daily briefing on U.S. economy, severe weather, power grid risks, and major tech shifts. Zero spam — unsubscribe anytime.",
    cta_text: "Subscribe Free"
  };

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
    return cat === "earth" || cat === "readiness";
  }

  function injectStyles() {
    if (document.getElementById("mwn-nl-style")) return;
    const style = document.createElement("style");
    style.id = "mwn-nl-style";
    style.textContent = `
      .mwn-nl-box {
        margin: 20px 0;
        padding: 16px 20px;
        background: #0f172a;
        color: #F8FAFC;
        border-left: 4px solid #C8102E;
        border-radius: 6px;
        font-family: Inter, system-ui, -apple-system, sans-serif;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.14);
      }
      .mwn-nl-box.mwn-nl-subscribed {
        padding: 10px 16px;
        margin: 16px 0;
        border-left: 4px solid #16a34a;
        box-shadow: none;
      }
      .mwn-nl-subscribed-bar {
        font-size: 13px;
        font-weight: 600;
        color: #86efac;
        line-height: 1.35;
      }
      .mwn-nl-kicker {
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: #FDE047;
        margin-bottom: 4px;
      }
      .mwn-nl-box h3 {
        margin: 0 0 4px 0;
        font-family: Newsreader, Georgia, serif;
        font-size: 18px;
        line-height: 1.25;
        color: #FFFFFF;
      }
      .mwn-nl-box p {
        margin: 0 0 12px 0;
        font-size: 13px;
        line-height: 1.4;
        color: #CBD5E1;
      }
      .mwn-nl-form {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }
      .mwn-nl-form input[type="email"] {
        flex: 1 1 200px;
        padding: 9px 12px;
        border: 1px solid #CBD5E1;
        border-radius: 4px;
        background: #FFFFFF;
        color: #0F172A;
        font-size: 13.5px;
        outline: none;
      }
      .mwn-nl-form input[type="email"]::placeholder {
        color: #64748B;
        opacity: 1;
      }
      .mwn-nl-form input[type="email"]:focus {
        border-color: #FDE047;
        box-shadow: 0 0 0 2px rgba(253, 224, 71, 0.25);
      }
      .mwn-nl-form button {
        padding: 9px 16px;
        border: none;
        border-radius: 4px;
        background: #C8102E;
        color: #FFFFFF;
        font-size: 13.5px;
        font-weight: 700;
        cursor: pointer;
        transition: background 0.15s ease;
      }
      .mwn-nl-form button:hover {
        background: #A60D26;
      }
      .mwn-nl-form button:disabled {
        opacity: 0.65;
        cursor: wait;
      }
      .mwn-nl-msg {
        margin-top: 10px;
        font-size: 13px;
        font-weight: 600;
        line-height: 1.4;
      }
      .mwn-nl-msg:empty { display: none; }
      .mwn-nl-msg.ok { color: #4ADE80; }
      .mwn-nl-msg.err { color: #FCA5A5; }
      .mwn-nl-home-wrap {
        max-width: 1200px;
        margin: 24px auto 0 auto;
        padding: 0 16px;
      }
    `;
    document.head.appendChild(style);
  }

  async function submitEmail(cfg, email, category) {
    const provider = (cfg.provider || "").toLowerCase();
    const endpoint = cfg.endpoint || "";
    const basePayload = {
      email: email,
      source_page: window.location.href,
      article_title: document.title,
      category: category || "General"
    };

    if (provider === "apps_script" || endpoint.indexOf("script.google.com") !== -1) {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(basePayload)
      });
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json().catch(() => ({}));
      if (data && (data.ok === false || data.success === false)) {
        throw new Error(data.message || "Signup rejected");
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
      const data = await res.json().catch(() => ({}));
      if (data && (data.errors || data.ok === false)) {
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
      const data = await res.json().catch(() => ({}));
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
    const data = await res.json().catch(() => ({}));
    if (data && (data.ok === false || data.success === false)) {
      throw new Error(data.message || "Signup not confirmed");
    }
  }

  function buildWidget(cfg) {
    const box = document.createElement("section");
    box.className = "mwn-nl-box";
    box.id = "mwn-newsletter-box";

    const category = getArticleCategory();
    const headline = isGridArticle()
      ? (cfg.grid_headline || DEFAULT_CFG.grid_headline)
      : (cfg.headline || DEFAULT_CFG.headline);

    function renderCollapsed() {
      box.className = "mwn-nl-box mwn-nl-subscribed";
      box.innerHTML = '<div class="mwn-nl-subscribed-bar">✓ You\'re subscribed to the 7:00 AM U.S. Briefing</div>';
    }

    const already = localStorage.getItem("mwn_newsletter_subscribed");
    if (already) {
      renderCollapsed();
      return box;
    }

    const compactSubtext = "Free 3-minute U.S. economy, weather & grid briefing — zero spam.";
    box.innerHTML = `
      <div class="mwn-nl-kicker">MERIDIAN WIRE · FREE U.S. BRIEFING</div>
      <h3>${headline}</h3>
      <p>${compactSubtext}</p>
      <form class="mwn-nl-form" id="mwn-nl-form">
        <input type="email" id="mwn-nl-email" name="email" placeholder="Enter your email address..." required autocomplete="email" />
        <button type="submit" id="mwn-nl-btn">${cfg.cta_text}</button>
      </form>
      <div class="mwn-nl-msg" id="mwn-nl-msg"></div>
    `;

    const form = box.querySelector("#mwn-nl-form");
    const emailEl = box.querySelector("#mwn-nl-email");
    const btnEl = box.querySelector("#mwn-nl-btn");
    const msgEl = box.querySelector("#mwn-nl-msg");

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      const email = (emailEl.value || "").trim();
      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        msgEl.className = "mwn-nl-msg err";
        msgEl.textContent = "Please enter a valid email address.";
        return;
      }
      btnEl.disabled = true;
      btnEl.textContent = "Subscribing...";
      msgEl.className = "mwn-nl-msg";
      msgEl.textContent = "";

      try {
        await submitEmail(cfg, email, category);
        localStorage.setItem("mwn_newsletter_subscribed", email);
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
        btnEl.textContent = cfg.cta_text;
      }
    });

    return box;
  }

  async function init() {
    if (document.getElementById("mwn-newsletter-box")) return;
    let cfg = DEFAULT_CFG;
    try {
      const r = await fetch("/data/newsletter_config.json", { cache: "no-cache" });
      if (r.ok) cfg = Object.assign({}, DEFAULT_CFG, await r.json());
    } catch (_) {}
    if (!cfg.enabled || !cfg.endpoint) return;

    injectStyles();
    const widget = buildWidget(cfg);

    const isSpaHome = !!document.getElementById("home-view");
    if (!isSpaHome) {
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
