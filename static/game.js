(() => {
  const ROWS = 10;
  const COLS = 20;
  const MIN_CELL = 22;
  const MAX_CELL = 44;
  const STORAGE_KEY = "worktable-layout-v1";
  const TAP_MAX_MOVE = 6;
  const DOUBLE_TAP_MS = 350;

  const ITEMS = [
    { id: "monitor", label: "Monitor", emoji: "🖥️", w: 6, h: 3, color: "#3b6fa0" },
    { id: "laptop", label: "Laptop", emoji: "💻", w: 4, h: 3, color: "#4a7fb5" },
    { id: "keyboard", label: "Keyboard", emoji: "⌨️", w: 5, h: 2, color: "#5ae0b1" },
    { id: "mouse", label: "Mouse", emoji: "🖱️", w: 2, h: 2, color: "#8be8c4" },
    { id: "mousepad", label: "Mouse pad", emoji: "▭", w: 4, h: 3, color: "#4a6178" },
    { id: "mug", label: "Mug", emoji: "☕", w: 2, h: 2, color: "#c98a4b" },
    { id: "notebook", label: "Notebook", emoji: "📓", w: 3, h: 2, color: "#c9584b" },
    { id: "lamp", label: "Lamp", emoji: "💡", w: 2, h: 3, color: "#e0c85a" },
    { id: "plant", label: "Plant", emoji: "🌱", w: 2, h: 2, color: "#5aa06a" },
    { id: "speaker-l", label: "Speaker", emoji: "🔊", w: 2, h: 2, color: "#8a7ae0" },
    { id: "speaker-r", label: "Speaker", emoji: "🔊", w: 2, h: 2, color: "#8a7ae0" },
    { id: "headphones", label: "Headphones", emoji: "🎧", w: 2, h: 2, color: "#e07ab0" },
  ];
  const ITEM_BY_ID = Object.fromEntries(ITEMS.map((item) => [item.id, item]));

  const grid = document.getElementById("grid");
  const gridWrap = document.getElementById("grid-wrap");
  const paletteList = document.getElementById("palette-list");
  const progressEl = document.getElementById("game-progress");
  const timerEl = document.getElementById("game-timer");
  const winBanner = document.getElementById("win-banner");
  const winTime = document.getElementById("win-time");

  let cellSize = 32;
  /** @type {Map<string, {col: number, row: number, rotated: boolean}>} */
  const placed = new Map();
  let startTime = null;
  let finished = false;
  let finishedElapsed = null;
  let lastTap = { id: null, time: 0 };
  let timerHandle = null;

  function dims(item, rotated) {
    return rotated ? { w: item.h, h: item.w } : { w: item.w, h: item.h };
  }

  function cellsOf(col, row, w, h) {
    const cells = [];
    for (let r = row; r < row + h; r++) for (let c = col; c < col + w; c++) cells.push(`${c},${r}`);
    return cells;
  }

  function isValidPlacement(col, row, w, h, excludeId) {
    if (col < 0 || row < 0 || col + w > COLS || row + h > ROWS) return false;
    for (const [id, p] of placed) {
      if (id === excludeId) continue;
      const other = ITEM_BY_ID[id];
      const { w: ow, h: oh } = dims(other, p.rotated);
      if (col < p.col + ow && col + w > p.col && row < p.row + oh && row + h > p.row) return false;
    }
    return true;
  }

  function computeCellSize() {
    const available = gridWrap.clientWidth - 16;
    cellSize = Math.max(MIN_CELL, Math.min(MAX_CELL, Math.floor(available / COLS)));
    grid.style.width = `${cellSize * COLS}px`;
    grid.style.height = `${cellSize * ROWS}px`;
    grid.style.backgroundSize = `${cellSize}px ${cellSize}px`;
  }

  function save() {
    const data = {
      startTime,
      finished,
      finishedElapsed,
      placed: [...placed].map(([id, p]) => ({ id, col: p.col, row: p.row, rotated: p.rotated })),
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  }

  function load() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const data = JSON.parse(raw);
      for (const entry of data.placed || []) {
        if (!ITEM_BY_ID[entry.id]) continue;
        placed.set(entry.id, { col: entry.col, row: entry.row, rotated: !!entry.rotated });
      }
      startTime = data.startTime || null;
      finished = !!data.finished;
      finishedElapsed = typeof data.finishedElapsed === "number" ? data.finishedElapsed : null;
    } catch {
      /* ignore corrupt save */
    }
  }

  function updateProgress() {
    progressEl.textContent = `${placed.size} / ${ITEMS.length} placed`;
    const done = placed.size === ITEMS.length;
    if (done && !finished) {
      finished = true;
      finishedElapsed = Math.round((Date.now() - (startTime || Date.now())) / 1000);
      if (timerHandle) {
        clearInterval(timerHandle);
        timerHandle = null;
      }
    } else if (!done) {
      finished = false;
      finishedElapsed = null;
    }
    winBanner.hidden = !finished;
    if (finished) winTime.textContent = formatTime(finishedElapsed);
  }

  function formatTime(totalSeconds) {
    const m = Math.floor(totalSeconds / 60);
    const s = totalSeconds % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function tickTimer() {
    if (!startTime) {
      timerEl.textContent = "0:00";
      return;
    }
    const elapsed = finished ? finishedElapsed : Math.round((Date.now() - startTime) / 1000);
    timerEl.textContent = formatTime(Math.max(0, elapsed));
  }

  function startTimerIfNeeded() {
    if (!startTime) startTime = Date.now();
    if (!timerHandle) timerHandle = setInterval(tickTimer, 1000);
  }

  function renderAll() {
    computeCellSize();
    renderPlacedItems();
    renderPalette();
    updateProgress();
    tickTimer();
    save();
  }

  function renderPlacedItems() {
    grid.querySelectorAll(".item").forEach((el) => el.remove());
    for (const [id, p] of placed) {
      const item = ITEM_BY_ID[id];
      const { w, h } = dims(item, p.rotated);
      const el = document.createElement("div");
      el.className = "item";
      el.dataset.id = id;
      el.style.left = `${p.col * cellSize}px`;
      el.style.top = `${p.row * cellSize}px`;
      el.style.width = `${w * cellSize}px`;
      el.style.height = `${h * cellSize}px`;
      el.style.background = item.color;
      el.innerHTML = `<span class="item-emoji">${item.emoji}</span><span>${item.label}</span>`;
      el.addEventListener("pointerdown", (e) => startInteraction(e, item, { type: "placed" }));
      grid.appendChild(el);
    }
  }

  function renderPalette() {
    paletteList.innerHTML = "";
    for (const item of ITEMS) {
      if (placed.has(item.id)) continue;
      const chip = document.createElement("div");
      chip.className = "palette-chip";
      chip.style.background = item.color;
      chip.innerHTML = `<span class="item-emoji">${item.emoji}</span><span>${item.label}</span>`;
      chip.addEventListener("pointerdown", (e) => startInteraction(e, item, { type: "palette" }));
      paletteList.appendChild(chip);
    }
  }

  function startInteraction(e, item, origin) {
    e.preventDefault();
    const startX = e.clientX;
    const startY = e.clientY;
    const pointerId = e.pointerId;
    const target = e.currentTarget;
    let dragging = false;
    let ghost = null;
    let rotated = origin.type === "placed" ? placed.get(item.id).rotated : false;
    let removedBackup = null;

    target.setPointerCapture(pointerId);

    function beginDrag() {
      dragging = true;
      if (origin.type === "placed") {
        removedBackup = placed.get(item.id);
        placed.delete(item.id);
        renderPlacedItems();
      }
      const { w, h } = dims(item, rotated);
      ghost = document.createElement("div");
      ghost.className = "ghost";
      ghost.style.width = `${w * cellSize}px`;
      ghost.style.height = `${h * cellSize}px`;
      ghost.style.background = item.color;
      ghost.innerHTML = `<span class="item-emoji">${item.emoji}</span><span>${item.label}</span>`;
      document.body.appendChild(ghost);
      positionGhost(e.clientX, e.clientY);
    }

    function currentCell(clientX, clientY) {
      const rect = grid.getBoundingClientRect();
      const { w, h } = dims(item, rotated);
      const left = clientX - rect.left - (w * cellSize) / 2;
      const top = clientY - rect.top - (h * cellSize) / 2;
      const col = Math.round(left / cellSize);
      const row = Math.round(top / cellSize);
      return { col, row, w, h, rect };
    }

    function positionGhost(clientX, clientY) {
      const { col, row, w, h, rect } = currentCell(clientX, clientY);
      const insideGrid = clientX >= rect.left && clientX <= rect.right && clientY >= rect.top && clientY <= rect.bottom;
      const valid = insideGrid && isValidPlacement(col, row, w, h, null);
      ghost.classList.toggle("invalid", !valid);
      ghost.style.left = `${clientX - (w * cellSize) / 2}px`;
      ghost.style.top = `${clientY - (h * cellSize) / 2}px`;
    }

    function onMove(ev) {
      const dx = ev.clientX - startX;
      const dy = ev.clientY - startY;
      if (!dragging && Math.hypot(dx, dy) > TAP_MAX_MOVE) beginDrag();
      if (dragging) positionGhost(ev.clientX, ev.clientY);
    }

    function onUp(ev) {
      target.releasePointerCapture(pointerId);
      target.removeEventListener("pointermove", onMove);
      target.removeEventListener("pointerup", onUp);
      target.removeEventListener("pointercancel", onCancel);

      if (!dragging) {
        handleTap(item, origin);
        return;
      }

      const rect = grid.getBoundingClientRect();
      const insideGrid = ev.clientX >= rect.left && ev.clientX <= rect.right && ev.clientY >= rect.top && ev.clientY <= rect.bottom;
      const { col, row, w, h } = currentCell(ev.clientX, ev.clientY);
      ghost.remove();

      if (insideGrid && isValidPlacement(col, row, w, h, null)) {
        placed.set(item.id, { col, row, rotated });
      } else if (origin.type === "placed" && removedBackup) {
        placed.set(item.id, removedBackup);
      }
      // dropped off-grid from the palette: simply stays unplaced

      if (placed.size > 0) startTimerIfNeeded();
      renderAll();
    }

    function onCancel() {
      target.releasePointerCapture(pointerId);
      target.removeEventListener("pointermove", onMove);
      target.removeEventListener("pointerup", onUp);
      target.removeEventListener("pointercancel", onCancel);
      if (ghost) ghost.remove();
      if (origin.type === "placed" && removedBackup && !placed.has(item.id)) {
        placed.set(item.id, removedBackup);
      }
      renderAll();
    }

    target.addEventListener("pointermove", onMove);
    target.addEventListener("pointerup", onUp);
    target.addEventListener("pointercancel", onCancel);
  }

  function handleTap(item, origin) {
    if (origin.type !== "placed") return;
    const now = Date.now();
    const isDoubleTap = lastTap.id === item.id && now - lastTap.time < DOUBLE_TAP_MS;
    lastTap = { id: item.id, time: now };
    if (!isDoubleTap) return;

    const p = placed.get(item.id);
    const rotated = !p.rotated;
    const { w, h } = dims(item, rotated);
    if (isValidPlacement(p.col, p.row, w, h, item.id)) {
      placed.set(item.id, { ...p, rotated });
      renderAll();
    }
  }

  function autoArrange() {
    for (const item of ITEMS) {
      if (placed.has(item.id)) continue;
      let done = false;
      for (const rotated of [false, true]) {
        const { w, h } = dims(item, rotated);
        for (let row = 0; row <= ROWS - h && !done; row++) {
          for (let col = 0; col <= COLS - w && !done; col++) {
            if (isValidPlacement(col, row, w, h, null)) {
              placed.set(item.id, { col, row, rotated });
              done = true;
            }
          }
        }
        if (done) break;
      }
    }
    if (placed.size > 0) startTimerIfNeeded();
    renderAll();
  }

  function resetLayout() {
    placed.clear();
    startTime = null;
    finished = false;
    if (timerHandle) {
      clearInterval(timerHandle);
      timerHandle = null;
    }
    localStorage.removeItem(STORAGE_KEY);
    renderAll();
  }

  document.getElementById("auto-arrange").addEventListener("click", autoArrange);
  document.getElementById("reset-layout").addEventListener("click", resetLayout);
  window.addEventListener("resize", () => {
    computeCellSize();
    renderPlacedItems();
  });

  load();
  if (placed.size > 0 && !finished) startTimerIfNeeded();
  renderAll();
})();
