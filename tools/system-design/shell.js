/* ==========================================================================
   Shared Shell, Theme Manager & Study Progress Store (localStorage)
   Works offline on file:// and http:// with zero external dependencies.
   ========================================================================== */

(function () {
  const STORAGE_KEY = "ppc_sysdesign_progress_v1";
  const THEME_KEY = "ppc_sysdesign_theme";

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      return {
        mastered: Array.isArray(parsed.mastered) ? parsed.mastered : [],
        bookmarks: Array.isArray(parsed.bookmarks) ? parsed.bookmarks : [],
        notes: parsed.notes && typeof parsed.notes === "object" ? parsed.notes : {}
      };
    } catch (_) {
      return { mastered: [], bookmarks: [], notes: {} };
    }
  }

  function saveState(state) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (_) {}
    updateGlobalProgressUI();
  }

  function isMastered(id) {
    return loadState().mastered.includes(id);
  }

  function toggleMastered(id) {
    const st = loadState();
    const idx = st.mastered.indexOf(id);
    if (idx === -1) st.mastered.push(id);
    else st.mastered.splice(idx, 1);
    saveState(st);
    return idx === -1;
  }

  function isBookmarked(id) {
    return loadState().bookmarks.includes(id);
  }

  function toggleBookmark(id) {
    const st = loadState();
    const idx = st.bookmarks.indexOf(id);
    if (idx === -1) st.bookmarks.push(id);
    else st.bookmarks.splice(idx, 1);
    saveState(st);
    return idx === -1;
  }

  function getNote(id) {
    return loadState().notes[id] || "";
  }

  function setNote(id, text) {
    const st = loadState();
    if (text && text.trim()) st.notes[id] = text;
    else delete st.notes[id];
    saveState(st);
  }

  function resetProgress() {
    saveState({ mastered: [], bookmarks: [], notes: {} });
  }

  /* Theme handling */
  function applySavedTheme() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      if (saved === "dark" || saved === "light") {
        document.documentElement.setAttribute("data-theme", saved);
      }
    } catch (_) {}
  }

  function toggleTheme() {
    const root = document.documentElement;
    const current = root.getAttribute("data-theme");
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDark = current ? current === "dark" : prefersDark;
    const next = isDark ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch (_) {}
    const btn = document.getElementById("sd-theme-toggle");
    if (btn) btn.textContent = next === "dark" ? "☀ Light" : "☾ Dark";
    window.dispatchEvent(new CustomEvent("sd-themechange", { detail: { theme: next } }));
  }

  applySavedTheme();

  function updateGlobalProgressUI() {
    const st = loadState();
    const total = 60;
    const count = st.mastered.length;
    const pct = Math.round((count / total) * 100);
    const labelEl = document.getElementById("sd-progress-text");
    const barEl = document.getElementById("sd-progress-bar");
    if (labelEl) labelEl.textContent = count + " / " + total + " mastered";
    if (barEl) barEl.style.width = pct + "%";
    window.dispatchEvent(new CustomEvent("sd-progresschange", { detail: st }));
  }

  function mountShell(activePage) {
    if (!document.querySelector('link[rel="icon"]')) {
      const icon = document.createElement("link");
      icon.rel = "icon";
      icon.href = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%231d5bbf'/><text x='16' y='21' text-anchor='middle' font-family='monospace' font-weight='bold' font-size='14' fill='white'>SD</text></svg>";
      document.head.appendChild(icon);
    }
    const host = document.getElementById("sd-topbar");
    if (!host) return;
    const pages = [
      { id: "overview", href: "index.html", label: "1. Architecture Hub" },
      { id: "simulator", href: "simulator.html", label: "2. Live LB Simulator" },
      { id: "chapters", href: "chapters.html", label: "3. All 60 Scenarios" },
      { id: "stack", href: "code-stack.html", label: "4. Stack Blueprints" },
      { id: "drill", href: "interview-mode.html", label: "5. Interview Drill" }
    ];

    const root = document.documentElement;
    const current = root.getAttribute("data-theme");
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDark = current ? current === "dark" : prefersDark;

    host.innerHTML =
      '<header class="topbar">' +
      '  <div class="topbar-inner">' +
      '    <a class="brand-link" href="index.html">' +
      '      <span class="brand-mark">SD</span>' +
      '      <span>System Design Handbook <span class="brand-sub">· AWS · React · Node · Python · MySQL</span></span>' +
      '    </a>' +
      '    <nav class="nav-links" aria-label="Primary sections">' +
      pages
        .map(function (p) {
          return (
            '<a href="' +
            p.href +
            '" id="nav-' +
            p.id +
            '" class="' +
            (p.id === activePage ? "active" : "") +
            '">' +
            p.label +
            "</a>"
          );
        })
        .join("") +
      "    </nav>" +
      '    <div class="nav-actions">' +
      '      <a href="chapters.html" class="progress-pill" title="Track your mastery across all 60 scenario questions">' +
      '        <span class="progress-mini-bar"><span id="sd-progress-bar" style="width:0%"></span></span>' +
      '        <span id="sd-progress-text">0 / 60 mastered</span>' +
      "      </a>" +
      '      <button type="button" class="btn btn-sm" id="sd-theme-toggle" aria-label="Toggle color theme">' +
      (isDark ? "☀ Light" : "☾ Dark") +
      "      </button>" +
      "    </div>" +
      "  </div>" +
      "</header>";

    const themeBtn = document.getElementById("sd-theme-toggle");
    if (themeBtn) themeBtn.addEventListener("click", toggleTheme);
    updateGlobalProgressUI();
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function copyText(text, btnEl) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        flashCopied(btnEl);
      });
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      flashCopied(btnEl);
    }
  }

  function flashCopied(btnEl) {
    if (!btnEl) return;
    const prev = btnEl.textContent;
    btnEl.textContent = "✓ Copied";
    setTimeout(function () {
      btnEl.textContent = prev;
    }, 1400);
  }

  window.SDShell = {
    loadState: loadState,
    isMastered: isMastered,
    toggleMastered: toggleMastered,
    isBookmarked: isBookmarked,
    toggleBookmark: toggleBookmark,
    getNote: getNote,
    setNote: setNote,
    resetProgress: resetProgress,
    mountShell: mountShell,
    escapeHtml: escapeHtml,
    copyText: copyText,
    updateGlobalProgressUI: updateGlobalProgressUI
  };
})();
