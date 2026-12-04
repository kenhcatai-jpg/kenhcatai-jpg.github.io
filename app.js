let allArticles = [];
let editorials = [];
let gearData = { disclosure: "", items: [] };
let activeCategory = "All";
let searchQuery = "";

const NOTICES = {
  about: { title: "About The Meridian Wire", body: "The Meridian Wire is a visual U.S. & global news briefing magazine combining live official RSS headlines with original preparedness commentary and utility gear guides." },
  privacy: { title: "Privacy Policy", body: "This static website does not require user logins or collect personal tracking profiles." },
  ftc: { title: "FTC & Affiliate Disclosure", body: "Per U.S. FTC guidelines, product links in our Preparedness & Gear Desk may be store or affiliate links earning a commission at no extra cost to readers." },
  dmca: { title: "DMCA & Publisher Attribution", body: "No full articles are reproduced. Every wire item displays only official public RSS metadata (title, thumbnail, brief excerpt) with a direct outbound link to the original publisher." }
};

function showNotice(key) {
  const n = NOTICES[key];
  if (!n) return;
  document.getElementById("dialog-title").textContent = n.title;
  document.getElementById("dialog-body").textContent = n.body;
  document.getElementById("info-dialog").showModal();
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function timeAgo(iso) {
  const diffMin = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  if (diffMin < 60) return `${diffMin}m ago`;
  const hrs = Math.floor(diffMin / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function getComments(id) {
  try { return JSON.parse(localStorage.getItem("mw_comments_" + id) || "[]"); }
  catch { return []; }
}

function postComment(e, id) {
  e.preventDefault();
  const input = e.target.querySelector("input");
  const text = input.value.trim();
  if (!text) return;
  const list = getComments(id);
  list.unshift({ text, at: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }) });
  localStorage.setItem("mw_comments_" + id, JSON.stringify(list.slice(0, 15)));
  input.value = "";
  renderEditorials();
}

function openGearTab() {
  document.querySelectorAll("#category-tabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.cat === "Gear"));
  activeCategory = "Gear";
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function imgTag(src, alt, fallback = "assets/editorial-grid.jpg") {
  const safeSrc = escapeHtml(src || fallback);
  return `<img src="${safeSrc}" alt="${escapeHtml(alt)}" loading="lazy" onerror="this.onerror=null;this.src='${fallback}';" />`;
}

function renderTicker() {
  const el = document.getElementById("breaking-ticker");
  el.innerHTML = allArticles.slice(0, 12).map((a) =>
    `<a href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer"><strong>[${escapeHtml(a.source)}]</strong> ${escapeHtml(a.title)}</a>`
  ).join("");
}

function renderEditorials() {
  const grid = document.getElementById("editorial-grid");
  grid.innerHTML = editorials.map((ed) => {
    const comments = getComments(ed.id);
    const commentHtml = comments.length
      ? `<ul class="comment-list">${comments.map((c) => `<li><strong>Reader</strong> (${escapeHtml(c.at)}): ${escapeHtml(c.text)}</li>`).join("")}</ul>`
      : `<div style="font-size:12px;color:#94a3b8;margin-top:8px;">Be the first to share your take on this briefing.</div>`;
    return `
      <article class="editorial-card">
        <img src="${escapeHtml(ed.image)}" alt="${escapeHtml(ed.title)}" loading="lazy" />
        <div class="editorial-body">
          <span class="kicker-light">${escapeHtml(ed.tag)}</span>
          <h3>${escapeHtml(ed.title)}</h3>
          <p>${escapeHtml(ed.body)}</p>
          <div style="font-size:12px;color:#94a3b8;margin-bottom:12px;">${escapeHtml(ed.date)} · ${escapeHtml(ed.read_time)}</div>
          <div class="comment-box">
            <form class="comment-form" onsubmit="postComment(event, '${escapeHtml(ed.id)}')">
              <input type="text" placeholder="Add your opinion on this story…" maxlength="240" required />
              <button type="submit">Post</button>
            </form>
            ${commentHtml}
          </div>
        </div>
      </article>
    `;
  }).join("");
}

function renderGear() {
  document.getElementById("gear-disclosure").textContent = gearData.disclosure || "";
  document.getElementById("gear-grid").innerHTML = (gearData.items || []).map((g) => `
    <article class="gear-card">
      <div>
        <span class="badge-olive">${escapeHtml(g.badge)}</span>
        <h3>${escapeHtml(g.name)}</h3>
        <div class="gear-rating">★★★★★ ${escapeHtml(g.rating)}</div>
        <p style="font-size:14px;color:#404040;margin:0 0 14px;">${escapeHtml(g.use_case)}</p>
      </div>
      <div>
        <div class="gear-price">Est. U.S. Price: ${escapeHtml(g.price_range)}</div>
        <a class="gear-cta" href="${escapeHtml(g.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(g.cta_label)}</a>
      </div>
    </article>
  `).join("");
}

function render() {
  const isGear = activeCategory === "Gear";
  document.getElementById("gear-section").style.display = isGear ? "block" : "none";
  document.getElementById("hero-band").style.display = isGear ? "none" : "grid";
  document.getElementById("news-layout").style.display = isGear ? "none" : "grid";
  if (isGear) return;

  const filtered = allArticles.filter((a) => {
    const catOk = activeCategory === "All" || a.category === activeCategory;
    const q = searchQuery.toLowerCase();
    const qOk = !q || a.title.toLowerCase().includes(q) || (a.summary || "").toLowerCase().includes(q) || a.source.toLowerCase().includes(q);
    return catOk && qOk;
  });

  const heroBand = document.getElementById("hero-band");
  const grid = document.getElementById("news-grid");
  document.getElementById("grid-heading").textContent = activeCategory === "All" ? "Top Stories Across America & The World" : `${activeCategory} Desk`;

  if (!filtered.length) {
    heroBand.innerHTML = `<div style="padding:24px;background:#fff;border-radius:8px;">No matching stories found.</div>`;
    grid.innerHTML = "";
    return;
  }

  const lead = filtered[0];
  const sideTwo = filtered.slice(1, 3);
  const gridItems = filtered.slice(3, 21);

  heroBand.innerHTML = `
    <article class="hero-lead">
      ${imgTag(lead.image, lead.title)}
      <div class="hero-overlay">
        <span class="pill-red">${escapeHtml(lead.category)} · TOP STORY</span>
        <h2><a href="${escapeHtml(lead.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(lead.title)}</a></h2>
        <p>${escapeHtml(lead.summary)}</p>
        <div class="hero-meta">
          <span><strong>${escapeHtml(lead.source)}</strong> · ${timeAgo(lead.published_at)}</span>
          <a href="${escapeHtml(lead.url)}" target="_blank" rel="noopener noreferrer">Read full story at ${escapeHtml(lead.source)} ↗</a>
        </div>
      </div>
    </article>
    <div class="hero-side">
      ${sideTwo.map((s) => `
        <article class="side-feature">
          ${imgTag(s.image, s.title)}
          <div class="side-feature-body">
            <div>
              <span style="font-size:10.5px;font-weight:700;color:var(--red);text-transform:uppercase;letter-spacing:0.06em;">${escapeHtml(s.category)}</span>
              <h3><a href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)}</a></h3>
              <p>${escapeHtml(s.summary)}</p>
            </div>
            <div class="story-meta">
              <span>${escapeHtml(s.source)} · ${timeAgo(s.published_at)}</span>
              <a class="source-link" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">Read ↗</a>
            </div>
          </div>
        </article>
      `).join("")}
    </div>
  `;

  grid.innerHTML = gridItems.map((a) => `
    <article class="story-card">
      <div class="card-thumb">
        <a href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">${imgTag(a.image, a.title)}</a>
        <span class="cat-tag">${escapeHtml(a.category)}</span>
      </div>
      <div class="card-body">
        <div>
          <h3><a href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(a.title)}</a></h3>
          <p>${escapeHtml(a.summary)}</p>
        </div>
        <div class="story-meta">
          <span>${escapeHtml(a.source)} · ${timeAgo(a.published_at)}</span>
          <a class="source-link" href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">Full story ↗</a>
        </div>
      </div>
    </article>
  `).join("");
}

function renderWire() {
  document.getElementById("wire-list").innerHTML = allArticles.slice(0, 12).map((a) => `
    <li class="wire-item">
      <a href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(a.title)}</a>
      <div class="wire-meta">${escapeHtml(a.source)} · ${escapeHtml(a.category)} · ${timeAgo(a.published_at)}</div>
    </li>
  `).join("");
}

async function init() {
  document.getElementById("today-date").textContent = new Date().toLocaleDateString("en-US", {
    weekday: "long", year: "numeric", month: "long", day: "numeric"
  });
  document.querySelectorAll("#category-tabs .tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#category-tabs .tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeCategory = btn.dataset.cat;
      render();
    });
  });
  document.getElementById("search-input").addEventListener("input", (e) => {
    searchQuery = e.target.value.trim();
    render();
  });

  const v = Date.now();
  const [newsRes, edRes, gearRes] = await Promise.all([
    fetch("data/news.json?v=" + v),
    fetch("data/editorials.json?v=" + v),
    fetch("data/gear.json?v=" + v),
  ]);
  const newsData = await newsRes.json();
  allArticles = newsData.articles || [];
  editorials = (await edRes.json()).briefings || [];
  gearData = await gearRes.json();

  document.getElementById("last-updated").textContent = "Synced " + new Date(newsData.updated_at).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
  renderTicker();
  renderEditorials();
  renderGear();
  render();
  renderWire();
}
init();
