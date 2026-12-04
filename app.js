let allArticles = [];
let editorials = [];
let gearData = { disclosure: "", items: [] };
let activeCategory = "All";
let searchQuery = "";

const NOTICES = {
  about: {
    title: "About The Meridian Wire",
    body: "The Meridian Wire is an independent U.S. & global news briefing index featuring automated RSS headlines, original editorial commentary on breaking developments, and practical preparedness gear guides."
  },
  privacy: {
    title: "Privacy Policy",
    body: "This static site does not require accounts or collect personal browsing profiles. Reader comments entered locally are stored only in your browser unless connected to a hosted discussion provider."
  },
  ftc: {
    title: "FTC & Affiliate Disclosure",
    body: "In accordance with U.S. Federal Trade Commission (FTC) guidelines, some product links in our Preparedness & Gear Desk may be affiliate or store links that earn a commission at no extra cost to readers."
  },
  dmca: {
    title: "DMCA & Publisher Attribution",
    body: "We never copy full news articles. News wire listings display only public RSS titles, brief metadata excerpts (under 180 characters), and direct outbound attribution links to original publishers."
  }
};

function showNotice(key) {
  const n = NOTICES[key];
  if (!n) return;
  document.getElementById("dialog-title").textContent = n.title;
  document.getElementById("dialog-body").textContent = n.body;
  document.getElementById("info-dialog").showModal();
}

function escapeHtml(str) {
  return (str || "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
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
  document.querySelectorAll("#category-tabs .tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.cat === "Gear");
  });
  activeCategory = "Gear";
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderEditorials() {
  const grid = document.getElementById("editorial-grid");
  grid.innerHTML = editorials.map((ed) => {
    const comments = getComments(ed.id);
    const commentHtml = comments.length
      ? `<ul class="comment-list">${comments.map((c) => `<li><strong>Reader</strong> (${escapeHtml(c.at)}): ${escapeHtml(c.text)}</li>`).join("")}</ul>`
      : `<div style="font-size:12px;color:#777;margin-top:6px;">Be the first to weigh in on this briefing.</div>`;
    return `
      <article class="editorial-card">
        <span class="kicker" style="color:var(--olive);">${escapeHtml(ed.tag)}</span>
        <h3>${escapeHtml(ed.title)}</h3>
        <p>${escapeHtml(ed.body)}</p>
        <div class="story-meta"><span>${escapeHtml(ed.date)} · ${escapeHtml(ed.read_time)}</span><span>Original Commentary</span></div>
        <div class="comment-box">
          <form class="comment-form" onsubmit="postComment(event, '${escapeHtml(ed.id)}')">
            <input type="text" placeholder="Add your take on this story…" maxlength="240" required />
            <button type="submit">Post</button>
          </form>
          ${commentHtml}
        </div>
      </article>
    `;
  }).join("");
}

function renderGear() {
  document.getElementById("gear-disclosure").textContent = gearData.disclosure || "";
  const ggrid = document.getElementById("gear-grid");
  ggrid.innerHTML = (gearData.items || []).map((g) => `
    <article class="gear-card">
      <div>
        <span class="kicker" style="color:var(--olive);">${escapeHtml(g.badge)}</span>
        <h3>${escapeHtml(g.name)}</h3>
        <p style="font-size:14px;color:#404040;">${escapeHtml(g.use_case)}</p>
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
  document.getElementById("editorial-section").style.display = (activeCategory === "All" || isGear) ? "block" : "none";
  document.getElementById("hero-slot").style.display = isGear ? "none" : "block";
  document.getElementById("news-section").style.display = isGear ? "none" : "block";

  if (isGear) return;

  const filtered = allArticles.filter((a) => {
    const catOk = activeCategory === "All" || a.category === activeCategory;
    const q = searchQuery.toLowerCase();
    const qOk = !q || a.title.toLowerCase().includes(q) || (a.summary || "").toLowerCase().includes(q) || a.source.toLowerCase().includes(q);
    return catOk && qOk;
  });

  const heroSlot = document.getElementById("hero-slot");
  const grid = document.getElementById("news-grid");
  document.getElementById("grid-heading").textContent = activeCategory === "All" ? "Latest Briefings Across All Desks" : `${activeCategory} Desk`;

  if (!filtered.length) {
    heroSlot.innerHTML = `<div class="hero-card"><p>No matching headlines found.</p></div>`;
    grid.innerHTML = "";
    return;
  }

  const [lead, ...rest] = filtered;
  heroSlot.innerHTML = `
    <article class="hero-card">
      <span class="kicker">${escapeHtml(lead.category)} · LEAD STORY</span>
      <h2><a href="${escapeHtml(lead.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(lead.title)}</a></h2>
      <p class="hero-summary">${escapeHtml(lead.summary)}</p>
      <div class="story-meta">
        <span><strong>${escapeHtml(lead.source)}</strong> · ${timeAgo(lead.published_at)}</span>
        <a class="source-link" href="${escapeHtml(lead.url)}" target="_blank" rel="noopener noreferrer">Read full story at ${escapeHtml(lead.source)} ↗</a>
      </div>
    </article>
  `;

  grid.innerHTML = rest.slice(0, 20).map((a) => `
    <article class="story-card">
      <div>
        <span class="kicker">${escapeHtml(a.category)}</span>
        <h3><a href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(a.title)}</a></h3>
        <p>${escapeHtml(a.summary)}</p>
      </div>
      <div class="story-meta">
        <span>${escapeHtml(a.source)} · ${timeAgo(a.published_at)}</span>
        <a class="source-link" href="${escapeHtml(a.url)}" target="_blank" rel="noopener noreferrer">Full article ↗</a>
      </div>
    </article>
  `).join("");
}

function renderWire() {
  const wire = document.getElementById("wire-list");
  wire.innerHTML = allArticles.slice(0, 14).map((a) => `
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

  document.getElementById("last-updated").textContent = "Last synced: " + new Date(newsData.updated_at).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
  renderEditorials();
  renderGear();
  render();
  renderWire();
}

init();
