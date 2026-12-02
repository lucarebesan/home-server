class ReolinkFtpGallery extends HTMLElement {
  setConfig(config) {
    if (!Array.isArray(config.cameras) || !config.cameras.length) {
      throw new Error("Configure at least one Reolink camera");
    }
    this._config = config;
    const query = new URLSearchParams(window.location.search);
    this._requestedClip = { camera: query.get("camera"), clip: query.get("clip") };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
    this._start();
  }

  set hass(hass) {
    this._hass = hass;
    this._start();
    this._refreshPreviews(false);
  }

  connectedCallback() {
    if (!this._previewTimer) this._previewTimer = setInterval(() => this._refreshPreviews(true), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._previewTimer);
    this._previewTimer = null;
  }

  getCardSize() {
    return 12;
  }

  _start() {
    if (!this._hass || !this._config || this._started) return;
    this._started = true;
    for (const camera of this._config.cameras) this._loadCamera(camera);
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        .grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; padding:10px; align-items:start; }
        ha-card { padding:12px; min-width:0; }
        .head { display:grid; grid-template-columns:minmax(0,140px) minmax(0,1fr);
          align-items:start; gap:10px; margin-bottom:8px; }
        .camera-info { grid-column:2; display:flex; flex-direction:column; align-items:flex-end;
          gap:5px; text-align:right; }
        h2 { font-size:1.4rem; line-height:1.2; margin:0; overflow-wrap:anywhere; }
        button, a, select { font:inherit; border:1px solid var(--divider-color); border-radius:8px;
          padding:8px; background:var(--card-background-color); color:var(--primary-text-color);
          cursor:pointer; }
        button:hover, a:hover, select:hover { border-color:var(--primary-color); }
        .clip-list { display:flex; flex-direction:column; gap:4px; }
        .refresh { padding:3px 7px; }
        .preview { display:block; width:100%; aspect-ratio:16/9; object-fit:cover;
          border-radius:8px; background:#111; }
        .preview[hidden] { display:none; }
        .clip { display:flex; align-items:center; gap:8px; text-align:left; width:100%; overflow-wrap:anywhere; }
        .clip-date { flex:1; min-width:0; }
        .history { width:100%; min-width:0; box-sizing:border-box; }
        .status { color:var(--secondary-text-color); font-size:.85rem; margin:8px 0; }
        dialog { border:0; border-radius:12px; padding:16px; width:min(92vw,960px);
          max-height:90vh; background:var(--card-background-color); color:var(--primary-text-color); }
        dialog::backdrop { background:rgba(0,0,0,.8); }
        .dialog-head { display:flex; align-items:center; gap:12px; margin-bottom:10px; }
        .dialog-head strong { flex:1; }
        video { width:100%; max-height:70vh; background:#000; border-radius:8px; }
        .download { display:inline-block; margin-top:8px; text-decoration:none; }
        @media (max-width:1100px) { .grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
        @media (max-width:650px) { .grid { grid-template-columns:1fr; } }
      </style>
      <div class="grid"></div>
      <dialog><div class="dialog-head"><strong></strong><button class="close" type="button">Chiudi</button></div>
        <div class="dialog-body"></div></dialog>`;
    this._dialog = this.shadowRoot.querySelector("dialog");
    this.shadowRoot.querySelector(".close").addEventListener("click", () => this._dialog.close());
    this._dialog.addEventListener("close", () => {
      const video = this._dialog.querySelector("video");
      if (video) { video.pause(); video.removeAttribute("src"); video.load(); }
      this._dialog.querySelector(".dialog-body").replaceChildren();
    });
    const grid = this.shadowRoot.querySelector(".grid");
    this._panels = new Map();
    this._previews = new Map();
    for (const camera of this._config.cameras) {
      const card = document.createElement("ha-card");
      const head = document.createElement("div");
      head.className = "head";
      const info = document.createElement("div");
      info.className = "camera-info";
      const title = document.createElement("h2");
      title.textContent = camera.name;
      const refresh = document.createElement("button");
      refresh.type = "button";
      refresh.className = "refresh";
      refresh.textContent = "↻";
      refresh.setAttribute("aria-label", `Aggiorna ${camera.name}`);
      refresh.addEventListener("click", () => this._loadCamera(camera));
      info.append(title);
      if (camera.folder) info.append(refresh);
      const preview = document.createElement("img");
      preview.className = "preview";
      preview.alt = `Anteprima in diretta ${camera.name}`;
      preview.decoding = "async";
      preview.hidden = true;
      head.append(preview, info);
      const list = document.createElement("div");
      list.className = "clip-list";
      card.append(head, list);
      grid.append(card);
      this._panels.set(camera, { list, folder: camera.folder, request: 0 });
      if (camera.entity) this._previews.set(camera.entity, preview);
    }
  }

  _refreshPreviews(force) {
    if (!this._hass || !this._previews) return;
    for (const [entityId, preview] of this._previews) {
      const url = this._hass.states[entityId]?.attributes?.entity_picture;
      if (!url) { preview.hidden = true; continue; }
      if (force || preview.dataset.baseUrl !== url) {
        preview.dataset.baseUrl = url;
        preview.src = url + (url.includes("?") ? "&" : "?") + "reolink_refresh=" + Date.now();
        preview.hidden = false;
      }
    }
  }

  _message(panel, message) {
    panel.list.replaceChildren();
    const text = document.createElement("div");
    text.className = "status";
    text.textContent = message;
    panel.list.append(text);
  }

  _stamp(title) {
    return title.match(/20\d{12}/)?.[0] || "";
  }

  _date(title) {
    const stamp = this._stamp(title);
    if (!stamp) return "Data non disponibile";
    return `${stamp.slice(6, 8)}/${stamp.slice(4, 6)}/${stamp.slice(0, 4)} ` +
      `${stamp.slice(8, 10)}:${stamp.slice(10, 12)}:${stamp.slice(12, 14)}`;
  }

  async _loadCamera(camera) {
    if (!this._hass) return;
    const panel = this._panels.get(camera);
    if (!camera.folder) {
      this._message(panel, "Archivio non ancora attivo.");
      return;
    }
    const request = ++panel.request;
    this._message(panel, "Caricamento video…");
    const pending = [{ media_content_id: `media-source://media_source/local/REOLINK/${camera.folder}`,
      can_expand: true }];
    const videos = [];
    let browsed = 0;
    try {
      while (pending.length && browsed < 120) {
        if (request !== panel.request) return;
        const item = pending.shift();
        if (item.can_expand) {
          if (item.media_content_id.includes("/_play")) continue;
          const folder = await this._hass.callWS({
            type: "media_source/browse_media", media_content_id: item.media_content_id,
          });
          browsed++;
          pending.push(...(folder.children || []));
        } else if (item.can_play &&
                   (item.media_content_type?.startsWith("video") || /\.mp4$/i.test(item.title))) {
          videos.push(item);
        }
      }
      if (request !== panel.request) return;
      videos.sort((a, b) => this._stamp(b.title).localeCompare(this._stamp(a.title)));
      const eventKinds = videos.length ? await this._eventKinds(camera.folder) : new Map();
      if (request !== panel.request) return;
      this._showVideos(panel, videos, eventKinds);
      if (this._requestedClip?.camera === camera.folder) {
        const selected = videos.find(item => item.title === this._requestedClip.clip);
        this._requestedClip = null;
        if (selected) this._play(panel, selected);
      }
    } catch (error) {
      if (request === panel.request) this._message(panel, "Archivio non disponibile: " + error.message);
    }
  }

  async _eventKinds(folder) {
    const kinds = new Map();
    try {
      const playback = await this._hass.callWS({
        type: "media_source/browse_media",
        media_content_id: `media-source://media_source/local/REOLINK/${folder}/_play`,
      });
      for (const item of playback.children || []) {
        const label = item.title.match(/^(.+)__(person|animal|both)\.jpg$/i);
        if (label) kinds.set(label[1], label[2].toLowerCase());
      }
    } catch { /* Playback copies and event labels may still be in preparation. */ }
    return kinds;
  }

  _showVideos(panel, videos, eventKinds) {
    if (!videos.length) {
      this._message(panel, "Nessun video FTP per questa telecamera.");
      return;
    }
    panel.list.replaceChildren();
    for (const item of videos.slice(0, 4)) {
      panel.list.append(this._clipButton(panel, item, eventKinds));
    }
    if (videos.length <= 4) return;

    const older = videos.slice(4);
    const history = document.createElement("select");
    history.className = "history";
    history.setAttribute("aria-label", "Riproduci una registrazione precedente");
    const placeholder = document.createElement("option");
    placeholder.textContent = `Registrazioni precedenti (${older.length})`;
    placeholder.disabled = true;
    history.append(placeholder);
    for (const item of older) {
      const option = document.createElement("option");
      const icon = this._eventLabel(item.title, eventKinds)?.[0];
      option.textContent = this._date(item.title) + (icon ? ` ${icon}` : "");
      history.append(option);
    }
    history.selectedIndex = 0;
    history.addEventListener("change", () => {
      const item = older[history.selectedIndex - 1];
      history.selectedIndex = 0;
      if (item) this._play(panel, item);
    });
    panel.list.append(history);
  }

  _eventLabel(title, eventKinds) {
    const kind = eventKinds.get(title.replace(/\.mp4$/i, ""));
    return { person: ["👤", "Persona"], animal: ["🐾", "Animale"],
      both: ["👤🐾", "Persona e animale"] }[kind];
  }

  _clipButton(panel, item, eventKinds) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "clip";
    const date = document.createElement("span");
    date.className = "clip-date";
    date.textContent = this._date(item.title);
    button.append(date);
    button.title = item.title;
    const label = this._eventLabel(item.title, eventKinds);
    if (label) {
      const icon = document.createElement("span");
      icon.textContent = label[0];
      icon.title = label[1];
      icon.setAttribute("role", "img");
      icon.setAttribute("aria-label", label[1]);
      button.append(icon);
    }
    button.addEventListener("click", () => this._play(panel, item));
    return button;
  }

  async _play(panel, item) {
    const body = this._dialog.querySelector(".dialog-body");
    this._dialog.querySelector("strong").textContent = this._date(item.title);
    body.textContent = "Apro il video…";
    if (!this._dialog.open) this._dialog.showModal();
    try {
      const original = await this._hass.callWS({
        type: "media_source/resolve_media", media_content_id: item.media_content_id,
      });
      const download = document.createElement("a");
      download.className = "download";
      download.href = original.url;
      download.download = item.title;
      download.textContent = "Scarica MP4 completo";
      try {
        const proxy = await this._hass.callWS({
          type: "media_source/resolve_media",
          media_content_id: `media-source://media_source/local/REOLINK/${panel.folder}/_play/${item.title}`,
        });
        const video = document.createElement("video");
        video.controls = true;
        video.playsInline = true;
        video.preload = "metadata";
        video.src = proxy.url;
        if (this._dialog.open) body.replaceChildren(video, download);
      } catch {
        if (this._dialog.open) {
          const text = document.createElement("p");
          text.textContent = "Versione riproducibile in preparazione. Riprova tra poco.";
          body.replaceChildren(text, download);
        }
      }
    } catch (error) {
      if (this._dialog.open) body.textContent = "Impossibile aprire il video: " + error.message;
    }
  }
}

if (!customElements.get("reolink-ftp-gallery")) {
  customElements.define("reolink-ftp-gallery", ReolinkFtpGallery);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "reolink-ftp-gallery",
  name: "Archivio FTP Reolink",
  description: "Registrazioni recenti e precedenti per ciascuna telecamera Reolink.",
});
