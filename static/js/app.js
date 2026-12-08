const state = {
  config: null,
  presets: {},
  assets: [],
  rpc: {},
  preview: {},
  lastFocusedInput: null,
  presetEditMode: false,
  recentEvents: [],
  lastRpcStatus: "",
};

function logRecentEvent(text) {
  const now = new Date();
  const hhmm = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
  state.recentEvents.unshift({ text, time: hhmm });
  if (state.recentEvents.length > 3) state.recentEvents.length = 3;
  const list = document.getElementById("recent-activity-list");
  if (!list) return;
  list.innerHTML = "";
  state.recentEvents.forEach((ev) => {
    const li = document.createElement("li");
    li.className = "recent-item";
    li.innerHTML = `<span class="recent-item-text"></span><span class="recent-item-time">${ev.time}</span>`;
    li.querySelector(".recent-item-text").textContent = ev.text;
    list.appendChild(li);
  });
}

const DAYS_IT = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];
const APP_LOADED_AT = Date.now();

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  el.style.animation = "none";
  void el.offsetHeight;
  el.style.animation = "";
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 2600);
}

function applyUiTheme(theme) {
  const chosen = theme || "midnight-oled";
  document.documentElement.setAttribute("data-theme", chosen);
  const sel = document.getElementById("ui-theme-select");
  if (sel) sel.value = chosen;
  localStorage.setItem("rpc_ui_theme", chosen);
}

function applyBannerAppearance() {
  const banner = document.getElementById("pv-banner");
  if (!banner) return;
  const userBanner = state.rpc?.discord_user?.banner_url || "";
  const hex = state.rpc?.discord_user?.banner_color || "#5865f2";

  if (userBanner) {
    banner.style.backgroundImage = `url("${userBanner}")`;
    banner.style.backgroundColor = "transparent";
  } else {
    banner.style.backgroundImage = `linear-gradient(135deg, ${hex}, ${hex}aa)`;
    banner.style.backgroundColor = hex;
  }
}

function applyPreviewClanTag(tag, badgeUrl) {
  const el = document.getElementById("pv-clan-tag");
  if (!el) return;
  const clean = (tag || "").trim();
  if (clean) {
    el.innerHTML = "";
    if (badgeUrl) {
      const img = document.createElement("img");
      img.className = "discord-clan-icon";
      img.src = badgeUrl;
      img.alt = "";
      el.appendChild(img);
    }
    const span = document.createElement("span");
    span.textContent = clean;
    el.appendChild(span);
    el.classList.remove("hidden");
  } else {
    el.innerHTML = "";
    el.classList.add("hidden");
  }
}

function getBadgeSvg(badgeName) {
  const key = String(badgeName || "").toUpperCase();
  if (key.includes("NITRO")) {
    return {
      title: "Discord Nitro",
      svg: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M13.5 3.5a7.5 7.5 0 1 0 7 10.1H16a3.5 3.5 0 1 1-2.5-6h6.2a7.5 7.5 0 0 0-6.2-4.1z" fill="#b473f5"/><circle cx="13.5" cy="11" r="2.2" fill="#f47fff"/><path d="M2.5 8.5h5.5M4 12h3.5M2 15.5h6" stroke="#b473f5" stroke-width="1.8" stroke-linecap="round"/></svg>',
    };
  }
  if (key.includes("HYPESQUAD")) {
    return {
      title: badgeName,
      svg: '<svg width="14" height="14" viewBox="0 0 24 24" fill="#fbbf24"><path d="M12 2 4 7v10l8 5 8-5V7l-8-5zm0 4 4 2.5v5L12 16l-4-2.5v-5L12 6z"/></svg>',
    };
  }
  if (key.includes("DEVELOPER")) {
    return {
      title: badgeName,
      svg: '<svg width="14" height="14" viewBox="0 0 24 24" fill="#34d399"><path d="m8 17-5-5 5-5 1.4 1.4L5.8 12l3.6 3.6L8 17zm8 0-1.4-1.4 3.6-3.6-3.6-3.6L16 7l5 5-5 5z"/></svg>',
    };
  }
  if (key.includes("QUEST")) {
    return {
      title: badgeName,
      svg: '<svg width="14" height="14" viewBox="0 0 24 24" fill="#60a5fa"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3" fill="#18191c"/></svg>',
    };
  }
  return {
    title: badgeName,
    svg: '<svg width="14" height="14" viewBox="0 0 24 24" fill="#a78bfa"><circle cx="12" cy="12" r="7"/></svg>',
  };
}
function applyPreviewSubtitle(text) {
  const el = document.getElementById("pv-subtitle");
  if (!el) return;
  const clean = (text || "").trim();
  if (clean) {
    el.textContent = clean;
    el.classList.remove("hidden");
  } else {
    el.textContent = "";
    el.classList.add("hidden");
  }
}

function applyProfileEffect(preset, customUrl) {
  const layer = document.getElementById("pv-profile-effect");
  if (!layer) return;
  layer.className = "discord-profile-effect";
  layer.style.backgroundImage = "";

  const chosen = preset || "none";
  const sel = document.getElementById("profile-effect-select");
  if (sel) sel.value = chosen;

  if (chosen === "custom" && customUrl) {
    layer.style.backgroundImage = `url("${customUrl}")`;
  } else if (chosen !== "none" && chosen !== "custom") {
    layer.classList.add(`fx-${chosen}`);
  }
}

async function api(url, method = "GET", body = null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Autenticazione richiesta");
  }
  return res.json();
}

function formatTwo(n) {
  return String(Math.max(0, Math.floor(n))).padStart(2, "0");
}

