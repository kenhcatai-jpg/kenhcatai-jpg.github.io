let allArticles = [];
let activeCategory = "Home";
let currentDiscussKey = "";

function esc(s) {
  return (s || "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function timeAgo(iso) {
  const mins = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} mins ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hrs ago`;
  return `${Math.floor(hrs / 24)} days ago`;
}

function getComments(key) {
  try { return JSON.parse(localStorage.getItem("mwn_c_" + key) || "[]"); }
  catch { return []; }
}

function openDiscuss(idx) {
  const a = allArticles[idx];
  if (!a) return;
  currentDiscussKey = btoa(unescape(encodeURIComponent(a.url))).slice(0, 32);
  document.getElementById("d-source").textContent = `${a.category} · ${a.source}`;
  document.getElementById("d-title").textContent = a.title;
  document.getElementById("d-summary").textContent = a.summary || "";
  document.getElementById("d-link").href = a.url;
  renderDiscussList();
  document.getElementById("discuss-dialog").showModal();
}

function renderDiscussList() {
  const list = getComments(currentDiscussKey);
  const ul = document.getElementById("d-list");
  ul.innerHTML = list.length
    ? list.map((c) => `<li><strong>Reader</strong> (${esc(c.at)}): ${esc(c.text)}</li>`).join("")
    : `<li style="color:#777;">No comments yet. Start the discussion on this story.</li>`;
}

document.getElementById("d-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const inp = document.getElementById("d-input");
  const text = inp.value.trim();
  if (!text) return;
  const list = getComments(currentDiscussKey);
  list.unshift({ text, at: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }) });
  localStorage.setItem("mwn_c_" + currentDiscussKey, JSON.stringify(list.slice(0, 20)));
  inp.value = "";
  renderDiscussList();
});

function cardHtml(a, idx, showSummary = true) {
  const imgBlock = a.image
    ? `<div class="card-img-wrap"><a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer"><img src="${esc(a.image)}" alt="${esc(a.title)}" loading="lazy" onerror="this.parentElement.parentElement.style.display='none'" /></a></div>`
    : "";
  return `
    <article class="card">
      ${imgBlock}
      <h3><a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${esc(a.title)}</a></h3>
      ${showSummary && a.summary ? `<p>${esc(a.summary)}</p>` : ""}
      <div class="meta-row">
        <span>${timeAgo(a.published_at)}</span>
        <span class="meta-sep">|</span>
        <span class="meta-cat">${esc(a.category)}</span>
        <span class="meta-sep">|</span>
        <span>${esc(a.source)}</span>
        <button class="discuss-btn" onclick="openDiscuss(${idx})">Discuss</button>
      </div>
    </article>
  `;
}

