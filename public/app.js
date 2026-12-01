const COLOR_HEX = {
  "marrón": "#8b5e3c",
  "rosa": "#e6a4b4",
  "negro": "#1c1917",
  "blanco": "#faf3e8",
  "naranja": "#e07a5f",
  "amarillo": "#eab676",
  "verde": "#4f772d",
  "azul": "#457b9d",
  "rojo": "#bc4749",
  "carbón": "#363432",
  "gris pizarra": "#6b705c",
  "marfil": "#faedcd",
  "púrpura": "#8e6c88",
  "índigo": "#4a5568",
  "cia": "#5296a5",
  "cian": "#5296a5",
  "azul marino": "#1d3557",
  "verde bosque": "#2d6a4f",
  "esmeralda": "#2a9d8f",
  "mostaza": "#d4a373",
  "cobre": "#b5651d",
  "granate": "#722f37",
  "carmesí": "#9e2a2b",
  "gris": "#9a8c98",
  "dorado": "#e0a96d",
  "morado": "#6d597a",
  "plateado": "#cbd5e1",
};

const THEME_PALETTES = [
  { bg1: "#140e0b", bg2: "#2c1c14", accent: "#e0a96d", accent2: "#f4d8ab" },
  { bg1: "#0e1814", bg2: "#1b3328", accent: "#d4a373", accent2: "#faedcd" },
  { bg1: "#1c0d12", bg2: "#3d1823", accent: "#e6a4b4", accent2: "#f7d9c4" },
  { bg1: "#0d1522", bg2: "#1a2b44", accent: "#eab676", accent2: "#a5c4d4" },
  { bg1: "#18100a", bg2: "#3b2214", accent: "#e07a5f", accent2: "#f2cc8f" },
  { bg1: "#16101f", bg2: "#2e2042", accent: "#cbb2fe", accent2: "#fde2e4" },
  { bg1: "#1b0f0e", bg2: "#421d1b", accent: "#e58f65", accent2: "#f6d58e" },
  { bg1: "#121316", bg2: "#26231e", accent: "#f0b67f", accent2: "#b5c99a" },
];

const COLOR_TO_THEME = {
  "verde": 1,
  "esmeralda": 1,
  "verde bosque": 1,
  "rosa": 2,
  "granate": 2,
  "morado": 5,
  "púrpura": 5,
  "rojo": 6,
  "carmesí": 6,
  "naranja": 4,
  "cobre": 4,
  "amarillo": 0,
  "dorado": 0,
  "mostaza": 0,
  "marrón": 0,
  "azul": 3,
  "cian": 3,
  "cia": 3,
  "índigo": 3,
  "azul marino": 3,
  "negro": 7,
  "carbón": 7,
};

const state = {
  library: null,
  activeView: "oracle",
  themeIndex: 0,
  lastMode: null,
  lastMoodPrompt: "",
  currentResult: null,
  history: [],
  discardedIds: new Set(),
  shortlist: loadShortlist(),
  duel: null,
  lastPngUrl: null,
  lastPngFile: null,
  autoResyncedExpired: false,
};

