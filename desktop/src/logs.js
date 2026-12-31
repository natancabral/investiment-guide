// Tela de logs: lê os arquivos de logs/ a cada segundo e mostra o que o app está fazendo, com erros e avisos em destaque.
const $ = (id) => document.getElementById(id);
const MAX_LINES = 5000;

const theme = localStorage.getItem("theme") ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.documentElement.dataset.theme = theme;

function levelOf(line) {
  if (/\b(ERROR|CRITICAL|FATAL)\b|Traceback|Exception|Error:|\berro\b|falhou|✗/i.test(line)) return "error";
  if (/\bWARN(ING)?\b|aviso|não respondeu|demorando|ainda esperando/i.test(line)) return "warn";
  return "info";
}

const state = { files: [], current: "app", level: "all", offsets: {}, lines: {}, mtime: {}, exists: {}, lastRead: 0 };

function chip(label, pressed, onclick, count) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "chip";
  b.setAttribute("aria-pressed", String(pressed));
  b.textContent = label;
  if (count != null) {
    const n = document.createElement("span");
    n.className = "n";
    n.textContent = count;
    b.append(n);
  }
  b.onclick = onclick;
  return b;
}

function counts(id) {
  const lines = state.lines[id] || [];
  return { all: lines.length, warn: lines.filter((l) => l.level === "warn").length, error: lines.filter((l) => l.level === "error").length };
}

function renderChrome() {
  $("tabs").replaceChildren(...state.files.map((f) => {
    const c = counts(f.id);
    return chip(f.label, f.id === state.current, () => { state.current = f.id; renderAll(); }, c.error ? `${c.error} erro${c.error > 1 ? "s" : ""}` : null);
  }));
  const c = counts(state.current);
  $("levels").replaceChildren(
    chip("Tudo", state.level === "all", () => { state.level = "all"; renderAll(); }, c.all),
    chip("Avisos", state.level === "warn", () => { state.level = "warn"; renderAll(); }, c.warn),
    chip("Erros", state.level === "error", () => { state.level = "error"; renderAll(); }, c.error),
  );
}

function visible(line) {
  if (state.level === "all") return true;
  if (state.level === "warn") return line.level === "warn" || line.level === "error";
  return line.level === "error";
}

function lineNode(line) {
  const span = document.createElement("span");
  span.className = line.level + (visible(line) ? "" : " hide");
  span.textContent = `${line.text}\n`;
  return span;
}

function renderAll() {
  renderChrome();
  const lines = state.lines[state.current] || [];
  if (!lines.length) {
    const p = document.createElement("span");
    p.className = "empty";
    p.textContent = state.exists[state.current] === false ? "Este log ainda não existe: nada foi gravado nele." : "Sem linhas ainda.";
    $("out").replaceChildren(p);
  } else {
    $("out").replaceChildren(...lines.map(lineNode));
  }
  renderSummary();
  scrollEnd();
}

function renderSummary() {
  const lines = state.lines[state.current] || [];
  const last = [...lines].reverse().find((l) => l.text.trim());
  const lastError = [...lines].reverse().find((l) => l.level === "error");
  const parts = [];
  const mtime = state.mtime[state.current];
  if (mtime) {
    const s = Math.max(0, Math.round((Date.now() - new Date(mtime).getTime()) / 1000));
    parts.push(`Última gravação há <b>${s < 60 ? `${s}s` : `${Math.round(s / 60)} min`}</b>`);
  }
  if (last) parts.push(`última linha: ${escape(last.text.slice(0, 160))}`);
  if (lastError) parts.push(`<span style="color:var(--bad)">último erro: ${escape(lastError.text.slice(0, 160))}</span>`);
  $("summary").innerHTML = parts.join(" · ") || "Aguardando o primeiro registro…";
}

function escape(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

function scrollEnd() {
  if ($("follow").checked) $("out").scrollTop = $("out").scrollHeight;
}

function append(id, text, reset) {
  if (reset) state.lines[id] = [];
  const list = state.lines[id] ||= [];
  const raw = text.split(/\r?\n/);
  // linha incompleta no fim fica para a próxima leitura
  if (raw.length && raw[raw.length - 1] === "") raw.pop();
  let added = [];
  for (const t of raw) {
    // continuação de stack trace (indentada) herda o nível da linha de cima
    const prev = list[list.length - 1];
    const level = /^\s+(at |File |\^|\.\.\.)/.test(t) && prev ? prev.level : levelOf(t);
    const line = { text: t.replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, ""), level };
    list.push(line);
    added.push(line);
  }
  if (list.length > MAX_LINES) {
    list.splice(0, list.length - MAX_LINES);
    return "all";
  }
  return added;
}

async function poll() {
  for (const f of state.files) {
    const res = await window.logs.read({ id: f.id, offset: state.offsets[f.id] });
    if (!res.ok) continue;
    const r = res.value;
    state.exists[f.id] = r.exists;
    state.mtime[f.id] = r.mtime;
    // corta no último \n: o resto volta na próxima leitura
    let text = r.text;
    let size = r.size;
    const cut = text.lastIndexOf("\n");
    if (cut < text.length - 1) {
      size -= byteLength(text.slice(cut + 1));
      text = text.slice(0, cut + 1);
    }
    state.offsets[f.id] = size;
    if (!text && !r.reset) continue;
    const added = append(f.id, text, r.reset);
    if (f.id === state.current) {
      if (added === "all" || r.reset) renderAll();
      else if (added.length) {
        if ($("out").querySelector(".empty")) $("out").replaceChildren();
        $("out").append(...added.map(lineNode));
        renderChrome();
        scrollEnd();
      }
    } else if (added.length || added === "all") renderChrome();
  }
  state.lastRead = Date.now();
  renderSummary();
  liveStatus();
}

function byteLength(s) {
  return new TextEncoder().encode(s).length;
}

function liveStatus() {
  const mtime = state.mtime[state.current];
  const age = mtime ? (Date.now() - new Date(mtime).getTime()) / 1000 : null;
  const dot = $("dot");
  if (age == null) { dot.className = "dot off"; $("liveText").textContent = "sem registro ainda"; return; }
  // app.log ganha uma linha de batimento a cada 10 s durante a abertura: parado há mais de 30 s é sinal de trava
  if (age > 30) { dot.className = "dot stale"; $("liveText").textContent = `sem novidade há ${Math.round(age)}s`; }
  else { dot.className = "dot"; $("liveText").textContent = "ao vivo"; }
}

$("copy").onclick = async () => {
  const text = (state.lines[state.current] || []).filter(visible).map((l) => l.text).join("\n");
  await navigator.clipboard.writeText(text).catch(() => {});
  $("copy").textContent = "Copiado";
  setTimeout(() => { $("copy").textContent = "Copiar"; }, 1500);
};
$("folder").onclick = () => window.logs.openFolder();
$("follow").onchange = scrollEnd;

(async () => {
  const res = await window.logs.files();
  state.files = res.ok ? res.value : [];
  const wanted = location.hash.slice(1);
  if (state.files.some((f) => f.id === wanted)) state.current = wanted;
  renderAll();
  const loop = async () => {
    try { await poll(); } catch { /* janela fechando */ }
    setTimeout(loop, 1000);
  };
  loop();
})();