function renderHome() {
  const withIdx = allArticles.map((a, i) => ({ a, i }));
  const withImg = withIdx.filter((x) => x.a.image);

  const lead = withImg[0];
  const leftTwo = withImg.slice(1, 3);
  const bullets = withIdx.slice(3, 6);
  const rightFour = withIdx.slice(6, 10);

  document.getElementById("bbc-hero").innerHTML = `
    <div class="hero-left">
      ${leftTwo.map((x) => cardHtml(x.a, x.i, true)).join("")}
    </div>
    <div class="hero-center">
      ${lead ? `
        <a href="${esc(lead.a.url)}" target="_blank" rel="noopener noreferrer">
          <img class="lead-img" src="${esc(lead.a.image)}" alt="${esc(lead.a.title)}" />
        </a>
        <h1><a href="${esc(lead.a.url)}" target="_blank" rel="noopener noreferrer">${esc(lead.a.title)}</a></h1>
        <p class="lead-desc">${esc(lead.a.summary)}</p>
        <div class="meta-row">
          <span>${timeAgo(lead.a.published_at)}</span>
          <span class="meta-sep">|</span>
          <span class="meta-cat">${esc(lead.a.category)}</span>
          <span class="meta-sep">|</span>
          <span>${esc(lead.a.source)}</span>
          <button class="discuss-btn" onclick="openDiscuss(${lead.i})">Discuss</button>
        </div>
        <ul class="related-bullets">
          ${bullets.map((b) => `<li><a href="${esc(b.a.url)}" target="_blank" rel="noopener noreferrer">${esc(b.a.title)}</a></li>`).join("")}
        </ul>
      ` : ""}
    </div>
    <div class="hero-right">
      ${rightFour.map((x) => `
        <article class="text-story">
          <h3><a href="${esc(x.a.url)}" target="_blank" rel="noopener noreferrer">${esc(x.a.title)}</a></h3>
          <p>${esc(x.a.summary)}</p>
          <div class="meta-row">
            <span>${timeAgo(x.a.published_at)}</span>
            <span class="meta-sep">|</span>
            <span class="meta-cat">${esc(x.a.category)}</span>
            <button class="discuss-btn" onclick="openDiscuss(${x.i})">Discuss</button>
          </div>
        </article>
      `).join("")}
    </div>
  `;

  document.getElementById("more-top-grid").innerHTML = withImg.slice(3, 7).map((x) => cardHtml(x.a, x.i, true)).join("");
  document.getElementById("dark-band-grid").innerHTML = withImg.slice(7, 11).map((x) => cardHtml(x.a, x.i, true)).join("");

  const strips = [
    ["strip-us", "US & Canada"],
    ["strip-world", "World"],
    ["strip-business", "Business"],
    ["strip-innovation", "Innovation"],
    ["strip-earth", "Earth"],
    ["strip-culture", "Culture"],
  ];
  strips.forEach(([elId, cat]) => {
    const items = withIdx.filter((x) => x.a.category === cat && x.a.image).slice(0, 4);
    const el = document.getElementById(elId);
    if (!items.length) { el.style.display = "none"; return; }
    el.innerHTML = `
      <div class="strip-head">
        <h2>${esc(cat)}</h2>
        <button class="strip-more" onclick="selectCategory('${esc(cat)}')">See all ${esc(cat)} →</button>
      </div>
      <div class="grid-4">${items.map((x) => cardHtml(x.a, x.i, false)).join("")}</div>
    `;
  });

  document.getElementById("most-read-grid").innerHTML = withIdx.slice(0, 10).map((x, n) => `
    <li class="most-read-item">
      <span class="mr-num">${n + 1}</span>
      <a class="mr-title" href="${esc(x.a.url)}" target="_blank" rel="noopener noreferrer">${esc(x.a.title)}</a>
    </li>
  `).join("");
}

function selectCategory(cat) {
  activeCategory = cat;
  document.querySelectorAll("#category-tabs .nav-link").forEach((b) => b.classList.toggle("active", b.dataset.cat === cat));
  const q = document.getElementById("search-input").value.trim().toLowerCase();
  if (cat === "Home" && !q) {
    document.getElementById("home-view").style.display = "block";
    document.getElementById("category-view").style.display = "none";
  } else {
    document.getElementById("home-view").style.display = "none";
    document.getElementById("category-view").style.display = "block";
    const filtered = allArticles
      .map((a, i) => ({ a, i }))
      .filter(({ a }) => {
        const catOk = cat === "Home" || a.category === cat;
        const qOk = !q || a.title.toLowerCase().includes(q) || (a.summary || "").toLowerCase().includes(q) || a.source.toLowerCase().includes(q);
        return catOk && qOk;
      });
    document.getElementById("cat-title").textContent = q ? `Search: "${q}" (${filtered.length})` : `${cat} (${filtered.length})`;
    document.getElementById("cat-grid").innerHTML = filtered.slice(0, 32).map((x) => cardHtml(x.a, x.i, true)).join("");
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function init() {
  document.querySelectorAll("#category-tabs .nav-link").forEach((b) => {
    b.addEventListener("click", () => selectCategory(b.dataset.cat));
  });
  document.getElementById("search-input").addEventListener("input", () => selectCategory(activeCategory));

  const res = await fetch("data/news.json?v=" + Date.now());
  const data = await res.json();
  allArticles = data.articles || [];
  document.getElementById("sync-status").textContent = "LIVE · " + new Date(data.updated_at).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
  renderHome();
}
init();