function loadShortlist() {
  try {
    const raw = localStorage.getItem("nextread_shortlist");
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveShortlist() {
  try {
    localStorage.setItem("nextread_shortlist", JSON.stringify(state.shortlist));
  } catch {
    // ignore storage quota errors
  }
  renderCompareBadge();
}

function showToast(message) {
  const el = document.getElementById("toast-banner");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3400);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getColorHex(name) {
  return COLOR_HEX[String(name || "").trim().toLowerCase()] || "#a8a29e";
}

function setTheme(index) {
  state.themeIndex = ((index % 8) + 8) % 8;
  document.body.setAttribute("data-theme", String(state.themeIndex));
}

function applyThemeFromBook(book) {
  if (!book || !Array.isArray(book.colors) || !book.colors.length) return;
  for (const c of book.colors) {
    const key = String(c).trim().toLowerCase();
    if (key in COLOR_TO_THEME) {
      setTheme(COLOR_TO_THEME[key]);
      return;
    }
  }
}

window.handleCoverError = function handleCoverError(img) {
  const fb = img.nextElementSibling;
  img.remove();
  if (fb) fb.classList.remove("hidden");

  if (!state.autoResyncedExpired && state.library?.synced_at) {
    const ageMs = Date.now() - new Date(state.library.synced_at).getTime();
    if (ageMs > 45 * 60 * 1000) {
      state.autoResyncedExpired = true;
      fetchLibrary(true);
    }
  }
};

function renderCover(book, small = false) {
  const c1 = book.colors?.[0] ? getColorHex(book.colors[0]) : "var(--accent)";
  const c2 = book.colors?.[1] ? getColorHex(book.colors[1]) : "#1a120e";
  const fallbackHtml = small
    ? `<div class="cover-fallback${book.cover_url ? " hidden" : ""}" style="background: linear-gradient(150deg, ${c1}66, ${c2}ee); padding: 8px; font-size: 0.66rem;">
         <div class="cover-fallback-title" style="font-size: 0.72rem;">${escapeHtml(book.title)}</div>
       </div>`
    : `<div class="cover-fallback${book.cover_url ? " hidden" : ""}" style="background: linear-gradient(155deg, ${c1}77, ${c2}f2);">
         <div class="cover-fallback-title">${escapeHtml(book.title)}</div>
         <div class="cover-fallback-author">${escapeHtml(book.author_display)}</div>
       </div>`;

  if (book.cover_url) {
    return `<img src="${escapeHtml(book.cover_url)}" alt="${escapeHtml(book.title)}" loading="lazy" referrerpolicy="no-referrer" onerror="handleCoverError(this)" />${fallbackHtml}`;
  }
  return fallbackHtml;
}

function renderReadingStrip(readingBooks) {
  const strip = document.getElementById("reading-strip");
  if (!readingBooks || !readingBooks.length) {
    strip.classList.add("hidden");
    strip.innerHTML = "";
    return;
  }
  strip.classList.remove("hidden");
  strip.innerHTML = `
    <span class="kicker">📖 Leyendo ahora (${readingBooks.length})</span>
    <div class="reading-items">
      ${readingBooks
        .map(
          (b) => `
          <div class="reading-item">
            <div class="mini-cover">${renderCover(b, true)}</div>
            <div class="book-info" style="flex:1;">
              <div class="book-title">${escapeHtml(b.title)}</div>
              <div class="book-sub">${escapeHtml(b.author_display)}${b.progress_pct != null ? ` · ${b.progress_pct}%` : ""}</div>
              <div class="reading-actions">
                <button class="tiny-btn btn-set-status" data-id="${escapeHtml(b.id)}" data-status="Leído" type="button">✓ Leído</button>
                <button class="tiny-btn btn-set-status" data-id="${escapeHtml(b.id)}" data-status="Por terminar" type="button">🔖 Pausar</button>
                ${b.url ? `<a class="tiny-btn" href="${escapeHtml(b.url)}" target="_blank" rel="noopener">↗ Notion</a>` : ""}
              </div>
            </div>
          </div>`
        )
        .join("")}
    </div>
  `;

  strip.querySelectorAll(".btn-set-status").forEach((btn) => {
    btn.addEventListener("click", () => {
      updateNotionBookStatus(btn.getAttribute("data-id"), btn.getAttribute("data-status"));
    });
  });
}

async function updateNotionBookStatus(bookId, newStatus) {
  showToast(`Actualizando estado a "${newStatus}" en Notion...`);
  try {
    const res = await fetch("/api/status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ book_id: bookId, status: newStatus }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error(data.message || `HTTP ${res.status}`);
    }
    state.library = data.library;
    renderReadingStrip(state.library.reading_books);
    renderRefSelect(document.getElementById("ref-search").value);
    populateCocktailFacets();
    renderTbrGrid();
    renderShelfView();
    showToast(`✓ Marcado como "${newStatus}" en Notion`);
  } catch (err) {
    showToast(`⚠️ No se pudo actualizar Notion: ${err.message}`);
  }
}

function renderRefSelect(filterText = "") {
  const select = document.getElementById("ref-select");
  const books = state.library?.read_books || [];
  const q = filterText.trim().toLowerCase();
  const filtered = q
    ? books.filter(
        (b) =>
          b.title.toLowerCase().includes(q) ||
          b.author_display.toLowerCase().includes(q) ||
          b.series.toLowerCase().includes(q)
      )
    : books;

  const currentVal = select.value;
  if (!filtered.length) {
    select.innerHTML = `<option value="">Sin coincidencias en leídos</option>`;
    renderRefPreview();
    return;
  }

  select.innerHTML = filtered
    .map((b) => {
      const dateTag = b.read_date ? ` · ${b.read_date.slice(0, 4)}` : "";
      return `<option value="${escapeHtml(b.id)}">${escapeHtml(b.title)} — ${escapeHtml(b.author_display)}${dateTag}</option>`;
    })
    .join("");

  if (filtered.some((b) => b.id === currentVal)) {
    select.value = currentVal;
  }
  renderRefPreview();
}

function getSelectedRefBook() {
  const id = document.getElementById("ref-select").value;
  return (state.library?.read_books || []).find((b) => b.id === id) || null;
}

function renderRefPreview() {
  const container = document.getElementById("ref-preview");
  const book = getSelectedRefBook();
  if (!book) {
    container.innerHTML = "";
    return;
  }
  const pills = [];
  if (book.series) {
    const num = book.saga_number != null ? ` #${book.saga_number}` : "";
    pills.push(`<span class="pill">📚 ${escapeHtml(book.series)}${num}</span>`);
  }
  book.genres.forEach((g) => pills.push(`<span class="pill">${escapeHtml(g)}</span>`));
  book.tones.forEach((t) => pills.push(`<span class="pill">✨ ${escapeHtml(t)}</span>`));
  book.colors.forEach((c) => {
    pills.push(
      `<span class="swatch-chip"><span class="swatch-dot" style="background:${getColorHex(c)}"></span>${escapeHtml(c)}</span>`
    );
  });
  container.innerHTML = pills.join("") || `<span class="panel-muted">Sin etiquetas adicionales en Notion.</span>`;
}

function updateDiscardStatus() {
  const box = document.getElementById("discard-status");
  const txt = document.getElementById("discard-count-text");
  const n = state.discardedIds.size;
  if (n > 0) {
    box.classList.remove("hidden");
    txt.textContent = `${n} descartado${n === 1 ? "" : "s"}`;
  } else {
    box.classList.add("hidden");
  }
}

function isInShortlist(bookId) {
  return state.shortlist.some((b) => b.id === bookId);
}

function toggleShortlist(book) {
  if (!book) return;
  const idx = state.shortlist.findIndex((b) => b.id === book.id);
  if (idx >= 0) {
    state.shortlist.splice(idx, 1);
  } else {
    state.shortlist.unshift(book);
  }
  saveShortlist();
  if (state.currentResult?.book?.id === book.id && !document.getElementById("reveal-modal").classList.contains("hidden")) {
    renderRevealContent(state.currentResult, false);
  }
  renderTbrGrid();
  renderCompareGrid();
}

function renderCompareBadge() {
  const badge = document.getElementById("compare-count");
  const duelBtn = document.getElementById("btn-start-duel");
  const n = state.shortlist.length;
  if (n > 0) {
    badge.classList.remove("hidden");
    badge.textContent = String(n);
  } else {
    badge.classList.add("hidden");
  }
  if (duelBtn) {
    duelBtn.classList.toggle("hidden", n < 2);
  }
}

function pushHistory(result) {
  if (!result?.ok || !result.book) return;
  state.history = [result, ...state.history.filter((r) => r.book.id !== result.book.id)].slice(0, 8);
  renderHistoryStrip();
}

function renderHistoryStrip() {
  const strip = document.getElementById("history-strip");
  const reopenBtn = document.getElementById("btn-reopen-last");
  if (reopenBtn) {
    reopenBtn.classList.toggle("hidden", !state.currentResult?.ok);
  }
  if (state.history.length < 2) {
    strip.classList.add("hidden");
    strip.innerHTML = "";
    return;
  }
  strip.classList.remove("hidden");
  const activeId = state.currentResult?.book?.id;
  strip.innerHTML =
    `<span class="kicker" style="flex:0 0 auto;">Recientes:</span>` +
    state.history
      .map(
        (res, idx) =>
          `<button class="history-pill ${res.book.id === activeId ? "active" : ""}" data-hist-idx="${idx}" type="button">${escapeHtml(res.book.title)}</button>`
      )
      .join("");

  strip.querySelectorAll(".history-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = state.history[Number(btn.getAttribute("data-hist-idx"))];
      if (item) openRevealModal(item, false);
    });
  });
}

