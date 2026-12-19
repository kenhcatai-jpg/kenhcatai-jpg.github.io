let allArticles = [];
let fullReports = {};
let slugMap = {};
let activeCategory = "Home";
let currentStoryIdx = -1;
let fullArchiveLoaded = false;
let fullArchivePromise = null;
let lastUpdatedAt = "";

function hasFullReport(a) {
  return Boolean(a && (a.has_full || fullReports[a.url]));
}

function esc(s) {
  return (s || "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function cardSummary(a) {
  if (a.card_summary) return a.card_summary;
  const rep = fullReports[a.url];
  if (rep && rep.card_summary) return rep.card_summary;
  if (rep && Array.isArray(rep.paragraphs) && rep.paragraphs.length) {
    const first = String(rep.paragraphs[0] || "").trim();
    if (first) return first.length > 190 ? first.slice(0, 189).replace(/\s+\S*$/, "") + "…" : first;
  }
  return a.summary || "";
}

function timeAgo(iso) {
  const mins = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} ${mins === 1 ? "min" : "mins"} ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} ${hrs === 1 ? "hr" : "hrs"} ago`;
  const days = Math.floor(hrs / 24);
  return `${days} ${days === 1 ? "day" : "days"} ago`;
}

function storyKey(a) {
  return btoa(unescape(encodeURIComponent(a.url))).replace(/[^a-zA-Z0-9]/g, "").slice(0, 28);
}

function getComments(key) {
  try { return JSON.parse(localStorage.getItem("mwn_c_" + key) || "[]"); }
  catch { return []; }
}

function storyHref(a, idx) {
  const s = slugMap[a.url];
  return s ? "/" + s.replace(/^\/+/, "") : `?story=${idx}`;
}
function storyAttr(a, idx) {
  const s = slugMap[a.url];
  return s ? `href="/${s.replace(/^\/+/, "")}"` : `href="?story=${idx}" onclick="openStory(event, ${idx})"`;
}

function cardHtml(a, idx, showSummary = true) {
  const hasFull = hasFullReport(a);
  const rawSlug = slugMap[a.url] || a.slug;
  const staticPath = rawSlug ? "/" + rawSlug.replace(/^\/+/, "") : "";
  const href = staticPath || `?story=${idx}`;
  const imgBlock = a.image
    ? `<div class="card-img-wrap"><a href="${href}" ${staticPath ? "" : `onclick="openStory(event, ${idx})"`}><img src="${esc(a.image)}" alt="${esc(a.title)}" width="1200" height="675" loading="lazy" onerror="this.parentElement.parentElement.style.display='none'" /></a></div>`
    : "";
  return `
    <article class="card">
      ${imgBlock}
      ${hasFull ? `<span class="orig-tag">MWN REPORT</span>` : ""}
      <h3><a href="${href}" ${staticPath ? "" : `onclick="openStory(event, ${idx})"`}>${esc(a.title)}</a></h3>
      ${showSummary && cardSummary(a) ? `<p>${esc(cardSummary(a))}</p>` : ""}
      <div class="meta-row">
        <span>${timeAgo(a.published_at)}</span>
        <span class="meta-sep">|</span>
        <span class="meta-cat">${esc(a.category)}</span>
      </div>
    </article>
  `;
}

function openStory(e, idx, pushState = true) {
  if (e) e.preventDefault();
  const a = allArticles[idx];
  if (!a) return;
  currentStoryIdx = idx;

  if (pushState) {
    history.pushState({ story: idx }, "", `?story=${idx}`);
  }

  document.getElementById("home-view").style.display = "none";
  document.getElementById("category-view").style.display = "none";
  document.getElementById("article-view").style.display = "block";
  document.title = `${a.title} — MWN`;

  document.getElementById("art-cat-crumb").textContent = a.category;
  document.getElementById("art-title").textContent = a.title;

  const rep = fullReports[a.url];
  const byline = rep ? rep.byline : "MWN News Desk";
  const readTime = rep ? rep.read_time : "1 min briefing";
  const pubDate = new Date(a.published_at).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
  document.getElementById("art-meta").innerHTML = `<strong>${esc(byline)}</strong> <span>·</span> <span>${esc(pubDate)}</span> <span>·</span> <span>${esc(readTime)}</span>`;

  const fig = document.getElementById("art-figure");
  if (a.image) {
    fig.style.display = "block";
    fig.innerHTML = `<img src="${esc(a.image)}" alt="${esc(a.title)}" width="1200" height="675" /><figcaption>Photo via ${esc(a.source)} RSS wire</figcaption>`;
  } else {
    fig.style.display = "none";
  }

  const bodyEl = document.getElementById("art-body");
  if (rep && rep.paragraphs && rep.paragraphs.length) {
    bodyEl.innerHTML = rep.paragraphs.map((p, i) => `<p class="${i === 0 ? "lead-p" : ""}">${esc(p)}</p>`).join("");
  } else {
    bodyEl.innerHTML = `
      <p class="lead-p">${esc(a.summary || a.title)}</p>
      <p>This developing story is being tracked by the MWN ${esc(a.category)} Desk. Full reporting is available via ${esc(a.source)} using the attribution link below, and readers can share analysis or debate the impact in the commentary thread.</p>
    `;
  }

  document.getElementById("art-source-note").textContent = `Source attribution: ${a.source}`;
  const slink = document.getElementById("art-source-link");
  slink.href = a.url;
  slink.textContent = `Read original report at ${a.source} ↗`;

  renderArticleComments(a);

  // Related stories in same category (keep readers on site!)
  const related = allArticles
    .map((item, i) => ({ item, i }))
    .filter((x) => x.i !== idx && x.item.category === a.category && x.item.image)
    .slice(0, 4);
  document.getElementById("art-related").innerHTML = related.map((x) => cardHtml(x.item, x.i, false)).join("");

  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderArticleComments(a) {
  const key = storyKey(a);
  const list = getComments(key);
  const ul = document.getElementById("art-comment-list");
  ul.innerHTML = list.length
    ? list.map((c) => `<li><div class="c-head"><strong>${esc(c.name || "Reader")}</strong> · ${esc(c.at)}</div><div>${esc(c.text)}</div></li>`).join("")
    : `<li style="color:#777;">No comments yet. Be the first to weigh in on this story.</li>`;
}

document.getElementById("art-comment-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (currentStoryIdx < 0) return;
  const a = allArticles[currentStoryIdx];
  const nameInp = document.getElementById("art-comment-name");
  const txtInp = document.getElementById("art-comment-input");
  const text = txtInp.value.trim();
  if (!text) return;
  const key = storyKey(a);
  const list = getComments(key);
  list.unshift({
    name: nameInp.value.trim() || "Reader",
    text,
    at: new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }),
  });
  localStorage.setItem("mwn_c_" + key, JSON.stringify(list.slice(0, 30)));
  txtInp.value = "";
  renderArticleComments(a);
});

function goHome(e) {
  if (e) e.preventDefault();
  history.pushState({}, "", "./");
  document.title = "MWN — Breaking News, US, World, Business, Innovation, Earth & Readiness";
  selectCategory("Home");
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
        <a ${storyAttr(lead.a, lead.i)}>
          <img class="lead-img" src="${esc(lead.a.image)}" alt="${esc(lead.a.title)}" width="1200" height="675" />
        </a>
        ${hasFullReport(lead.a) ? `<span class="orig-tag">MWN REPORT</span>` : ""}
        <h2 class="lead-headline"><a ${storyAttr(lead.a, lead.i)}>${esc(lead.a.title)}</a></h2>
        <p class="lead-desc">${esc(cardSummary(lead.a))}</p>
        <div class="meta-row">
          <span>${timeAgo(lead.a.published_at)}</span>
          <span class="meta-sep">|</span>
          <span class="meta-cat">${esc(lead.a.category)}</span>
        </div>
        <ul class="related-bullets">
          ${bullets.map((b) => `<li><a ${storyAttr(b.a, b.i)}>${esc(b.a.title)}</a></li>`).join("")}
        </ul>
      ` : ""}
    </div>
    <div class="hero-right">
      ${rightFour.map((x) => `
        <article class="text-story">
          <h3><a ${storyAttr(x.a, x.i)}>${esc(x.a.title)}</a></h3>
          <p>${esc(cardSummary(x.a))}</p>
          <div class="meta-row">
            <span>${timeAgo(x.a.published_at)}</span>
            <span class="meta-sep">|</span>
            <span class="meta-cat">${esc(x.a.category)}</span>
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
    ["strip-readiness", "Readiness"],
  ];
  strips.forEach(([elId, cat]) => {
    const items = withIdx.filter((x) => x.a.category === cat && x.a.image).slice(0, 4);
    const el = document.getElementById(elId);
    if (!items.length) { el.style.display = "none"; return; }
    const extraHub = cat === "Readiness" ? '<a class="strip-more" href="readiness.html" style="margin-right:14px;">Readiness Hub →</a>' : "";
    el.innerHTML = `
      <div class="strip-head">
        <h2>${esc(cat)}</h2>
        <div>${extraHub}<button class="strip-more" onclick="selectCategory('${esc(cat)}')">See all ${esc(cat)} →</button></div>
      </div>
      <div class="grid-4">${items.map((x) => cardHtml(x.a, x.i, false)).join("")}</div>
    `;
  });

  document.getElementById("most-read-grid").innerHTML = withIdx.slice(0, 10).map((x, n) => `
    <li class="most-read-item">
      <span class="mr-num">${n + 1}</span>
      <a class="mr-title" ${storyAttr(x.a, x.i)}>${esc(x.a.title)}</a>
    </li>
  `).join("");
}

function selectCategory(cat, shouldScroll = true) {
  activeCategory = cat;
  document.getElementById("article-view").style.display = "none";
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
        const sumText = (a.card_summary || a.summary || "").toLowerCase();
        const qOk = !q || a.title.toLowerCase().includes(q) || sumText.includes(q) || (a.source || "").toLowerCase().includes(q);
        return catOk && qOk;
      });
    document.getElementById("cat-title").textContent = q ? `Search: "${q}" (${filtered.length})` : `${cat} (${filtered.length})`;
    document.getElementById("cat-grid").innerHTML = filtered.slice(0, 32).map((x) => cardHtml(x.a, x.i, true)).join("");

    let loadMoreWrap = document.getElementById("cat-load-more-wrap");
    if (loadMoreWrap) {
      loadMoreWrap.remove();
    }

    if ((q || cat !== "Home") && !fullArchiveLoaded) {
      ensureFullArchive(false)
        .then(() => {
          const curQ = document.getElementById("search-input").value.trim().toLowerCase();
          if (activeCategory === cat && curQ === q) {
            selectCategory(cat, false);
          }
        })
        .catch(() => {
          const curQ = document.getElementById("search-input").value.trim().toLowerCase();
          if (!q && !curQ && activeCategory === cat && !fullArchiveLoaded) {
            let wrap = document.getElementById("cat-load-more-wrap");
            if (!wrap) {
              wrap = document.createElement("div");
              wrap.id = "cat-load-more-wrap";
              wrap.style.textAlign = "center";
              document.getElementById("category-view").appendChild(wrap);
            }
            wrap.innerHTML = `<button id="cat-load-more" class="strip-more" style="margin-top:20px;">Load full ${esc(cat)} archive →</button>`;
            wrap.querySelector("#cat-load-more").addEventListener("click", (ev) => {
              const btn = ev.currentTarget;
              btn.disabled = true;
              btn.textContent = "Loading full archive…";
              ensureFullArchive(false)
                .then(() => {
                  if (activeCategory === cat) selectCategory(cat, false);
                })
                .catch(() => {
                  btn.disabled = false;
                  btn.textContent = `Load full ${cat} archive →`;
                });
            });
          }
        });
    }
  }
  if (shouldScroll) window.scrollTo({ top: 0, behavior: "smooth" });
}

function resolveCategoryParam(raw) {
  const target = String(raw || "").trim().toLowerCase();
  if (!target) return null;
  if (target === "readiness") return "Readiness";
  const btns = document.querySelectorAll("#category-tabs .nav-link[data-cat]");
  for (const b of btns) {
    if (b.dataset.cat.toLowerCase() === target) return b.dataset.cat;
  }
  return null;
}

window.addEventListener("popstate", () => {
  const params = new URLSearchParams(location.search);
  const s = params.get("story");
  if (s !== null && allArticles[Number(s)]) {
    openStory(null, Number(s), false);
  } else {
    const catParam = resolveCategoryParam(params.get("cat"));
    selectCategory(catParam || "Home");
  }
});

async function ensureFullArchive(includeFullReports = false) {
  if (fullArchiveLoaded && (!includeFullReports || Object.keys(fullReports).length)) return;
  if (fullArchivePromise) return fullArchivePromise;
  const v = Date.now();
  fullArchivePromise = (async () => {
    const reqs = [
      fetch("data/news.json?v=" + v),
      fetch("data/slugs.json?v=" + v).catch(() => null),
    ];
    if (includeFullReports && !Object.keys(fullReports).length) {
      reqs.push(fetch("data/articles.json?v=" + v).catch(() => null));
    }
    const [newsRes, slugRes, artRes] = await Promise.all(reqs);
    const data = await newsRes.json();
    if (slugRes && slugRes.ok) {
      slugMap = await slugRes.json();
    }
    if (artRes && artRes.ok) {
      fullReports = await artRes.json();
    }
    const rawArticles = data.articles || [];
    const withLinks = rawArticles.filter((a) => Boolean(slugMap[a.url] || fullReports[a.url]));
    allArticles = withLinks.length ? withLinks : rawArticles;
    lastUpdatedAt = data.updated_at || lastUpdatedAt;
    fullArchiveLoaded = true;
    fullArchivePromise = null;
  })().catch((err) => {
    fullArchivePromise = null;
    throw err;
  });
  return fullArchivePromise;
}

function updateSyncStatus(iso) {
  if (!iso) return;
  const el = document.getElementById("sync-status");
  if (el) {
    el.textContent = "LIVE · " + new Date(iso).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
  }
}

async function init() {
  document.querySelectorAll("#category-tabs .nav-link").forEach((b) => {
    b.addEventListener("click", () => {
      if (!b.dataset.cat) return;
      const nextUrl = b.dataset.cat === "Home" ? "./" : "?cat=" + encodeURIComponent(b.dataset.cat);
      history.pushState({ cat: b.dataset.cat }, "", nextUrl);
      selectCategory(b.dataset.cat);
    });
  });
  document.getElementById("search-input").addEventListener("input", () => selectCategory(activeCategory));

  const params = new URLSearchParams(location.search);
  const s = params.get("story");
  const catParam = resolveCategoryParam(params.get("cat"));

  let loadedSlim = false;
  if (s === null) {
    try {
      const feedRes = await fetch("data/home_feed.json?v=" + Date.now());
      if (feedRes && feedRes.ok) {
        const feed = await feedRes.json();
        if (feed && Array.isArray(feed.articles) && feed.articles.length) {
          allArticles = feed.articles;
          feed.articles.forEach((a) => {
            if (a && a.url && a.slug) slugMap[a.url] = a.slug;
          });
          lastUpdatedAt = feed.updated_at || "";
          loadedSlim = true;
        }
      }
    } catch {
      loadedSlim = false;
    }
  }

  if (!loadedSlim) {
    await ensureFullArchive(s !== null);
  }

  updateSyncStatus(lastUpdatedAt);
  renderHome();

  if (s !== null && allArticles[Number(s)]) {
    openStory(null, Number(s), false);
  } else if (catParam && catParam !== "Home") {
    selectCategory(catParam);
  }
}
init();
