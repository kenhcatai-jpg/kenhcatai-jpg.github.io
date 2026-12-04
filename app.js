let allArticles = [];
let activeCategory = "All";
let searchQuery = "";

const NOTICES = {
  about: {
    title: "About The Meridian Wire",
    body: "The Meridian Wire is an automated U.S. & global news briefing index. It aggregates official public RSS headlines and brief excerpts from major publishers, always linking directly to the original reporting."
  },
  privacy: {
    title: "Privacy Policy",
    body: "This static website does not collect personal data, require logins, or store tracking cookies by default. External publisher links are governed by each publisher's own privacy policy."
  },
  dmca: {
    title: "DMCA & Publisher Attribution",
    body: "We strictly respect publisher copyright: no full articles are reproduced. Only public RSS titles, short metadata excerpts, and direct outbound attribution links are shown. Publishers requesting removal from our RSS index may open an issue on the repository for immediate exclusion."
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

function render() {
  const filtered = allArticles.filter((a) => {
    const catOk = activeCategory === "All" || a.category === activeCategory;
    const q = searchQuery.toLowerCase();
    const qOk = !q || a.title.toLowerCase().includes(q) || (a.summary || "").toLowerCase().includes(q) || a.source.toLowerCase().includes(q);
    return catOk && qOk;
  });

  const heroSlot = document.getElementById("hero-slot");
  const grid = document.getElementById("news-grid");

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

  grid.innerHTML = rest.slice(0, 18).map((a) => `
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
  wire.innerHTML = allArticles.slice(0, 12).map((a) => `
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

  try {
    const res = await fetch("data/news.json?v=" + Date.now());
    const data = await res.json();
    allArticles = data.articles || [];
    document.getElementById("last-updated").textContent = "Last synced: " + new Date(data.updated_at).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
    render();
    renderWire();
  } catch (err) {
    document.getElementById("hero-slot").innerHTML = `<div class="hero-card"><p>Unable to load news wire. Please refresh.</p></div>`;
  }
}

init();