function openRevealLoading(titleText, subtitleText) {
  const modal = document.getElementById("reveal-modal");
  const body = document.getElementById("reveal-body");
  document.getElementById("reveal-eyebrow").textContent = "🕯️ Consultando tu librería...";
  body.innerHTML = `
    <div style="text-align:center;padding:34px 12px;">
      <div class="spinner"></div>
      <h3 class="panel-title">${escapeHtml(titleText)}</h3>
      <p class="panel-muted">${escapeHtml(subtitleText)}</p>
    </div>
  `;
  modal.classList.remove("hidden");
}

function closeRevealModal() {
  document.getElementById("reveal-modal").classList.add("hidden");
}

function openRevealModal(result, recordHistory = true, eyebrowText = "✨ ¡Tachán! Esta es tu elección") {
  document.getElementById("reveal-eyebrow").textContent = eyebrowText;
  renderRevealContent(result, recordHistory);
  document.getElementById("reveal-modal").classList.remove("hidden");
}

function renderRevealContent(result, recordHistory = true) {
  const body = document.getElementById("reveal-body");

  if (!result.ok) {
    document.getElementById("reveal-eyebrow").textContent = "📖 Sin coincidencia directa";
    body.innerHTML = `<div class="alert-card">⚠️ ${escapeHtml(result.message || "No se pudo generar recomendación.")}</div>`;
    return;
  }

  state.currentResult = result;
  const book = result.book;
  applyThemeFromBook(book);
  if (recordHistory) {
    pushHistory(result);
  } else {
    renderHistoryStrip();
  }

  const saved = isInShortlist(book.id);
  const sagaLabel = book.series
    ? `<span class="pill">📚 ${escapeHtml(book.series)}${book.saga_number != null ? ` · Libro ${book.saga_number}` : ""}</span>`
    : "";
  const statusPill = book.is_unfinished ? `<span class="pill unfinished">🔖 Por terminar</span>` : "";
  const englishPill = book.english ? `<span class="pill english">🇬🇧 Inglés</span>` : "";
  const pagesPill = book.total_pages ? `<span class="pill">📖 ${Math.round(book.total_pages)} págs</span>` : "";

  const progressBlock =
    book.is_unfinished && book.progress_pct != null
      ? `<div class="progress-wrap">
           <span>Progreso: ${book.progress_pct}%</span>
           <div class="bar-track"><div class="bar-fill" style="width:${book.progress_pct}%"></div></div>
         </div>`
      : "";

  const tagChips = [
    ...book.genres.map((g) => `<span class="pill">${escapeHtml(g)}</span>`),
    ...book.tones.map((t) => `<span class="pill">✨ ${escapeHtml(t)}</span>`),
    ...book.paces.map((p) => `<span class="pill">⚡ ${escapeHtml(p)}</span>`),
    ...(result.vibe_tags || []).map((v) => `<span class="pill">🌫️ ${escapeHtml(v)}</span>`),
    ...book.colors.map(
      (c) => `<span class="swatch-chip"><span class="swatch-dot" style="background:${getColorHex(c)}"></span>${escapeHtml(c)}</span>`
    ),
  ].join("");

  const alts = result.alternatives || [];
  const altsHtml = alts.length
    ? `<div>
         <span class="kicker">Otras joyas que encajan</span>
         <div class="alternatives-grid" style="margin-top:8px;">
           ${alts
             .map(
               (alt, i) => `
               <button class="alt-card" data-alt-index="${i}" type="button">
                 <div class="mini-cover">${renderCover(alt, true)}</div>
                 <div class="book-info">
                   <div class="book-title">${escapeHtml(alt.title)}</div>
                   <div class="book-sub">${escapeHtml(alt.author_display)}</div>
                   ${alt.ai_reason ? `<div class="book-sub" style="color:var(--accent-2)">${escapeHtml(alt.ai_reason)}</div>` : ""}
                 </div>
               </button>`
             )
             .join("")}
         </div>
       </div>`
    : "";

  body.innerHTML = `
    <article class="match-card">
      <div class="match-cover">${renderCover(book, false)}</div>
      <div class="match-body">
        <div class="match-top-pills">
          <span class="pill accent">${escapeHtml(result.match_badge)}</span>
          ${statusPill}
          ${englishPill}
          ${sagaLabel}
          ${pagesPill}
        </div>
        <div>
          <h2 class="match-title">${escapeHtml(book.title)}</h2>
          <div class="match-author">${escapeHtml(book.author_display)}${book.publisher ? ` · ${escapeHtml(book.publisher)}` : ""}</div>
        </div>
        ${progressBlock}
        <div class="match-reason">${escapeHtml(result.reason)}</div>
        ${tagChips ? `<div class="tags-row">${tagChips}</div>` : ""}
        ${book.description ? `<div class="match-synopsis">${escapeHtml(book.description)}</div>` : ""}
        <div class="match-actions">
          <button id="btn-start-reading" class="action-btn glow-btn" type="button">📖 Empezar ahora</button>
          ${state.lastMode ? `<button id="btn-retry-mode" class="action-btn" type="button">🎲 Probar otro</button>` : ""}
          <button id="btn-discard-book" class="action-btn secondary" type="button">✕ Descartar</button>
          <button id="btn-toggle-shortlist" class="action-btn secondary" type="button">
            ${saved ? "★ En comparativa" : "☆ Comparar"}
          </button>
          <button id="btn-story-png" class="action-btn secondary" type="button">📸 Story PNG</button>
          ${book.url ? `<a class="action-btn secondary" href="${escapeHtml(book.url)}" target="_blank" rel="noopener">↗ Notion</a>` : ""}
        </div>
      </div>
    </article>
    ${altsHtml}
  `;

  body.querySelector("#btn-start-reading")?.addEventListener("click", () => {
    updateNotionBookStatus(book.id, "Leyendo");
  });
  body.querySelector("#btn-retry-mode")?.addEventListener("click", () => {
    rerunLastMode();
  });
  body.querySelector("#btn-discard-book")?.addEventListener("click", () => {
    state.discardedIds.add(book.id);
    updateDiscardStatus();
    if (state.lastMode) {
      rerunLastMode();
    } else {
      closeRevealModal();
    }
  });
  body.querySelector("#btn-toggle-shortlist")?.addEventListener("click", () => {
    toggleShortlist(book);
  });
  body.querySelector("#btn-story-png")?.addEventListener("click", () => {
    generateStoryPng(result);
  });
  body.querySelectorAll(".alt-card").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.getAttribute("data-alt-index"));
      const promoted = alts[idx];
      if (!promoted) return;
      const newAlts = [book, ...alts.filter((_, i) => i !== idx)];
      openRevealModal(
        {
          ...result,
          book: promoted,
          reason: promoted.ai_reason || result.reason,
          alternatives: newAlts.slice(0, 2),
        },
        true
      );
    });
  });
}

