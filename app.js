const form    = document.getElementById("search");
const qEl     = document.getElementById("q");
const status  = document.getElementById("status");
const results = document.getElementById("results");
const filters = document.getElementById("filters");
const btn     = form.querySelector("button");

let allResults = [];
let activeSource = "all";

const esc = (s) => String(s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function card(item) {
  return `
    <article class="card">
      <h2>${esc(item.title) || "(untitled)"}
        <span class="badge">${esc(item.source)}</span></h2>
      <p class="meta">${esc(item.authors) || "Unknown author"}${item.year ? " · " + esc(item.year) : ""}</p>
      <p class="links">
        ${item.pdf  ? `<a href="${esc(item.pdf)}" target="_blank" rel="noopener noreferrer">↓ Download PDF</a>` : ""}
        ${item.page ? `<a href="${esc(item.page)}" target="_blank" rel="noopener noreferrer">View page →</a>` : ""}
      </p>
    </article>`;
}

function renderFilters() {
  if (!allResults.length) { filters.innerHTML = ""; return; }
  const sources = [...new Set(allResults.map(r => r.source))];
  filters.innerHTML =
    `<button class="chip active" data-source="all">All (${allResults.length})</button>` +
    sources.map(s => {
      const n = allResults.filter(r => r.source === s).length;
      return `<button class="chip" data-source="${s}">${s} (${n})</button>`;
    }).join("");
  filters.querySelectorAll(".chip").forEach(c => {
    c.addEventListener("click", () => {
      filters.querySelectorAll(".chip").forEach(x => x.classList.remove("active"));
      c.classList.add("active");
      activeSource = c.dataset.source;
      renderResults();
    });
  });
}

function renderResults() {
  const list = activeSource === "all"
    ? allResults
    : allResults.filter(r => r.source === activeSource);
  if (!list.length) {
    status.textContent = "No results. Try a different query.";
    results.innerHTML = "";
    return;
  }
  status.textContent = `${list.length} result${list.length === 1 ? "" : "s"} — all direct, no spam.`;
  results.innerHTML = list.map(card).join("");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const query = qEl.value.trim();
  if (!query) return;

  btn.disabled = true;
  btn.textContent = "Searching…";
  status.textContent = "Searching 6 free sources in parallel…";
  filters.innerHTML = "";
  results.innerHTML = "";
  allResults = [];
  activeSource = "all";

  try {
    // Correct URL wrapped in CORS Proxy
    const target = `https://pdfonly-api.arsalankhan1333333abc.workers.dev?q=${encodeURIComponent(query)}`;
    const r = await fetch(`https://corsproxy.io/?${encodeURIComponent(target)}`);
    
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = await r.json();
    allResults = data.results || [];
    
    if (!allResults.length) {
      status.textContent = "No results. Try a broader query.";
    } else {
      renderFilters();
      renderResults();
    }
  } catch (err) {
    status.textContent = "Search failed: " + err.message + " (Make sure your Cloudflare worker is deployed).";
  } finally {
    btn.disabled = false;
    btn.textContent = "Search";
  }
});

// Press "/" anywhere to focus the search box
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && document.activeElement !== qEl) {
    e.preventDefault();
    qEl.focus();
  }
});