function resolveVarsLocally(text) {
  if (!text) return "";
  const now = new Date();
  const hh = formatTwo(now.getHours());
  const mm = formatTwo(now.getMinutes());
  const dayIdx = (now.getDay() + 6) % 7;
  const uptime = state.rpc?.app_uptime || "0s";
  return text
    .replaceAll("{time}", `${hh}:${mm}`)
    .replaceAll("{uptime}", uptime)
    .replaceAll("{day}", DAYS_IT[dayIdx]);
}

function readActivityForm() {
  return {
    app_name: document.getElementById("app-name").value.trim(),
    details: document.getElementById("details").value,
    state: document.getElementById("state").value,
    large_image: document.getElementById("large-image").value.trim(),
    large_text: document.getElementById("large-text").value,
    small_image: document.getElementById("small-image").value.trim(),
    small_text: document.getElementById("small-text").value,
    timer_mode: document.getElementById("timer-mode").value,
    countdown_minutes: Number(document.getElementById("countdown-minutes").value) || 30,
    buttons: [
      {
        label: document.getElementById("btn1-label").value.trim(),
        url: document.getElementById("btn1-url").value.trim(),
      },
      {
        label: document.getElementById("btn2-label").value.trim(),
        url: document.getElementById("btn2-url").value.trim(),
      },
    ],
  };
}

function fillActivityForm(act) {
  document.getElementById("app-name").value = act.app_name || "";
  document.getElementById("details").value = act.details || "";
  document.getElementById("state").value = act.state || "";
  document.getElementById("large-image").value = act.large_image || "";
  document.getElementById("large-text").value = act.large_text || "";
  document.getElementById("small-image").value = act.small_image || "";
  document.getElementById("small-text").value = act.small_text || "";
  document.getElementById("timer-mode").value = act.timer_mode || "none";
  document.getElementById("countdown-minutes").value = act.countdown_minutes || 30;

  const btns = act.buttons || [];
  document.getElementById("btn1-label").value = btns[0]?.label || "";
  document.getElementById("btn1-url").value = btns[0]?.url || "";
  document.getElementById("btn2-label").value = btns[1]?.label || "";
  document.getElementById("btn2-url").value = btns[1]?.url || "";

  toggleCountdownVisibility();
  updateLivePreview();
}

function toggleCountdownVisibility() {
  const mode = document.getElementById("timer-mode").value;
  document.getElementById("countdown-wrap").classList.toggle("hidden", mode !== "countdown");
}