function wrapCanvasText(ctx, text, x, y, maxWidth, lineHeight, maxLines = 4) {
  const words = String(text || "").split(/\s+/);
  let line = "";
  let lines = 0;
  for (let i = 0; i < words.length; i++) {
    const testLine = line ? `${line} ${words[i]}` : words[i];
    if (ctx.measureText(testLine).width > maxWidth && line) {
      ctx.fillText(line, x, y);
      lines += 1;
      y += lineHeight;
      line = words[i];
      if (lines >= maxLines - 1) {
        while (i + 1 < words.length && ctx.measureText(`${line} ${words[i + 1]}…`).width <= maxWidth) {
          i += 1;
          line += ` ${words[i]}`;
        }
        if (i < words.length - 1) line += "…";
        break;
      }
    } else {
      line = testLine;
    }
  }
  if (line) {
    ctx.fillText(line, x, y);
    y += lineHeight;
  }
  return y;
}

function generateStoryPng(result) {
  const book = result.book;
  const pal = THEME_PALETTES[state.themeIndex] || THEME_PALETTES[0];
  const canvas = document.getElementById("share-canvas");
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;

  const grad = ctx.createLinearGradient(0, 0, w, h);
  grad.addColorStop(0, pal.bg1);
  grad.addColorStop(0.55, pal.bg2);
  grad.addColorStop(1, "#0d0907");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, w, h);

  ctx.globalAlpha = 0.25;
  ctx.fillStyle = pal.accent;
  ctx.beginPath();
  ctx.arc(w - 120, 180, 290, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = pal.accent2;
  ctx.beginPath();
  ctx.arc(140, h - 220, 260, 0, Math.PI * 2);
  ctx.fill();
  ctx.globalAlpha = 1;

  ctx.fillStyle = "rgba(24, 16, 12, 0.72)";
  ctx.strokeStyle = "rgba(243, 213, 165, 0.22)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.roundRect(72, 140, w - 144, h - 280, 44);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = pal.accent;
  ctx.font = "800 30px sans-serif";
  ctx.fillText("NEXT READ · PRÓXIMA LECTURA", 128, 238);

  ctx.fillStyle = "rgba(250, 243, 232, 0.1)";
  ctx.beginPath();
  ctx.roundRect(128, 278, Math.min(w - 256, 620), 62, 31);
  ctx.fill();
  ctx.fillStyle = pal.accent2;
  ctx.font = "800 28px sans-serif";
  ctx.fillText(String(result.match_badge || "Recomendación").slice(0, 34), 158, 319);

  ctx.fillStyle = "#faf3e8";
  ctx.font = "800 72px Georgia, serif";
  let y = wrapCanvasText(ctx, book.title, 128, 450, w - 256, 86, 4);

  ctx.fillStyle = "rgba(250, 243, 232, 0.78)";
  ctx.font = "600 40px sans-serif";
  y = wrapCanvasText(ctx, book.author_display, 128, y + 22, w - 256, 52, 2);

  const metaParts = [];
  if (book.series) metaParts.push(`${book.series}${book.saga_number != null ? ` #${book.saga_number}` : ""}`);
  if (book.total_pages) metaParts.push(`${Math.round(book.total_pages)} págs`);
  if (book.english) metaParts.push("En Inglés");
  if (metaParts.length) {
    ctx.fillStyle = pal.accent;
    ctx.font = "700 32px sans-serif";
    y = wrapCanvasText(ctx, metaParts.join(" · "), 128, y + 36, w - 256, 44, 2);
  }

  const reasonTop = Math.max(y + 54, 880);
  ctx.fillStyle = "rgba(250, 243, 232, 0.07)";
  ctx.beginPath();
  ctx.roundRect(128, reasonTop, w - 256, 360, 28);
  ctx.fill();
  ctx.fillStyle = pal.accent;
  ctx.fillRect(128, reasonTop + 28, 8, 304);

  ctx.fillStyle = "#faf3e8";
  ctx.font = "600 34px sans-serif";
  wrapCanvasText(ctx, result.reason || "", 168, reasonTop + 76, w - 336, 48, 6);

  const tags = [...(book.genres || []), ...(book.tones || [])].slice(0, 5);
  if (tags.length) {
    ctx.fillStyle = pal.accent2;
    ctx.font = "700 30px sans-serif";
    wrapCanvasText(ctx, tags.map((t) => `#${t}`).join("   "), 128, h - 320, w - 256, 42, 2);
  }

  ctx.fillStyle = "rgba(250, 243, 232, 0.48)";
  ctx.font = "600 28px sans-serif";
  ctx.fillText("Tu Librería Oráculo conectada a Notion", 128, h - 200);

  canvas.toBlob((blob) => {
    if (!blob) return;
    if (state.lastPngUrl) URL.revokeObjectURL(state.lastPngUrl);
    const blobUrl = URL.createObjectURL(blob);
    state.lastPngUrl = blobUrl;
    state.lastPngFile = new File([blob], "next_read.png", { type: "image/png" });

    document.getElementById("png-preview-img").src = blobUrl;
    const dlLink = document.getElementById("btn-download-png-link");
    dlLink.href = blobUrl;
    const shareBtn = document.getElementById("btn-share-png");
    shareBtn.classList.toggle("hidden", !(navigator.share && navigator.canShare?.({ files: [state.lastPngFile] })));
    document.getElementById("png-modal").classList.remove("hidden");
  }, "image/png");
}

function getGeminiConstraints() {
  return {
    english_only: document.getElementById("ai-chk-english").checked,
    max_pages: document.getElementById("ai-chk-short").checked ? 350 : null,
    unfinished_only: document.getElementById("ai-chk-unfinished").checked,
  };
}

async function runRecommendMode(mode, filters = null) {
  state.lastMode = mode;
  document.querySelectorAll(".mode-tile").forEach((el) => {
    el.classList.toggle("active", el.getAttribute("data-mode") === mode);
  });

  openRevealLoading("Buscando en tus estantes...", "Eligiendo tu próxima lectura entre tus libros pendientes.");

  const ref = getSelectedRefBook();
  const res = await fetch("/api/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode,
      ref_book_id: ref?.id || null,
      excluded_ids: Array.from(state.discardedIds),
      filters: filters || {},
    }),
  });
  const data = await res.json();
  openRevealModal(data, true);
}

