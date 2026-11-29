/* Moteur de graphe (SVG + DOM), sans dépendance externe. */
(function () {
  const NS = "http://www.w3.org/2000/svg";

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function bezier(x1, y1, x2, y2) {
    const dx = Math.max(50, Math.abs(x2 - x1) * 0.45);
    return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
  }

  class Graph {
    constructor(root, hooks) {
      this.root = root;
      this.hooks = hooks || {};
      this.world = root.querySelector("#world");
      this.svg = root.querySelector("#edges");
      /* Couche haute : elle ne contient que les croix de suppression, pour
         qu'elles restent au-dessus des nœuds (donc cliquables). */
      this.handles = root.querySelector("#edge-handles");
      if (!this.handles) {
        this.handles = document.createElementNS(NS, "svg");
        this.handles.id = "edge-handles";
        this.handles.setAttribute("width", "12000");
        this.handles.setAttribute("height", "9000");
        this.world.appendChild(this.handles);
      }
      this.nodes = [];
      this.edges = [];
      this.els = new Map();
      this.edgeEls = new Map();
      this.selected = null;
      this.scale = 1;
      this.tx = 40;
      this.ty = 40;
      this._drag = null;
      this._bind();
      this.applyTransform();
    }

    /* ---------------------------------------------------------------- */
    setData(nodes, edges) {
      this.nodes = nodes;
      this.edges = edges;
      this.renderAll();
    }

    /* L'appelant remplace le tableau (filter/…) : resynchroniser la référence,
       sinon refreshEdges() redessine l'ancien tableau et la liaison reste à l'écran. */
    setEdges(edges) {
      this.edges = edges;
      this.refreshEdges();
    }

    renderAll() {
      this.world.querySelectorAll(".gnode").forEach(el => el.remove());
      this.svg.innerHTML = "";
      this.handles.innerHTML = "";
      this.els.clear();
      this.edgeEls.clear();
      this.nodes.forEach(node => this.world.appendChild(this.buildNode(node)));
      this.refreshEdges();
      if (this.selected) this.select(this.selected);
    }

    /* ---------------------------------------------------------------- */
    buildNode(node) {
      const key = defKey(node);
      const def = nodeDef(node);
      const ports = portsOf(key, node.data);
      const el = document.createElement("div");
      el.className = "gnode gtype-" + node.type;
      el.dataset.id = node.id;
      el.style.left = node.position.x + "px";
      el.style.top = node.position.y + "px";
      el.style.width = NODE_W + "px";
      el.style.height = nodeHeight(key, node.data) + "px";

      const sub = def.sub ? def.sub(node.data || {}) : "";
      let html =
        '<button class="gnode-del" title="Supprimer">✕</button>' +
        '<div class="gnode-head"><span class="gi">' + (def.icon || "•") + '</span>' +
        '<div class="gt"><div class="gt-name">' + esc(def.label) + '</div>' +
        '<div class="gt-sub">' + esc(sub) + '</div></div></div>';

      ports.in.forEach((name, i) => {
        html += '<div class="port in" data-id="' + node.id + '" data-port="' + name +
                '" data-dir="in" style="top:' + (portY(i) - 6) + 'px"></div>';
      });
      ports.out.forEach((name, i) => {
        const label = (ports.labels && ports.labels[name]) || "";
        html += '<div class="port out" data-id="' + node.id + '" data-port="' + name +
                '" data-dir="out" style="top:' + (portY(i) - 6) + 'px">' +
                (label ? '<span class="plabel">' + esc(label) + '</span>' : '') +
                '</div>';
      });

      el.innerHTML = html;
      this.els.set(node.id, el);
      return el;
    }

    updateNode(node) {
      const old = this.els.get(node.id);
      if (!old) return;
      const fresh = this.buildNode(node);
      old.replaceWith(fresh);
      this.refreshEdges();
      if (this.selected === node.id) this.select(node.id);
    }

    /* ---------------------------------------------------------------- */
    portCenter(nodeId, port, dir) {
      const node = this.nodes.find(n => n.id === nodeId);
      if (!node) return { x: 0, y: 0 };
      const key = defKey(node);
      const ports = portsOf(key, node.data);
      const list = dir === "in" ? ports.in : ports.out;
      const index = Math.max(0, list.indexOf(port));
      return {
        x: node.position.x + (dir === "in" ? 0 : NODE_W),
        y: node.position.y + portY(index)
      };
    }

    refreshEdges() {
      this.svg.innerHTML = "";
      this.handles.innerHTML = "";
      this.edgeEls.clear();
      this.edges.forEach(edge => {
        const a = this.portCenter(edge.from, edge.from_port || "out", "out");
        const b = this.portCenter(edge.to, "in", "in");
        const d = bezier(a.x, a.y, b.x, b.y);

        /* --- couche basse (#edges) : la liaison --- */
        const g = document.createElementNS(NS, "g");
        g.setAttribute("class", "edge");
        g.dataset.id = edge.id;

        const hit = document.createElementNS(NS, "path");
        hit.setAttribute("class", "edge-hit");
        hit.setAttribute("d", d);

        const line = document.createElementNS(NS, "path");
        line.setAttribute("class", "edge-line");
        line.setAttribute("d", d);

        g.appendChild(hit); g.appendChild(line);
        this.svg.appendChild(g);
        this.edgeEls.set(edge.id, g);

        /* --- couche haute (#edge-handles) : la croix --- */
        const del = this.buildEdgeHandle(edge, a, b);
        g.addEventListener("mouseenter", () => del.classList.add("hot"));
        g.addEventListener("mouseleave", () => del.classList.remove("hot"));
      });
    }

    /* Croix « supprimer la liaison », rendue dans #edge-handles : au-dessus des
       nœuds, elle reste cliquable même si un nœud recouvre son emplacement.
       L'id de la liaison est porté par le groupe lui-même (plus de parent
       commun avec la ligne dans la couche basse). */
    buildEdgeHandle(edge, a, b) {
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      const del = document.createElementNS(NS, "g");
      del.setAttribute("class", "edge-del");
      del.dataset.id = edge.id;

      const hit = document.createElementNS(NS, "circle");
      hit.setAttribute("class", "edge-del-hit");
      hit.setAttribute("cx", mx); hit.setAttribute("cy", my); hit.setAttribute("r", 13);

      const circle = document.createElementNS(NS, "circle");
      circle.setAttribute("cx", mx); circle.setAttribute("cy", my); circle.setAttribute("r", 9);

      const txt = document.createElementNS(NS, "text");
      txt.setAttribute("x", mx); txt.setAttribute("y", my); txt.textContent = "✕";

      del.appendChild(hit); del.appendChild(circle); del.appendChild(txt);
      this.handles.appendChild(del);
      return del;
    }

    /* ---------------------------------------------------------------- */
    applyTransform() {
      this.world.style.transform =
        `translate(${this.tx}px, ${this.ty}px) scale(${this.scale})`;
    }

    toWorld(clientX, clientY) {
      const rect = this.root.getBoundingClientRect();
      return {
        x: (clientX - rect.left - this.tx) / this.scale,
        y: (clientY - rect.top - this.ty) / this.scale
      };
    }

    zoomAt(clientX, clientY, factor) {
      const rect = this.root.getBoundingClientRect();
      const px = clientX - rect.left, py = clientY - rect.top;
      const next = Math.min(2.2, Math.max(0.25, this.scale * factor));
      const ratio = next / this.scale;
      this.tx = px - (px - this.tx) * ratio;
      this.ty = py - (py - this.ty) * ratio;
      this.scale = next;
      this.applyTransform();
    }

    fit() {
      if (!this.nodes.length) return;
      let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
      this.nodes.forEach(n => {
        minX = Math.min(minX, n.position.x);
        minY = Math.min(minY, n.position.y);
        maxX = Math.max(maxX, n.position.x + NODE_W);
        maxY = Math.max(maxY, n.position.y + nodeHeight(defKey(n), n.data));
      });
      const rect = this.root.getBoundingClientRect();
      const pad = 60;
      const sx = (rect.width - pad * 2) / Math.max(1, maxX - minX);
      const sy = (rect.height - pad * 2) / Math.max(1, maxY - minY);
      this.scale = Math.min(1.4, Math.max(0.25, Math.min(sx, sy)));
      this.tx = pad - minX * this.scale;
      this.ty = pad - minY * this.scale;
      this.applyTransform();
    }

    select(nodeId) {
      this.selected = nodeId;
      this.els.forEach((el, id) => el.classList.toggle("selected", id === nodeId));
    }

    /* ---------------------------------------------------------------- */
    _bind() {
      const root = this.root;

      root.addEventListener("mousedown", event => {
        /* La croix vit désormais dans une autre couche : sans ce test, le clic
           passerait pour un clic dans le vide (désélection + début de pan). */
        if (event.target.closest(".edge-del")) {
          event.stopPropagation();
          return;
        }
        const port = event.target.closest(".port");
        if (port) {
          event.preventDefault();
          event.stopPropagation();
          this._startLink(port, event);
          return;
        }
        const delBtn = event.target.closest(".gnode-del");
        if (delBtn) {
          event.stopPropagation();
          const id = delBtn.closest(".gnode").dataset.id;
          if (this.hooks.onDelete) this.hooks.onDelete(id);
          return;
        }
        const head = event.target.closest(".gnode-head");
        if (head) {
          event.preventDefault();
          this._startNodeDrag(head.closest(".gnode"), event);
          return;
        }
        const nodeEl = event.target.closest(".gnode");
        if (nodeEl) {
          if (this.hooks.onSelect) this.hooks.onSelect(nodeEl.dataset.id);
          return;
        }
        if (this.hooks.onSelect) this.hooks.onSelect(null);
        this._startPan(event);
      });

      root.addEventListener("wheel", event => {
        event.preventDefault();
        this.zoomAt(event.clientX, event.clientY, event.deltaY < 0 ? 1.1 : 0.9);
      }, { passive: false });

      root.addEventListener("click", event => {
        const del = event.target.closest(".edge-del");
        if (!del) return;
        const host = del.closest(".edge");
        const id = del.dataset.id || (host ? host.dataset.id : "");
        if (id && this.hooks.onEdgeDelete) this.hooks.onEdgeDelete(id);
      });
    }

    _startPan(event) {
      if (event.button !== 0) return;
      const startX = event.clientX, startY = event.clientY;
      const tx0 = this.tx, ty0 = this.ty;
      this.root.classList.add("panning");
      const move = e => {
        this.tx = tx0 + (e.clientX - startX);
        this.ty = ty0 + (e.clientY - startY);
        this.applyTransform();
      };
      const up = () => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        this.root.classList.remove("panning");
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    }

    _startNodeDrag(el, event) {
      const node = this.nodes.find(n => n.id === el.dataset.id);
      if (!node) return;
      const start = this.toWorld(event.clientX, event.clientY);
      const ox = start.x - node.position.x;
      const oy = start.y - node.position.y;
      this.select(node.id);
      if (this.hooks.onSelect) this.hooks.onSelect(node.id);

      const move = e => {
        const p = this.toWorld(e.clientX, e.clientY);
        node.position.x = Math.round(p.x - ox);
        node.position.y = Math.round(p.y - oy);
        el.style.left = node.position.x + "px";
        el.style.top = node.position.y + "px";
        this.refreshEdges();
      };
      const up = () => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        if (this.hooks.onNodeMoved) this.hooks.onNodeMoved(node);
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    }

    _startLink(portEl, event) {
      const fromId = portEl.dataset.id;
      const fromPort = portEl.dataset.port;
      const dir = portEl.dataset.dir;
      const ghost = document.createElementNS(NS, "path");
      ghost.setAttribute("class", "edge-line");
      ghost.setAttribute("stroke-dasharray", "5 4");
      ghost.setAttribute("stroke", "#3da9fc");
      this.svg.appendChild(ghost);

      const anchor = this.portCenter(fromId, fromPort, dir);

      const move = e => {
        const p = this.toWorld(e.clientX, e.clientY);
        ghost.setAttribute("d", dir === "out"
          ? bezier(anchor.x, anchor.y, p.x, p.y)
          : bezier(p.x, p.y, anchor.x, anchor.y));
      };
      const up = e => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        ghost.remove();
        const target = document.elementFromPoint(e.clientX, e.clientY);
        const other = target && target.closest ? target.closest(".port") : null;
        if (!other) return;
        const toId = other.dataset.id;
        const toPort = other.dataset.port;
        const toDir = other.dataset.dir;
        if (toId === fromId) return;
        if (dir === "out" && toDir === "in") {
          if (this.hooks.onConnect) this.hooks.onConnect(fromId, fromPort, toId);
        } else if (dir === "in" && toDir === "out") {
          if (this.hooks.onConnect) this.hooks.onConnect(toId, toPort, fromId);
        }
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
      move(event);
    }
  }

  window.Graph = Graph;
  window.escHtml = esc;
})();
