class ReolinkLiveGrid extends HTMLElement {
  setConfig(config) {
    if (!Array.isArray(config.cameras) || !config.cameras.length) {
      throw new Error("Configure outdoor cameras");
    }
    this._config = config;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
    this._refresh(false);
  }

  set hass(hass) {
    this._hass = hass;
    this._refresh(false);
  }

  connectedCallback() {
    if (!this._timer) this._timer = setInterval(() => this._refresh(true), 20000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  getCardSize() {
    return 8;
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        .grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr));
          align-items:start; gap:8px; padding:8px; }
        .column { display:flex; flex-direction:column; gap:8px; min-width:0; }
        button { display:block; width:100%; padding:0; overflow:hidden; border-radius:12px;
          border:1px solid var(--divider-color); background:var(--card-background-color);
          color:var(--primary-text-color); cursor:pointer; font:inherit; text-align:center; }
        button:hover { border-color:var(--primary-color); }
        img { display:block; width:100%; height:auto; }
        .name { display:block; padding:8px; }
        .crop-frame { aspect-ratio:16/9; overflow:hidden; }
        .crop-frame img { width:100%; height:100%; object-fit:cover; }
        @media (max-width:900px) { .grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
        @media (max-width:500px) { .grid { grid-template-columns:1fr; } }
      </style>
      <div class="grid"></div>`;
    this._images = new Map();
    const grid = this.shadowRoot.querySelector(".grid");
    for (let column = 0; column < 4; column++) {
      const stack = document.createElement("div");
      stack.className = "column";
      for (let index = column; index < this._config.cameras.length; index += 4) {
        const camera = this._config.cameras[index];
        if (!camera) continue;
        const card = document.createElement("button");
        card.type = "button";
        card.setAttribute("aria-label", `Apri diretta ${camera.name}`);
        const image = document.createElement("img");
        image.alt = `Anteprima ${camera.name}`;
        image.decoding = "async";
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = camera.name;
        if (camera.crop_preview) {
          const frame = document.createElement("div");
          frame.className = "crop-frame";
          frame.append(image);
          card.append(frame, name);
        } else {
          card.append(image, name);
        }
        card.addEventListener("click", () => this.dispatchEvent(new CustomEvent("hass-more-info", {
          detail: { entityId: camera.entity }, bubbles: true, composed: true,
        })));
        stack.append(card);
        this._images.set(camera.entity, image);
      }
      grid.append(stack);
    }
  }

  _refresh(force) {
    if (!this._hass || !this._images) return;
    for (const [entityId, image] of this._images) {
      const url = this._hass.states[entityId]?.attributes?.entity_picture;
      if (!url) continue;
      if (force || image.dataset.baseUrl !== url) {
        image.dataset.baseUrl = url;
        image.src = url + (url.includes("?") ? "&" : "?") + "reolink_refresh=" + Date.now();
      }
    }
  }

}

if (!customElements.get("reolink-live-grid")) {
  customElements.define("reolink-live-grid", ReolinkLiveGrid);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "reolink-live-grid",
  name: "Dirette Reolink compatte",
  description: "Otto anteprime complete; tocca una camera per aprire la diretta Clear.",
});