async function runGeminiMode(mode, moodPrompt = "") {
  state.lastMode = mode === "atmosphere" ? "gemini_atmosphere" : "gemini_mood";
  state.lastMoodPrompt = moodPrompt;
  document.querySelectorAll(".mode-tile").forEach((el) => el.classList.remove("active"));

  openRevealLoading(
    "El librero IA está leyendo tus sinopsis...",
    "Gemini 3.8 Flash busca la atmósfera exacta entre tus libros pendientes."
  );

  const ref = getSelectedRefBook();
  const res = await fetch("/api/gemini", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode,
      ref_book_id: ref?.id || null,
      mood_prompt: moodPrompt,
      excluded_ids: Array.from(state.discardedIds),
      filters: getGeminiConstraints(),
    }),
  });
  const data = await res.json();
  openRevealModal(data, true, "🪶 ¡Tachán! El librero te recomienda...");
}

function rerunLastMode() {
  if (!state.lastMode) return;
  if (state.lastMode === "gemini_atmosphere") {
    runGeminiMode("atmosphere");
  } else if (state.lastMode === "gemini_mood") {
    runGeminiMode("mood", state.lastMoodPrompt);
  } else if (state.lastMode === "cocktail") {
    runRecommendMode("cocktail", getCocktailFilters());
  } else {
    runRecommendMode(state.lastMode);
  }
}

/* CÓCTEL & TBR */
function populateCocktailFacets() {
  const facets = state.library?.facets || {};
  const fill = (id, label, items) => {
    const sel = document.getElementById(id);
    sel.innerHTML = `<option value="">${label}</option>` +
      (items || []).map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("");
  };
  fill("filter-genre", "Todos los géneros", facets.genres);
  fill("filter-tone", "Todos los tonos", facets.tones);
  fill("filter-pace", "Todos los ritmos", facets.paces);
  fill("filter-color", "Todos los colores", facets.colors);
}

function getCocktailFilters() {
  return {
    q: document.getElementById("tbr-search").value.trim().toLowerCase(),
    genre: document.getElementById("filter-genre").value,
    tone: document.getElementById("filter-tone").value,
    pace: document.getElementById("filter-pace").value,
    color: document.getElementById("filter-color").value,
    max_pages: document.getElementById("filter-pages").value || null,
    english_only: document.getElementById("chk-english").checked,
    unfinished_only: document.getElementById("chk-unfinished").checked,
    standalone_only: document.getElementById("chk-standalone").checked,
  };
}

function filterTbrBooks() {
  const flt = getCocktailFilters();
  const candidates = state.library?.candidates || [];
  return candidates.filter((b) => {
    if (flt.q) {
      const hay = `${b.title} ${b.author_display} ${b.series} ${b.description}`.toLowerCase();
      if (!hay.includes(flt.q)) return false;
    }
    if (flt.genre && !b.genres.includes(flt.genre)) return false;
    if (flt.tone && !b.tones.includes(flt.tone)) return false;
    if (flt.pace && !b.paces.includes(flt.pace)) return false;
    if (flt.color && !b.colors.includes(flt.color)) return false;
    if (flt.english_only && !b.english) return false;
    if (flt.unfinished_only && !b.is_unfinished) return false;
    if (flt.standalone_only && b.series) return false;
    if (flt.max_pages && (!b.total_pages || b.total_pages > Number(flt.max_pages))) return false;
    return true;
  });
}

function renderTbrGrid() {
  const matches = filterTbrBooks();
  document.getElementById("cocktail-match-count").textContent = `${matches.length} libro${matches.length === 1 ? "" : "s"} encajan`;
  const grid = document.getElementById("tbr-grid");

  if (!matches.length) {
    grid.innerHTML = `<div class="alert-card" style="grid-column:1/-1;">No hay libros pendientes con esa combinación de filtros.</div>`;
    return;
  }

  grid.innerHTML = matches
    .slice(0, 90)
    .map((b) => {
      const saved = isInShortlist(b.id);
      return `
        <article class="book-card">
          <div class="book-card-top">
            <div class="mini-cover">${renderCover(b, true)}</div>
            <div class="book-info">
              <div class="book-title">${escapeHtml(b.title)}</div>
              <div class="book-sub">${escapeHtml(b.author_display)}</div>
              ${b.series ? `<div class="book-sub">📚 ${escapeHtml(b.series)}${b.saga_number != null ? ` #${b.saga_number}` : ""}</div>` : ""}
              <div class="tags-row" style="margin-top:4px;">
                ${b.is_unfinished ? `<span class="pill unfinished">Por terminar</span>` : ""}
                ${b.english ? `<span class="pill english">EN</span>` : ""}
                ${b.genres.slice(0, 2).map((g) => `<span class="pill">${escapeHtml(g)}</span>`).join("")}
              </div>
            </div>
          </div>
          <div class="book-card-actions">
            <button class="action-btn secondary btn-inspect" data-id="${escapeHtml(b.id)}" type="button">👁 Ver ficha</button>
            <button class="action-btn secondary btn-save" data-id="${escapeHtml(b.id)}" type="button">${saved ? "★ Guardado" : "☆ Comparar"}</button>
          </div>
        </article>
      `;
    })
    .join("");

  const byId = new Map(matches.map((b) => [b.id, b]));
  grid.querySelectorAll(".btn-save").forEach((btn) => {
    btn.addEventListener("click", () => toggleShortlist(byId.get(btn.getAttribute("data-id"))));
  });
  grid.querySelectorAll(".btn-inspect").forEach((btn) => {
    btn.addEventListener("click", () => {
      const book = byId.get(btn.getAttribute("data-id"));
      if (!book) return;
      state.lastMode = null;
      openRevealModal(
        {
          ok: true,
          mode: "inspect",
          match_badge: "Ficha de Estantería",
          reason: book.tones.length ? `Tonos: ${book.tones.join(", ")}` : "Seleccionado desde tu explorador TBR.",
          book,
          alternatives: [],
        },
        false,
        "📖 Ficha del libro"
      );
    });
  });
}

