/* MWN Automatic Email / Newsletter Capture Widget (Static GitHub Pages + AJAX) */
(function () {
  const DEFAULT_CFG = {
    enabled: true,
    provider: "formsubmit",
    endpoint: "https://formsubmit.co/ajax/contact@mwnwire.live",
    headline: "Get the 7:00 AM U.S. Morning & Grid Alert Briefing",
    subtext: "Free 3-minute daily briefing on U.S. economy, severe weather, power grid risks, and major tech shifts. Zero spam.",
    cta_text: "Subscribe Free"
  };

  function injectStyles() {
    if (document.getElementById("mwn-nl-style")) return;
    const style = document.createElement("style");
    style.id = "mwn-nl-style";
    style.textContent = `
      .mwn-nl-box {
        margin: 28px 0;
        padding: 24px 26px;
        background: #0B1324;
        color: #F8FAFC;
        border-left: 5px solid #C8102E;
        border-radius: 6px;
        font-family: Inter, system-ui, -apple-system, sans-serif;
        box-shadow: 0 6px 20px rgba(11, 19, 36, 0.14);
      }
      .mwn-nl-kicker {
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        color: #FDE047;
        margin-bottom: 6px;
      }
      .mwn-nl-box h3 {
        margin: 0 0 8px 0;
        font-family: Newsreader, Georgia, serif;
        font-size: 22px;
        line-height: 1.25;
        color: #FFFFFF;
      }
      .mwn-nl-box p {
        margin: 0 0 16px 0;
        font-size: 14px;
        line-height: 1.5;
        color: #CBD5E1;
      }
      .mwn-nl-form {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
      }
      .mwn-nl-form input[type="email"] {
        flex: 1 1 240px;
        padding: 12px 14px;
        border: 1px solid #334155;
        border-radius: 4px;
        background: #111C33;
        color: #FFFFFF;
        font-size: 14px;
        outline: none;
      }
      .mwn-nl-form input[type="email"]:focus {
        border-color: #FDE047;
      }
      .mwn-nl-form button {
        padding: 12px 20px;
        border: none;
        border-radius: 4px;
        background: #C8102E;
        color: #FFFFFF;
        font-size: 14px;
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
        min-height: 18px;
      }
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

  function buildWidget(cfg) {
    const box = document.createElement("section");
    box.className = "mwn-nl-box";
    box.id = "mwn-newsletter-box";

    const already = localStorage.getItem("mwn_newsletter_subscribed");
    box.innerHTML = `
      <div class="mwn-nl-kicker">MERIDIAN WIRE · FREE U.S. BRIEFING</div>
      <h3>${cfg.headline}</h3>
      <p>${cfg.subtext}</p>
      <form class="mwn-nl-form" id="mwn-nl-form">
        <input type="email" id="mwn-nl-email" name="email" placeholder="Enter your email address..." required autocomplete="email" />
        <button type="submit" id="mwn-nl-btn">${cfg.cta_text}</button>
      </form>
      <div class="mwn-nl-msg ${already ? "ok" : ""}" id="mwn-nl-msg">${already ? "You're subscribed to the MWN Daily Briefing." : ""}</div>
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
        const res = await fetch(cfg.endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json", "Accept": "application/json" },
          body: JSON.stringify({
            email: email,
            source_page: window.location.href,
            article_title: document.title,
            _subject: "New MWN Newsletter Subscriber: " + email,
            _captcha: "false",
            _template: "table"
          })
        });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const data = await res.json().catch(() => ({}));
        if (!(data && (data.success === "true" || data.success === true))) {
          throw new Error((data && data.message) || "Signup not confirmed");
        }
        localStorage.setItem("mwn_newsletter_subscribed", email);
        emailEl.value = "";
        msgEl.className = "mwn-nl-msg ok";
        msgEl.textContent = "Confirmed! Welcome to the MWN 7:00 AM U.S. Briefing.";
        if (window.goatcounter && typeof window.goatcounter.count === "function") {
          window.goatcounter.count({ path: "event/newsletter-signup", title: "Newsletter Signup", event: true });
        }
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