function resolvePreviewImageUrl(key) {
  if (!key) return null;
  if (/^https?:\/\//i.test(key)) return key;
  const normalized = key.trim().toLowerCase();
  const match = (state.assets || []).find(
    (a) => a.key.toLowerCase() === normalized || a.filename.toLowerCase() === normalized
  );
  return match ? match.url : null;
}

function updateLivePreview() {
  const act = readActivityForm();
  document.getElementById("pv-app-name").textContent = act.app_name || "Custom Activity";
  document.getElementById("pv-details").textContent = resolveVarsLocally(act.details);
  document.getElementById("pv-state").textContent = resolveVarsLocally(act.state);

  const largeWrap = document.getElementById("pv-large-img");
  const smallWrap = document.getElementById("pv-small-img");
  const imagesWrap = document.getElementById("pv-images-wrap");

  if (!act.large_image && !act.small_image) {
    imagesWrap.classList.add("hidden");
  } else {
    imagesWrap.classList.remove("hidden");
    largeWrap.title = resolveVarsLocally(act.large_text);
    const largeUrl = resolvePreviewImageUrl(act.large_image);
    if (largeUrl) {
      largeWrap.innerHTML = `<img src="${largeUrl}" alt="" />`;
    } else {
      largeWrap.innerHTML = `<span id="pv-large-key">${act.large_image ? act.large_image.slice(0, 10) : "APP"}</span>`;
    }

    if (act.small_image) {
      smallWrap.classList.remove("hidden");
      smallWrap.title = resolveVarsLocally(act.small_text);
      const smallUrl = resolvePreviewImageUrl(act.small_image);
      if (smallUrl) {
        smallWrap.innerHTML = `<img src="${smallUrl}" alt="" />`;
      } else {
        smallWrap.innerHTML = `<span id="pv-small-key">${act.small_image.slice(0, 2).toUpperCase()}</span>`;
      }
    } else {
      smallWrap.classList.add("hidden");
    }
  }

  const btnsWrap = document.getElementById("pv-buttons");
  btnsWrap.innerHTML = "";
  for (const btn of act.buttons) {
    if (btn.label && /^https?:\/\//i.test(btn.url)) {
      const a = document.createElement("a");
      a.className = "discord-btn-preview";
      a.textContent = btn.label;
      a.href = btn.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      btnsWrap.appendChild(a);
    }
  }

  updateTimerPreview();
}

function updateTimerPreview() {
  const mode = document.getElementById("timer-mode").value;
  const timerEl = document.getElementById("pv-timer");
  const timerRow = document.getElementById("pv-timer-row");
  const heroEl = document.getElementById("hero-timer-display");
  const nowSec = Math.floor(Date.now() / 1000);

  if (mode === "none") {
    timerEl.textContent = "";
    if (timerRow) timerRow.classList.add("hidden");
    if (heroEl) heroEl.textContent = "Spento";
    return;
  }

  if (timerRow) timerRow.classList.remove("hidden");
  if (mode === "elapsed") {
    const startTs = state.rpc?.timer_start_ts || Math.floor(APP_LOADED_AT / 1000);
    const diff = Math.max(0, nowSec - startTs);
    const totalH = Math.floor(diff / 3600);
    const m = Math.floor((diff % 3600) / 60);
    const s = diff % 60;
    const hmsFormatted = `${formatTwo(totalH)}:${formatTwo(m)}:${formatTwo(s)}`;
    timerEl.textContent = hmsFormatted;

    const d = Math.floor(diff / 86400);
    const h = Math.floor((diff % 86400) / 3600);
    if (heroEl) {
      heroEl.textContent = d > 0 ? `${d}g ${formatTwo(h)}:${formatTwo(m)}:${formatTwo(s)}` : hmsFormatted;
    }
  } else if (mode === "countdown") {
    const endTs = state.rpc?.timer_end_ts || nowSec + (Number(document.getElementById("countdown-minutes").value) || 30) * 60;
    const rem = Math.max(0, endTs - nowSec);
    const h = Math.floor(rem / 3600);
    const m = Math.floor((rem % 3600) / 60);
    const s = rem % 60;
    const formatted = h > 0
      ? `${formatTwo(h)}:${formatTwo(m)}:${formatTwo(s)}`
      : `${formatTwo(m)}:${formatTwo(s)}`;
    timerEl.textContent = `${formatted} rimanenti`;
    if (heroEl) heroEl.textContent = formatted;
  }
}

function renderStatus(rpc) {
  state.rpc = rpc || {};
  const badge = document.getElementById("status-badge");
  const text = document.getElementById("status-text");
  const pauseBtn = document.getElementById("btn-pause");

  badge.classList.remove("status-ok", "status-warn", "status-err");
  if (rpc.paused) {
    badge.classList.add("status-warn");
    pauseBtn.textContent = "Riprendi";
  } else if (rpc.connected) {
    badge.classList.add("status-ok");
    pauseBtn.textContent = "Pausa";
  } else if (rpc.last_error && rpc.client_id) {
    badge.classList.add("status-err");
    pauseBtn.textContent = "Pausa";
  } else {
    badge.classList.add("status-warn");
    pauseBtn.textContent = "Pausa";
  }

  text.textContent = rpc.status_message || "Disconnesso";
  const summaryPill = document.getElementById("summary-rpc-pill");
  if (summaryPill) {
    summaryPill.textContent = rpc.paused ? "In pausa" : rpc.connected ? "Connesso" : "In attesa";
  }
  const footerStatus = document.getElementById("footer-status");
  if (footerStatus) {
    footerStatus.textContent = rpc.status_message || "Disconnesso";
  }
  if (rpc.status_message && rpc.status_message !== state.lastRpcStatus) {
    state.lastRpcStatus = rpc.status_message;
    logRecentEvent(rpc.status_message);
  }
  renderDiscordProfileUser(rpc.discord_user, rpc.connected);
}

function renderDiscordProfileUser(user, connected) {
  const nameEl = document.getElementById("pv-username");
  const handleEl = document.getElementById("pv-handle");
  const avatarEl = document.getElementById("pv-avatar");
  const decoEl = document.getElementById("pv-avatar-deco");
  if (!nameEl || !handleEl || !avatarEl) return;

  if (!connected || !user) {
    nameEl.textContent = "In attesa di Discord...";
    handleEl.textContent = "@discord";
    avatarEl.innerHTML = '<span>DR</span>';
    if (decoEl) decoEl.classList.add("hidden");
    applyPreviewClanTag("", "");
    applyBannerAppearance();
    return;
  }

  const displayName = user.global_name || user.username || "Utente Discord";
  const handle = user.username ? `@${user.username}` : "@discord";
  nameEl.textContent = displayName;
  handleEl.textContent = handle;

  if (user.avatar_url) {
    avatarEl.innerHTML = `<img src="${user.avatar_url}" alt="${displayName}" />`;
  } else {
    const initials = displayName.slice(0, 2).toUpperCase();
    avatarEl.innerHTML = `<span>${initials}</span>`;
  }

  const decoUrl = user.avatar_decoration_url || "";
  if (decoEl) {
    if (decoUrl) {
      decoEl.src = decoUrl;
      decoEl.classList.remove("hidden");
    } else {
      decoEl.classList.add("hidden");
    }
  }

  applyPreviewClanTag(user.clan_tag || "", user.clan_badge_url || "");
  applyBannerAppearance();
}

function updateSummaryCard() {
  const heroPreset = document.getElementById("hero-active-preset");
  if (heroPreset) heroPreset.textContent = state.config?.active_preset || "Custom";

  const persistentEl = document.getElementById("summary-persistent");
  if (persistentEl) {
    persistentEl.textContent = state.config?.persistent_timer !== false ? "Attivo" : "Spento";
  }

  const rotEl = document.getElementById("summary-rotation");
  if (rotEl) {
    rotEl.textContent = state.config?.rotation?.enabled ? "Attiva" : "Spenta";
  }
}

function renderPresets() {
  const container = document.getElementById("preset-list");
  container.innerHTML = "";
  const active = state.config?.active_preset;

  Object.keys(state.presets).forEach((name) => {
    const pill = document.createElement("div");
    pill.className = `preset-pill ${active === name ? "active" : ""}`;

    const label = document.createElement("span");
    label.textContent = name;
    label.addEventListener("click", () => applyPreset(name));

    const del = document.createElement("button");
    del.className = "preset-del";
    del.type = "button";
    del.title = `Elimina ${name}`;
    del.textContent = "×";
    del.addEventListener("click", async (e) => {
      e.stopPropagation();
      const res = await api(`/api/presets/${encodeURIComponent(name)}`, "DELETE");
      if (res.ok) {
        state.presets = res.presets;
        renderPresets();
        renderRotationPresets();
        showToast(`Preset "${name}" eliminato`);
      }
    });

    pill.appendChild(label);
    if (state.presetEditMode) {
      pill.appendChild(del);
    }
    container.appendChild(pill);
  });
}

function renderRotationUI() {
  const rot = state.config?.rotation || {};
  document.getElementById("rotation-enabled").checked = Boolean(rot.enabled);
  document.getElementById("rotation-interval").value = rot.interval_seconds || 30;
  document.getElementById("rotation-mode").value = rot.mode || "items";
  toggleRotationPanels();

  const list = document.getElementById("rotation-items-list");
  list.innerHTML = "";
  (rot.items || []).forEach((item) => addRotationItemRow(item));

  renderRotationPresets();
}

function renderRotationPresets() {
  const container = document.getElementById("rotation-presets-list");
  container.innerHTML = "";
  const selected = new Set(state.config?.rotation?.preset_names || []);

  Object.keys(state.presets).forEach((name) => {
    const label = document.createElement("label");
    label.className = "checkbox";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = name;
    cb.checked = selected.has(name);
    const span = document.createElement("span");
    span.textContent = name;
    label.appendChild(cb);
    label.appendChild(span);
    container.appendChild(label);
  });
}

function addRotationItemRow(item = {}) {
  const list = document.getElementById("rotation-items-list");
  const row = document.createElement("div");
  row.className = "rotation-item";
  row.innerHTML = `
    <input type="text" class="rot-details" placeholder="Details" value="${(item.details || "").replaceAll('"', "&quot;")}" />
    <input type="text" class="rot-state" placeholder="State" value="${(item.state || "").replaceAll('"', "&quot;")}" />
    <button type="button" class="btn btn-danger btn-sm rot-remove">Rimuovi</button>
    <input type="text" class="rot-large" placeholder="Large Image Key" value="${(item.large_image || "").replaceAll('"', "&quot;")}" />
    <input type="text" class="rot-small" placeholder="Small Image Key" value="${(item.small_image || "").replaceAll('"', "&quot;")}" />
  `;
  row.querySelector(".rot-remove").addEventListener("click", () => row.remove());
  list.appendChild(row);
}

function toggleRotationPanels() {
  const mode = document.getElementById("rotation-mode").value;
  document.getElementById("rotation-items-panel").classList.toggle("hidden", mode !== "items");
  document.getElementById("rotation-presets-panel").classList.toggle("hidden", mode !== "presets");
}

async function applyPreset(name) {
  const res = await api("/api/presets/apply", "POST", { name });
  if (res.ok) {
    state.config.active_preset = res.active_preset;
    state.config.activity = res.activity;
    fillActivityForm(res.activity);
    renderPresets();
    updateSummaryCard();
    await refreshState();
    logRecentEvent(`Preset "${name}" attivato`);
    showToast(`Preset "${name}" attivato`);
  }
}

function populateGallerySelect(sel, current = "") {
  if (!sel) return;
  sel.innerHTML = '<option value="">Personalizzata...</option>';
  (state.assets || []).forEach((asset) => {
    const opt = document.createElement("option");
    const targetVal = asset.public_url || asset.key;
    opt.value = targetVal;
    opt.textContent = asset.public_url ? `${asset.key} (URL pronto)` : asset.key;
    if (current && (targetVal === current || asset.key === current)) opt.selected = true;
    sel.appendChild(opt);
  });
}

function syncQuickLargeSelect() {
  const sel = document.getElementById("quick-large-select");
  const current = document.getElementById("large-image").value.trim();
  populateGallerySelect(sel, current);
}

function renderAssetsGallery() {
  const gallery = document.getElementById("assets-gallery");
  const quickGrid = document.getElementById("quick-gallery-grid");
  gallery.innerHTML = "";
  if (quickGrid) quickGrid.innerHTML = "";
  syncQuickLargeSelect();

  if (!state.assets || state.assets.length === 0) {
    gallery.innerHTML = '<p class="hint">Nessuna immagine in <code>assets_custom/</code>. Caricane una per copiarne facilmente la Key.</p>';
    if (quickGrid) quickGrid.innerHTML = '<p class="hint">Nessuna immagine.</p>';
    return;
  }

  const currentLarge = document.getElementById("large-image").value.trim();

  state.assets.forEach((asset) => {
    if (quickGrid) {
      const targetVal = asset.public_url || asset.key;
      const isSelected = currentLarge === targetVal || currentLarge === asset.key;
      const qBtn = document.createElement("button");
      qBtn.type = "button";
      qBtn.className = `quick-thumb-btn ${isSelected ? "active" : ""}`;
      qBtn.title = `Usa "${asset.key}" come Large Image`;
      qBtn.innerHTML = `<img src="${asset.url}" alt="${asset.key}" />`;
      qBtn.addEventListener("click", () => {
        document.getElementById("large-image").value = targetVal;
        syncQuickLargeSelect();
        updateLivePreview();
        renderAssetsGallery();
        showToast(`Large Image: ${asset.key}`);
      });
      quickGrid.appendChild(qBtn);
    }
    const card = document.createElement("div");
    card.className = "asset-card";
    card.innerHTML = `
      <img class="asset-thumb" src="${asset.url}" alt="${asset.filename}" />
      <div class="asset-key" title="${asset.filename}">${asset.key}</div>
      <div class="asset-actions">
        <button type="button" class="btn btn-secondary btn-copy">Copia</button>
        <button type="button" class="btn btn-secondary btn-large">Large</button>
        <button type="button" class="btn btn-secondary btn-small">Small</button>
        <button type="button" class="btn btn-danger btn-del">×</button>
      </div>
    `;

    card.querySelector(".btn-copy").addEventListener("click", async () => {
      const val = asset.public_url || asset.key;
      await navigator.clipboard.writeText(val);
      showToast(asset.public_url ? "URL pubblico copiato" : `Key "${asset.key}" copiata`);
    });
    card.querySelector(".btn-large").addEventListener("click", () => {
      document.getElementById("large-image").value = asset.public_url || asset.key;
      updateLivePreview();
      showToast(asset.public_url ? "URL pubblico impostato (Large)" : `Key impostata (Large): ${asset.key}`);
    });
    card.querySelector(".btn-small").addEventListener("click", () => {
      document.getElementById("small-image").value = asset.public_url || asset.key;
      updateLivePreview();
      showToast(asset.public_url ? "URL pubblico impostato (Small)" : `Key impostata (Small): ${asset.key}`);
    });
    card.querySelector(".btn-del").addEventListener("click", async () => {
      const res = await api(`/api/assets/${encodeURIComponent(asset.filename)}`, "DELETE");
      if (res.ok) {
        state.assets = res.assets;
        renderAssetsGallery();
        updateLivePreview();
        showToast(`Immagine "${asset.filename}" eliminata`);
      }
    });

    gallery.appendChild(card);
  });
}

function renderProfiles() {
  const container = document.getElementById("profiles-list");
  if (!container) return;
  container.innerHTML = "";
  const profiles = state.config?.profiles || {};
  const activeName = state.config?.active_profile || "";

  Object.entries(profiles).forEach(([name, prof]) => {
    const isActive = name === activeName;
    const card = document.createElement("div");
    card.className = `profile-card ${isActive ? "active" : ""}`;

    const details = prof.activity?.details || prof.activity?.app_name || "Nessun dettaglio";
    const cid = prof.client_id || "Non impostato";

    card.innerHTML = `
      <div class="profile-info">
        <div class="profile-title-row">
          <span class="profile-name"></span>
          ${isActive ? '<span class="badge-active">Attivo</span>' : ""}
        </div>
        <div class="profile-meta"></div>
      </div>
      <div class="profile-actions">
        ${isActive ? "" : '<button type="button" class="btn btn-primary btn-sm btn-use-prof">Attiva</button>'}
        <button type="button" class="btn btn-danger btn-sm btn-del-prof">Elimina</button>
      </div>
    `;
    card.querySelector(".profile-name").textContent = name;
    card.querySelector(".profile-meta").textContent = `ID: ${cid} • ${details}`;

    const useBtn = card.querySelector(".btn-use-prof");
    if (useBtn) {
      useBtn.addEventListener("click", async () => {
        const res = await api("/api/profiles/switch", "POST", { name });
        if (res.ok) {
          await refreshState();
          showToast(`Profilo "${name}" attivato`);
        }
      });
    }

    card.querySelector(".btn-del-prof").addEventListener("click", async () => {
      const res = await api(`/api/profiles/${encodeURIComponent(name)}`, "DELETE");
      if (res.ok) {
        state.config.profiles = res.profiles;
        state.config.active_profile = res.active_profile;
        renderProfiles();
        showToast(`Profilo "${name}" eliminato`);
      }
    });

    container.appendChild(card);
  });
}

async function refreshState() {
  const data = await api("/api/state");
  state.config = data.config;
  state.presets = data.presets;
  state.assets = data.assets || [];
  renderStatus(data.rpc);

  const verEl = document.getElementById("app-version-badge");
  if (verEl && data.app_version) verEl.textContent = `v${data.app_version}`;
  const verMobileEl = document.getElementById("app-version-badge-mobile");
  if (verMobileEl && data.app_version) verMobileEl.textContent = `v${data.app_version}`;

  document.getElementById("client-id").value = data.config.client_id || "";
  document.getElementById("persistent-timer").checked = data.config.persistent_timer !== false;
  document.getElementById("keep-timer").checked = Boolean(data.config.keep_timer_on_preset_change);
  document.getElementById("autostart-toggle").checked = Boolean(data.autostart?.enabled);
  document.getElementById("autostart-toggle").disabled = !data.autostart?.supported;

  applyUiTheme(data.config.ui_theme || localStorage.getItem("rpc_ui_theme") || "midnight-oled");
  applyBannerAppearance();

  fillActivityForm(data.config.activity || {});
  renderPresets();
  renderProfiles();
  renderAssetsGallery();
  syncQuickLargeSelect();
  renderRotationUI();
  updateSummaryCard();
}

async function pollStatus() {
  try {
    const data = await api("/api/state");
    renderStatus(data.rpc);
    if (data.config?.rotation?.enabled) {
      state.config.active_preset = data.config.active_preset;
      renderPresets();
    }
  } catch {
    // Ignora errori temporanei di rete locale
  }
}

function switchTab(target) {
  const buttons = document.querySelectorAll(".tab-btn");
  const panels = document.querySelectorAll(".tab-panel");
  buttons.forEach((b) => b.classList.toggle("active", b.dataset.tab === target));
  panels.forEach((p) => p.classList.toggle("active", p.id === `tab-${target}`));
}

function bindTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
}