/* COMPARATIVA & DUELO 1 VS 1 */
function startDuel() {
  if (state.shortlist.length < 2) return;
  const pool = [...state.shortlist].sort(() => Math.random() - 0.5);
  state.duel = {
    queue: pool.slice(2),
    left: pool[0],
    right: pool[1],
    round: 1,
    totalRounds: pool.length - 1,
    winner: null,
  };
  renderDuelArena();
}

function pickDuelWinner(side) {
  if (!state.duel) return;
  const champ = side === "left" ? state.duel.left : state.duel.right;
  if (!state.duel.queue.length) {
    state.duel.winner = champ;
  } else {
    const challenger = state.duel.queue.shift();
    state.duel.left = champ;
    state.duel.right = challenger;
    state.duel.round += 1;
  }
  renderDuelArena();
}

function renderDuelArena() {
  const arena = document.getElementById("duel-arena");
  if (!state.duel) {
    arena.classList.add("hidden");
    arena.innerHTML = "";
    return;
  }
  arena.classList.remove("hidden");

  if (state.duel.winner) {
    const win = state.duel.winner;
    arena.innerHTML = `
      <div class="duel-panel">
        <div class="panel-header">
          <div>
            <span class="kicker">🏆 Campeón del Duelo</span>
            <h3 class="panel-title">${escapeHtml(win.title)}</h3>
          </div>
          <button id="btn-close-duel" class="action-btn secondary" type="button">Cerrar duelo</button>
        </div>
        <div class="compare-head" style="margin-top:16px;align-items:center;">
          <div class="mini-cover" style="flex:0 0 92px;height:136px;">${renderCover(win, false)}</div>
          <div class="book-info">
            <div class="book-sub" style="font-size:1rem;">${escapeHtml(win.author_display)}</div>
            <div class="tags-row" style="margin-top:6px;">
              ${win.genres.map((g) => `<span class="pill">${escapeHtml(g)}</span>`).join("")}
              ${win.tones.map((t) => `<span class="pill">✨ ${escapeHtml(t)}</span>`).join("")}
            </div>
            <div class="match-actions" style="margin-top:10px;">
              <button id="btn-duel-start-notion" class="action-btn glow-btn" type="button">📖 Empezar ahora en Notion</button>
              <button id="btn-duel-png" class="action-btn secondary" type="button">📸 Story PNG</button>
            </div>
          </div>
        </div>
      </div>
    `;
    arena.querySelector("#btn-close-duel")?.addEventListener("click", () => {
      state.duel = null;
      renderDuelArena();
    });
    arena.querySelector("#btn-duel-start-notion")?.addEventListener("click", () => {
      updateNotionBookStatus(win.id, "Leyendo");
    });
    arena.querySelector("#btn-duel-png")?.addEventListener("click", () => {
      generateStoryPng({
        ok: true,
        match_badge: "Campeón del Duelo 1 vs 1",
        reason: `Elegido tras imponerse en ${state.duel.totalRounds} ronda${state.duel.totalRounds === 1 ? "" : "s"} frente a tus finalistas.`,
        book: win,
      });
    });
    return;
  }

  const renderFighter = (b, side) => `
    <button class="duel-fighter" data-side="${side}" type="button">
      <div class="compare-head">
        <div class="mini-cover">${renderCover(b, true)}</div>
        <div class="book-info">
          <div class="book-title" style="font-size:1.05rem;">${escapeHtml(b.title)}</div>
          <div class="book-sub">${escapeHtml(b.author_display)}</div>
          ${b.total_pages ? `<div class="book-sub">📖 ${Math.round(b.total_pages)} págs</div>` : ""}
        </div>
      </div>
      <div class="tags-row">
        ${b.genres.slice(0, 3).map((g) => `<span class="pill">${escapeHtml(g)}</span>`).join("")}
        ${b.tones.slice(0, 2).map((t) => `<span class="pill">✨ ${escapeHtml(t)}</span>`).join("")}
      </div>
      ${b.description ? `<div class="book-sub">${escapeHtml(b.description.slice(0, 170))}${b.description.length > 170 ? "…" : ""}</div>` : ""}
      <span class="kicker" style="margin-top:auto;">Elegir este →</span>
    </button>
  `;

  arena.innerHTML = `
    <div class="duel-panel">
      <div class="panel-header">
        <div>
          <span class="kicker">⚔️ Duelo · Ronda ${state.duel.round} de ${state.duel.totalRounds}</span>
          <h3 class="panel-subtitle">¿Cuál te llama más ahora mismo?</h3>
        </div>
        <button id="btn-close-duel" class="action-btn secondary" type="button">Salir</button>
      </div>
      <div class="duel-versus">
        ${renderFighter(state.duel.left, "left")}
        <div class="duel-vs-badge">VS</div>
        ${renderFighter(state.duel.right, "right")}
      </div>
    </div>
  `;

  arena.querySelector("#btn-close-duel")?.addEventListener("click", () => {
    state.duel = null;
    renderDuelArena();
  });
  arena.querySelectorAll(".duel-fighter").forEach((btn) => {
    btn.addEventListener("click", () => pickDuelWinner(btn.getAttribute("data-side")));
  });
}

function renderCompareGrid() {
  renderCompareBadge();
  const grid = document.getElementById("compare-grid");
  if (!state.shortlist.length) {
    grid.innerHTML = `<div class="state-card" style="grid-column:1/-1;margin:16px auto;"><h3>Tu mesa de selección está vacía</h3><p class="panel-muted">Pulsa "Comparar" en cualquier recomendación para enfrentar tus finalistas aquí.</p></div>`;
    return;
  }

  grid.innerHTML = state.shortlist
    .map(
      (b) => `
      <article class="compare-card">
        <div class="compare-head">
          <div class="mini-cover">${renderCover(b, true)}</div>
          <div class="book-info">
            <div class="book-title" style="font-size:1.05rem;">${escapeHtml(b.title)}</div>
            <div class="book-sub">${escapeHtml(b.author_display)}</div>
            ${b.total_pages ? `<div class="book-sub">📖 ${Math.round(b.total_pages)} páginas</div>` : ""}
            ${b.series ? `<div class="book-sub">📚 ${escapeHtml(b.series)}${b.saga_number != null ? ` #${b.saga_number}` : ""}</div>` : ""}
          </div>
        </div>
        <div class="tags-row">
          ${b.genres.map((g) => `<span class="pill">${escapeHtml(g)}</span>`).join("")}
          ${b.tones.map((t) => `<span class="pill">✨ ${escapeHtml(t)}</span>`).join("")}
          ${b.paces.map((p) => `<span class="pill">⚡ ${escapeHtml(p)}</span>`).join("")}
        </div>
        ${b.description ? `<div class="match-synopsis">${escapeHtml(b.description)}</div>` : `<div class="panel-muted">Sin sinopsis en Notion.</div>`}
        <div class="match-actions">
          <button class="action-btn glow-btn btn-compare-start" data-id="${escapeHtml(b.id)}" type="button">📖 Empezar</button>
          ${b.url ? `<a class="action-btn secondary" href="${escapeHtml(b.url)}" target="_blank" rel="noopener">↗ Notion</a>` : ""}
          <button class="action-btn secondary btn-remove-compare" data-id="${escapeHtml(b.id)}" type="button">Quitar</button>
        </div>
      </article>
    `
    )
    .join("");

  grid.querySelectorAll(".btn-compare-start").forEach((btn) => {
    btn.addEventListener("click", () => updateNotionBookStatus(btn.getAttribute("data-id"), "Leyendo"));
  });
  grid.querySelectorAll(".btn-remove-compare").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-id");
      state.shortlist = state.shortlist.filter((b) => b.id !== id);
      saveShortlist();
      renderCompareGrid();
      renderTbrGrid();
    });
  });
}