function bindEvents() {
  bindTabs();
  ["app-name", "details", "state", "large-image", "large-text", "small-image", "small-text", "timer-mode", "countdown-minutes", "btn1-label", "btn1-url", "btn2-label", "btn2-url"]
    .forEach((id) => {
      const el = document.getElementById(id);
      el.addEventListener("input", updateLivePreview);
      el.addEventListener("change", () => {
        toggleCountdownVisibility();
        updateLivePreview();
      });
      if (el.tagName === "INPUT") {
        el.addEventListener("focus", () => { state.lastFocusedInput = el; });
      }
    });

  document.querySelectorAll(".token-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = state.lastFocusedInput || document.getElementById("details");
      const token = btn.dataset.token;
      const start = target.selectionStart ?? target.value.length;
      const end = target.selectionEnd ?? target.value.length;
      target.value = target.value.slice(0, start) + token + target.value.slice(end);
      target.focus();
      updateLivePreview();
    });
  });

  document.getElementById("btn-save-client").addEventListener("click", async () => {
    const clientId = document.getElementById("client-id").value.trim();
    const res = await api("/api/client-id", "POST", { client_id: clientId, connect_now: true });
    if (res.app_name) {
      document.getElementById("app-name").value = res.app_name;
      if (state.config?.activity) state.config.activity.app_name = res.app_name;
      updateLivePreview();
    }
    renderStatus(res.rpc);
    showToast(res.app_name ? `Client ID salvato (${res.app_name}), connessione avviata` : "Client ID salvato, connessione avviata");
  });

  const setupModal = document.getElementById("setup-modal");
  document.getElementById("btn-open-setup")?.addEventListener("click", () => {
    setupModal?.classList.remove("hidden");
  });
  document.getElementById("btn-close-setup")?.addEventListener("click", () => {
    setupModal?.classList.add("hidden");
  });
  document.getElementById("btn-custom-setup")?.addEventListener("click", async () => {
    const clientId = document.getElementById("setup-client-id").value.trim();
    if (!clientId || !/^\d+$/.test(clientId)) {
      showToast("Inserisci un Application ID numerico valido");
      return;
    }
    const res = await api("/api/client-id", "POST", { client_id: clientId, connect_now: true });
    if (res.app_name) {
      document.getElementById("app-name").value = res.app_name;
      if (state.config?.activity) state.config.activity.app_name = res.app_name;
      updateLivePreview();
    }
    renderStatus(res.rpc);
    document.getElementById("client-id").value = clientId;
    setupModal?.classList.add("hidden");
    showToast("Profilo personalizzato connesso");
  });

  const applyActivity = async (triggerBtn = null) => {
    const currentClientId = document.getElementById("client-id").value.trim() || state.config?.client_id || "";
    if (!currentClientId) {
      showToast("Inserisci prima il tuo Application ID nella scheda Sistema");
      switchTab("system");
      document.getElementById("client-id")?.focus();
      return;
    }
    const activity = readActivityForm();
    const keepTimer = document.getElementById("keep-timer").checked;
    const res = await api("/api/activity", "POST", {
      activity,
      keep_timer_on_preset_change: keepTimer,
      reset_timer: false,
    });
    renderStatus(res.rpc);
    updateSummaryCard();
    if (triggerBtn) {
      const orig = triggerBtn.textContent;
      triggerBtn.textContent = "✓ Salvato su Discord";
      triggerBtn.classList.add("btn-saved");
      setTimeout(() => {
        triggerBtn.textContent = orig;
        triggerBtn.classList.remove("btn-saved");
      }, 1600);
    }
    logRecentEvent("Rich Presence aggiornata");
    showToast("Rich Presence aggiornata");
  };

  document.getElementById("btn-apply").addEventListener("click", (e) => applyActivity(e.currentTarget));
  document.getElementById("btn-apply-media").addEventListener("click", (e) => applyActivity(e.currentTarget));
  document.getElementById("btn-apply-timer").addEventListener("click", (e) => applyActivity(e.currentTarget));

  document.getElementById("btn-toggle-preset-edit").addEventListener("click", (e) => {
    state.presetEditMode = !state.presetEditMode;
    e.currentTarget.classList.toggle("btn-toggle-active", state.presetEditMode);
    e.currentTarget.textContent = state.presetEditMode ? "Fine" : "Modifica";
    renderPresets();
  });

  document.getElementById("btn-quick-reset").addEventListener("click", async () => {
    const res = await api("/api/timer/reset", "POST");
    if (res.rpc) renderStatus(res.rpc);
    updateTimerPreview();
    showToast("Timer resettato da zero");
  });

  document.getElementById("btn-go-timer").addEventListener("click", () => switchTab("timer"));
  document.getElementById("btn-go-media").addEventListener("click", () => switchTab("media"));

  document.getElementById("quick-large-select").addEventListener("change", (e) => {
    if (e.target.value) {
      document.getElementById("large-image").value = e.target.value;
      updateLivePreview();
    }
  });

  document.getElementById("large-image").addEventListener("input", syncQuickLargeSelect);

  document.getElementById("btn-reset-timer").addEventListener("click", async () => {
    const res = await api("/api/timer/reset", "POST");
    if (res.rpc) renderStatus(res.rpc);
    updateTimerPreview();
    showToast("Timer resettato da zero");
  });

  document.getElementById("persistent-timer").addEventListener("change", async (e) => {
    const res = await api("/api/timer/settings", "POST", {
      persistent_timer: e.target.checked,
      keep_timer_on_preset_change: document.getElementById("keep-timer").checked,
    });
    if (res.rpc) renderStatus(res.rpc);
    state.config.persistent_timer = e.target.checked;
    updateSummaryCard();
    updateLivePreview();
    showToast(e.target.checked ? "Timer persistente attivato" : "Timer persistente disattivato");
  });

  document.getElementById("asset-upload").addEventListener("change", async (e) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }
    const res = await fetch("/api/assets", { method: "POST", body: formData });
    const data = await res.json();
    e.target.value = "";
    if (data.ok) {
      state.assets = data.assets;
      renderAssetsGallery();
      updateLivePreview();
      logRecentEvent(`Caricate ${data.saved.length} immagini`);
      showToast(`Caricate ${data.saved.length} immagini in assets_custom/`);
    } else {
      showToast(data.error || "Errore durante il caricamento");
    }
  });

  document.getElementById("btn-pause").addEventListener("click", async () => {
    const endpoint = state.rpc?.paused ? "/api/rpc/resume" : "/api/rpc/pause";
    const res = await api(endpoint, "POST");
    renderStatus(res.rpc);
  });

  document.getElementById("btn-reconnect").addEventListener("click", async () => {
    const res = await api("/api/rpc/reconnect", "POST");
    renderStatus(res.rpc);
    showToast("Riconnessione richiesta");
  });

  const createModal = document.getElementById("create-preset-modal");
  const saveModal = document.getElementById("save-preset-modal");

  const closeCreateModal = () => createModal?.classList.add("hidden");
  const closeSaveModal = () => saveModal?.classList.add("hidden");

  document.getElementById("btn-create-preset").addEventListener("click", () => {
    document.getElementById("cp-name").value = "";
    document.getElementById("cp-app-name").value = "";
    document.getElementById("cp-details").value = "";
    document.getElementById("cp-state").value = "";
    document.getElementById("cp-large-image").value = "";
    document.getElementById("cp-btn1-label").value = "";
    document.getElementById("cp-btn1-url").value = "";
    document.getElementById("cp-btn2-label").value = "";
    document.getElementById("cp-btn2-url").value = "";
    populateGallerySelect(document.getElementById("cp-large-select"), "");
    createModal?.classList.remove("hidden");
    document.getElementById("cp-name").focus();
  });

  document.getElementById("cp-large-select").addEventListener("change", (e) => {
    if (e.target.value) {
      document.getElementById("cp-large-image").value = e.target.value;
    }
  });

  document.getElementById("btn-close-create-preset").addEventListener("click", closeCreateModal);
  document.getElementById("btn-cancel-create-preset").addEventListener("click", closeCreateModal);

  document.getElementById("btn-submit-create-preset").addEventListener("click", async () => {
    const name = document.getElementById("cp-name").value.trim();
    if (!name) {
      showToast("Inserisci un nome per il preset");
      document.getElementById("cp-name").focus();
      return;
    }
    const activity = {
      app_name: document.getElementById("cp-app-name").value.trim(),
      details: document.getElementById("cp-details").value,
      state: document.getElementById("cp-state").value,
      large_image: document.getElementById("cp-large-image").value.trim(),
      large_text: "",
      small_image: "",
      small_text: "",
      timer_mode: "elapsed",
      countdown_minutes: 30,
      buttons: [
        {
          label: document.getElementById("cp-btn1-label").value.trim(),
          url: document.getElementById("cp-btn1-url").value.trim(),
        },
        {
          label: document.getElementById("cp-btn2-label").value.trim(),
          url: document.getElementById("cp-btn2-url").value.trim(),
        },
      ],
    };
    const res = await api("/api/presets", "POST", { name, activity });
    if (res.ok) {
      state.presets = res.presets;
      renderRotationPresets();
      closeCreateModal();
      await applyPreset(res.active_preset);
      showToast(`Preset "${res.active_preset}" creato`);
    }
  });

  document.getElementById("btn-save-preset").addEventListener("click", () => {
    const input = document.getElementById("sp-name");
    input.value = state.config?.active_preset || "Nuovo Preset";
    saveModal?.classList.remove("hidden");
    input.focus();
    input.select();
  });

  document.getElementById("btn-close-save-preset").addEventListener("click", closeSaveModal);
  document.getElementById("btn-cancel-save-preset").addEventListener("click", closeSaveModal);

  document.getElementById("btn-submit-save-preset").addEventListener("click", async () => {
    const name = document.getElementById("sp-name").value.trim();
    if (!name) {
      showToast("Inserisci un nome per il preset");
      document.getElementById("sp-name").focus();
      return;
    }
    const activity = readActivityForm();
    const res = await api("/api/presets", "POST", { name, activity });
    if (res.ok) {
      state.presets = res.presets;
      state.config.active_preset = res.active_preset;
      renderPresets();
      renderRotationPresets();
      closeSaveModal();
      showToast(`Preset "${res.active_preset}" salvato`);
    }
  });

  document.getElementById("rotation-mode").addEventListener("change", toggleRotationPanels);
  document.getElementById("btn-add-rotation-item").addEventListener("click", () => addRotationItemRow());

  document.getElementById("btn-save-rotation").addEventListener("click", async () => {
    const items = Array.from(document.querySelectorAll("#rotation-items-list .rotation-item")).map((row) => ({
      details: row.querySelector(".rot-details").value,
      state: row.querySelector(".rot-state").value,
      large_image: row.querySelector(".rot-large").value.trim(),
      small_image: row.querySelector(".rot-small").value.trim(),
    }));
    const presetNames = Array.from(document.querySelectorAll("#rotation-presets-list input:checked")).map((cb) => cb.value);

    const payload = {
      enabled: document.getElementById("rotation-enabled").checked,
      interval_seconds: Math.max(15, Number(document.getElementById("rotation-interval").value) || 30),
      mode: document.getElementById("rotation-mode").value,
      items,
      preset_names: presetNames,
    };

    const res = await api("/api/rotation", "POST", payload);
    if (res.ok) {
      state.config.rotation = payload;
      updateSummaryCard();
      showToast(payload.enabled ? "Rotazione dinamica attivata" : "Rotazione salvata (disattiva)");
    }
  });

  document.getElementById("autostart-toggle").addEventListener("change", async (e) => {
    const res = await api("/api/autostart", "POST", { enabled: e.target.checked });
    if (res.ok) {
      showToast(res.enabled ? "Avvio automatico abilitato" : "Avvio automatico disabilitato");
    } else {
      e.target.checked = !e.target.checked;
      showToast("Impossibile modificare l'avvio automatico");
    }
  });

  document.getElementById("ui-theme-select").addEventListener("change", async (e) => {
    const theme = e.target.value;
    applyUiTheme(theme);
    await api("/api/ui-prefs", "POST", { ui_theme: theme });
    showToast(`Tema "${e.target.options[e.target.selectedIndex].text}" applicato`);
  });

  document.getElementById("btn-sync-discord").addEventListener("click", async () => {
    const res = await api("/api/discord-user/sync", "POST");
    if (res.rpc) {
      renderStatus(res.rpc);
    }
    if (res.ok) {
      logRecentEvent(res.message || "Cosmetici sincronizzati");
    }
    showToast(res.message || (res.ok ? "Profilo sincronizzato" : "Errore sincronizzazione"));
  });

  const logoutBtn = document.getElementById("btn-logout");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      await fetch("/api/auth/logout", { method: "POST" });
      window.location.href = "/login";
    });
  }

  document.getElementById("btn-save-profile").addEventListener("click", async () => {
    const name = document.getElementById("profile-name-input").value.trim();
    if (!name) {
      showToast("Inserisci un nome per il profilo");
      return;
    }
    const cid = document.getElementById("profile-client-input").value.trim() || document.getElementById("client-id").value.trim();
    const res = await api("/api/profiles", "POST", {
      name,
      client_id: cid,
      active_preset: state.config?.active_preset || "Custom",
      activity: readActivityForm(),
    });
    if (res.ok) {
      state.config.profiles = res.profiles;
      state.config.active_profile = res.active_profile;
      document.getElementById("profile-name-input").value = "";
      document.getElementById("profile-client-input").value = "";
      renderProfiles();
      showToast(`Profilo "${name}" salvato`);
    }
  });

  document.getElementById("btn-snapshot-profile").addEventListener("click", async () => {
    const name = window.prompt("Nome del profilo da salvare:", state.config?.active_profile || "Nuovo Profilo");
    if (!name || !name.trim()) return;
    const res = await api("/api/profiles", "POST", {
      name: name.trim(),
      client_id: document.getElementById("client-id").value.trim(),
      active_preset: state.config?.active_preset || "Custom",
      activity: readActivityForm(),
    });
    if (res.ok) {
      state.config.profiles = res.profiles;
      state.config.active_profile = res.active_profile;
      renderProfiles();
      showToast(`Profilo "${res.active_profile}" salvato`);
    }
  });

  const updateModal = document.getElementById("update-modal");
  document.getElementById("btn-close-update").addEventListener("click", () => {
    updateModal.classList.add("hidden");
  });
  const startOneClickUpdate = async (downloadUrl, bodyEl) => {
    bodyEl.innerHTML = `
      <div class="update-progress-wrap">
        <p id="update-progress-msg">Download aggiornamento in corso...</p>
        <div class="update-progress-track">
          <div id="update-progress-bar" class="update-progress-bar" style="width: 5%"></div>
        </div>
        <span class="ice-pill" id="update-progress-pct">0%</span>
      </div>
    `;
    const startRes = await api("/api/install-update", "POST", { download_url: downloadUrl });
    if (!startRes.ok) {
      bodyEl.innerHTML = `<p>${startRes.error || "Impossibile avviare l'aggiornamento."}</p>`;
      return;
    }

    const msgEl = document.getElementById("update-progress-msg");
    const barEl = document.getElementById("update-progress-bar");
    const pctEl = document.getElementById("update-progress-pct");

    const timer = setInterval(async () => {
      try {
        const prog = await api("/api/update-progress");
        if (msgEl && prog.message) msgEl.textContent = prog.message;
        const pct = Number(prog.percent || 0);
        if (barEl) barEl.style.width = `${Math.max(5, pct)}%`;
        if (pctEl) pctEl.textContent = `${pct}%`;

        if (prog.status === "error") {
          clearInterval(timer);
        } else if (prog.status === "installing") {
          clearInterval(timer);
          if (msgEl) msgEl.textContent = "Installazione silenziosa... L'app si riaprirà automaticamente.";
        }
      } catch {
        clearInterval(timer);
        if (msgEl) msgEl.textContent = "Installazione in corso... Riavvio automatico tra pochi secondi.";
        if (barEl) barEl.style.width = "100%";
        if (pctEl) pctEl.textContent = "100%";
      }
    }, 350);
  };

  const openUpdateCheck = async () => {
    const body = document.getElementById("update-body");
    body.innerHTML = "<p>Controllo aggiornamenti in corso...</p>";
    updateModal.classList.remove("hidden");
    try {
      const res = await api("/api/check-update");
      if (res.update_available) {
        body.innerHTML = `
          <p>Versione attuale: <strong>v${res.current_version}</strong></p>
          <p>Nuova versione disponibile: <strong>v${res.latest_version}</strong></p>
          ${res.notes ? `<div class="update-notes"></div>` : ""}
          ${res.download_url ? `<button id="btn-install-update" class="btn btn-primary" type="button">Aggiorna Ora</button>` : ""}
        `;
        const notesEl = body.querySelector(".update-notes");
        if (notesEl) notesEl.textContent = res.notes;
        const installBtn = document.getElementById("btn-install-update");
        if (installBtn) {
          installBtn.addEventListener("click", () => startOneClickUpdate(res.download_url, body));
        }
      } else {
        body.innerHTML = `
          <p>Versione attuale: <strong>v${res.current_version}</strong></p>
          <p>${res.message || "Stai già usando l'ultima versione disponibile."}</p>
        `;
      }
    } catch {
      body.innerHTML = "<p>Impossibile verificare gli aggiornamenti in questo momento.</p>";
    }
  };
  document.getElementById("btn-check-update").addEventListener("click", openUpdateCheck);
  const mobileUpdateBtn = document.getElementById("btn-check-update-mobile");
  if (mobileUpdateBtn) mobileUpdateBtn.addEventListener("click", openUpdateCheck);
}

document.addEventListener("DOMContentLoaded", async () => {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  bindEvents();
  await refreshState();
  setInterval(updateTimerPreview, 1000);
  setInterval(pollStatus, 5000);
});