/* ESTANTERÍA TBR & SAGAS */
function renderShelfView() {
  const analytics = state.library?.tbr_analytics;
  if (!analytics) return;

  const seriesGrid = document.getElementById("active-series-grid");
  const activeSeries = analytics.active_series || [];
  if (!activeSeries.length) {
    seriesGrid.innerHTML = `<p class="panel-muted">No hay sagas empezadas con entregas pendientes ahora mismo.</p>`;
  } else {
    seriesGrid.innerHTML = activeSeries
      .map(
        (s) => `
        <div class="series-card">
          <div class="rank-head">
            <span>${escapeHtml(s.name)}</span>
            <span class="rank-meta">${s.read_count}/${s.total_count}</span>
          </div>
          <div class="bar-track" style="max-width:none;"><div class="bar-fill" style="width:${s.progress_pct}%"></div></div>
          <div class="book-sub">Siguiente: <strong>${escapeHtml(s.next_book.title)}</strong>${s.next_book.saga_number != null ? ` (#${s.next_book.saga_number})` : ""}</div>
          <div class="reading-actions">
            <button class="tiny-btn btn-series-pick" data-id="${escapeHtml(s.next_book.id)}" type="button">🔮 Abrir ficha</button>
            <button class="tiny-btn btn-series-start" data-id="${escapeHtml(s.next_book.id)}" type="button">📖 Empezar</button>
          </div>
        </div>
      `
      )
      .join("");

    const byId = new Map(activeSeries.map((s) => [s.next_book.id, s]));
    seriesGrid.querySelectorAll(".btn-series-pick").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = byId.get(btn.getAttribute("data-id"));
        if (!s) return;
        state.lastMode = null;
        openRevealModal(
          {
            ok: true,
            mode: "continue_saga",
            match_badge: `Continuar Saga · ${s.name}`,
            reason: `Llevas ${s.read_count} de ${s.total_count} libros leídos en ${s.name}.`,
            book: s.next_book,
            alternatives: [],
          },
          true,
          "📚 ¡Siguiente entrega lista!"
        );
      });
    });
    seriesGrid.querySelectorAll(".btn-series-start").forEach((btn) => {
      btn.addEventListener("click", () => updateNotionBookStatus(btn.getAttribute("data-id"), "Leyendo"));
    });
  }

  const renderRankCard = (title, kicker, items, filterKey) => {
    const max = items[0]?.count || 1;
    return `
      <div class="glass-panel">
        <span class="kicker">${kicker}</span>
        <h3 class="panel-subtitle">${title}</h3>
        <div class="rank-list">
          ${items
            .map(
              (item) => `
              <button class="rank-item btn-jump-filter" data-key="${filterKey}" data-val="${escapeHtml(item.name)}" type="button">
                <div class="rank-head">
                  <span>${escapeHtml(item.name)}</span>
                  <span class="rank-meta">${item.count} libros</span>
                </div>
                <div class="bar-track"><div class="bar-fill" style="width:${Math.round((item.count / max) * 100)}%"></div></div>
              </button>
            `
            )
            .join("")}
        </div>
      </div>
    `;
  };

  const dnaGrid = document.getElementById("tbr-dna-grid");
  dnaGrid.innerHTML = [
    renderRankCard("Géneros en tus estantes", "📚 TBR Géneros", analytics.top_genres || [], "filter-genre"),
    renderRankCard("Tonos pendientes", "✨ TBR Tonos", analytics.top_tones || [], "filter-tone"),
    renderRankCard("Ritmos disponibles", "⚡ TBR Ritmos", analytics.top_paces || [], "filter-pace"),
    renderRankCard("Paleta de portadas", "🎨 TBR Colores", analytics.top_colors || [], "filter-color"),
  ].join("");

  dnaGrid.querySelectorAll(".btn-jump-filter").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-key");
      const val = btn.getAttribute("data-val");
      ["filter-genre", "filter-tone", "filter-pace", "filter-color"].forEach((id) => {
        document.getElementById(id).value = id === key ? val : "";
      });
      switchView("cocktail");
      renderTbrGrid();
    });
  });
}

function switchView(view) {
  state.activeView = view;
  document.getElementById("tab-oracle").classList.toggle("active", view === "oracle");
  document.getElementById("tab-cocktail").classList.toggle("active", view === "cocktail");
  document.getElementById("tab-compare").classList.toggle("active", view === "compare");
  document.getElementById("tab-shelf").classList.toggle("active", view === "shelf");

  document.getElementById("oracle-view").classList.toggle("hidden", view !== "oracle");
  document.getElementById("cocktail-view").classList.toggle("hidden", view !== "cocktail");
  document.getElementById("compare-view").classList.toggle("hidden", view !== "compare");
  document.getElementById("shelf-view").classList.toggle("hidden", view !== "shelf");

  if (view === "cocktail") renderTbrGrid();
  if (view === "compare") renderCompareGrid();
  if (view === "shelf") renderShelfView();
}

async function fetchLibrary(forceSync = false) {
  const loading = document.getElementById("loading-view");
  const errorView = document.getElementById("error-view");
  const syncBtn = document.getElementById("btn-sync");

  syncBtn.disabled = true;
  if (!state.library) {
    loading.classList.remove("hidden");
    errorView.classList.add("hidden");
  }

  try {
    const res = await fetch(forceSync ? "/api/sync" : "/api/library", {
      method: forceSync ? "POST" : "GET",
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    state.library = data;
    state.autoResyncedExpired = false;
    loading.classList.add("hidden");
    errorView.classList.add("hidden");

    const syncedAt = data.synced_at ? new Date(data.synced_at).toLocaleString("es-ES") : "Recién sincronizado";
    document.getElementById("sync-status").textContent = `${data.stats.total} libros en tu librería · ${syncedAt}`;

    renderReadingStrip(data.reading_books);
    renderRefSelect(document.getElementById("ref-search").value);
    populateCocktailFacets();
    renderTbrGrid();
    renderCompareBadge();
    renderShelfView();
    switchView(state.activeView);
  } catch (err) {
    loading.classList.add("hidden");
    errorView.classList.remove("hidden");
    document.getElementById("error-message").textContent = err.message || String(err);
  } finally {
    syncBtn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("tab-oracle").addEventListener("click", () => switchView("oracle"));
  document.getElementById("tab-cocktail").addEventListener("click", () => switchView("cocktail"));
  document.getElementById("tab-compare").addEventListener("click", () => switchView("compare"));
  document.getElementById("tab-shelf").addEventListener("click", () => switchView("shelf"));

  document.getElementById("btn-theme").addEventListener("click", () => setTheme(state.themeIndex + 1));
  document.getElementById("btn-sync").addEventListener("click", () => fetchLibrary(true));
  document.getElementById("btn-retry").addEventListener("click", () => fetchLibrary(true));

  document.getElementById("ref-search").addEventListener("input", (e) => renderRefSelect(e.target.value));
  document.getElementById("ref-select").addEventListener("change", renderRefPreview);
  document.getElementById("btn-random-ref").addEventListener("click", () => {
    const books = state.library?.read_books || [];
    if (!books.length) return;
    const pick = books[Math.floor(Math.random() * books.length)];
    document.getElementById("ref-search").value = "";
    renderRefSelect("");
    document.getElementById("ref-select").value = pick.id;
    renderRefPreview();
  });

  document.querySelectorAll(".mode-tile").forEach((btn) => {
    btn.addEventListener("click", () => runRecommendMode(btn.getAttribute("data-mode")));
  });

  document.getElementById("btn-reopen-last").addEventListener("click", () => {
    if (state.currentResult?.ok) {
      openRevealModal(state.currentResult, false);
    }
  });

  document.getElementById("btn-clear-discards").addEventListener("click", () => {
    state.discardedIds.clear();
    updateDiscardStatus();
  });

  document.getElementById("btn-gemini-atmosphere").addEventListener("click", () => {
    runGeminiMode("atmosphere");
  });

  document.getElementById("mood-form").addEventListener("submit", (e) => {
    e.preventDefault();
    runGeminiMode("mood", document.getElementById("mood-input").value);
  });

  document.querySelectorAll(".chip-btn").forEach((chip) => {
    chip.addEventListener("click", () => {
      const mood = chip.getAttribute("data-mood");
      document.getElementById("mood-input").value = mood;
      runGeminiMode("mood", mood);
    });
  });

  ["tbr-search", "filter-genre", "filter-tone", "filter-pace", "filter-color", "filter-pages", "chk-english", "chk-unfinished", "chk-standalone"].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener(el.tagName === "INPUT" && el.type === "search" ? "input" : "change", renderTbrGrid);
  });

  document.getElementById("btn-reset-filters").addEventListener("click", () => {
    document.getElementById("tbr-search").value = "";
    ["filter-genre", "filter-tone", "filter-pace", "filter-color", "filter-pages"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    ["chk-english", "chk-unfinished", "chk-standalone"].forEach((id) => {
      document.getElementById(id).checked = false;
    });
    renderTbrGrid();
  });

  document.getElementById("btn-cocktail-pick").addEventListener("click", () => {
    runRecommendMode("cocktail", getCocktailFilters());
  });

  document.getElementById("btn-start-duel").addEventListener("click", startDuel);
  document.getElementById("btn-clear-compare").addEventListener("click", () => {
    state.shortlist = [];
    state.duel = null;
    saveShortlist();
    renderDuelArena();
    renderCompareGrid();
    renderTbrGrid();
  });

  document.getElementById("btn-close-reveal").addEventListener("click", closeRevealModal);
  document.getElementById("reveal-modal").addEventListener("click", (e) => {
    if (e.target.id === "reveal-modal") closeRevealModal();
  });

  document.getElementById("btn-close-png-modal").addEventListener("click", () => {
    document.getElementById("png-modal").classList.add("hidden");
  });
  document.getElementById("png-modal").addEventListener("click", (e) => {
    if (e.target.id === "png-modal") document.getElementById("png-modal").classList.add("hidden");
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!document.getElementById("png-modal").classList.contains("hidden")) {
        document.getElementById("png-modal").classList.add("hidden");
      } else if (!document.getElementById("reveal-modal").classList.contains("hidden")) {
        closeRevealModal();
      }
    }
  });

  document.getElementById("btn-share-png").addEventListener("click", async () => {
    if (!state.lastPngFile || !navigator.share) return;
    try {
      await navigator.share({
        title: "Next Read · Mi próxima lectura",
        files: [state.lastPngFile],
      });
    } catch {
      // user cancelled
    }
  });

  fetchLibrary(false);
});
