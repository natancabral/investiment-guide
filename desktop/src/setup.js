const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

// ---------------------------------------------------------------- ícones (traço, sem biblioteca)

const PATHS = {
  download: ["M12 3v12", "m7 10 5 5 5-5", "M5 21h14"],
  logs: ["M4 5h16", "M4 10h16", "M4 15h10", "M4 20h7", "m17 17 2 2 3-4"],
  key: ["M15 7a4 4 0 1 1-3.9 4.9L4 19v2h3v-2h2v-2h2l1.1-1.1A4 4 0 0 1 15 7Z", "M16 10h.01"],
  mail: ["M3 6h18v12H3z", "m3 7 9 6 9-6"],
  pulse: ["M3 12h4l3-7 4 14 3-7h4"],
  sun: ["M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z", "M12 2v2", "M12 20v2", "M4.9 4.9l1.4 1.4", "M17.7 17.7l1.4 1.4", "M2 12h2", "M20 12h2", "M4.9 19.1l1.4-1.4", "M17.7 6.3l1.4-1.4"],
  moon: ["M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z"],
  check: ["m5 12 5 5 9-10"],
  dash: ["M7 12h10"],
  alert: ["M12 7v6", "M12 17h.01"],
  x: ["M7 7l10 10", "M17 7 7 17"],
  dot: ["M12 12h.01"],
};
function glyph(name, size = 20, stroke = 1.8) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    "stroke-width": stroke, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  for (const d of PATHS[name]) { const p = document.createElementNS(ns, "path"); p.setAttribute("d", d); svg.append(p); }
  return svg;
}

// ---------------------------------------------------------------- tema

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = $("theme");
  button.replaceChildren(glyph(theme === "dark" ? "sun" : "moon", 18));
  button.setAttribute("aria-label", theme === "dark" ? "Usar tema claro" : "Usar tema escuro");
  button.title = button.getAttribute("aria-label");
}
applyTheme(localStorage.getItem("theme") ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
$("theme").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", next);
  applyTheme(next);
};

// ---------------------------------------------------------------- seções

const SECTIONS = [["instalar", "Instalação", "download"], ["chaves", "Chaves", "key"], ["email", "E-mail", "mail"], ["testar", "Testar", "pulse"]];

function go(id) {
  if (!SECTIONS.some(([s]) => s === id)) id = "instalar";
  document.querySelectorAll("[data-view]").forEach((v) => { v.hidden = v.dataset.view !== id; });
  document.querySelectorAll("#nav button").forEach((b) => {
    if (b.dataset.go === id) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("title").textContent = SECTIONS.find(([s]) => s === id)[1];
  if (location.hash.slice(1) !== id) history.replaceState(null, "", `#${id}`);
  window.scrollTo(0, 0);
}
$("nav").append(...SECTIONS.map(([id, label, icon]) =>
  el("button", { type: "button", "data-go": id, onclick: () => go(id) }, el("span", { class: "rail-ico" }, glyph(icon)), label)));
window.addEventListener("hashchange", () => go(location.hash.slice(1)));
$("openLogs").append(el("span", { class: "rail-ico" }, glyph("logs")), "Logs");
$("openLogs").onclick = () => window.invest.openLogs();

// ---------------------------------------------------------------- estado geral

let state = null;
let busy = false;  // instalação em andamento

async function loadState() {
  const r = await window.invest.state();
  if (!r.ok) return showFail(r.error);
  state = r.value;
  document.querySelectorAll(".needs-install").forEach((n) => { n.disabled = !state.installed || busy; });
  $("mailLocked").hidden = state.installed;
  const ollama = state.prereqs.find((p) => p.id === "ollama");
  if (state.hasCloudAi) $("aiText").textContent = "Você salvou uma chave de IA na nuvem: ela é usada para resumos e análise de notícias.";
  else if (ollama?.ready) $("aiText").textContent = "A IA grátis no seu computador (Ollama) está instalada e funcionando.";
  drawKeys();
  drawMs();
  if (state.installed) await accounts();
}

// ---------------------------------------------------------------- instalação com progresso

const STEP_INFO = {
  uv: { name: "Instalador do Python (uv)", why: "Baixa o Python e as bibliotecas que o app usa.", weight: 8, typical: 20 },
  deno: { name: "Áudio de vídeos (Deno)", why: "Opcional. Usado para ouvir vídeos do YouTube e resumi-los.", weight: 4, typical: 20 },
  python: { name: "Python e bibliotecas", why: "A parte que analisa a carteira e as notícias. É a etapa mais longa.", weight: 62, typical: 240 },
  database: { name: "Banco de dados", why: "Guarda os seus dados só neste computador.", weight: 12, typical: 20 },
  browser: { name: "Navegador para ler sites", why: "Opcional. Usa o Chrome que você já tem ou baixa um só para o app.", weight: 10, typical: 60 },
  open: { name: "Abrir o Investiment Guide", why: "Inicia o banco e o painel.", weight: 4, typical: 15 },
};
const STATE_TEXT = { pending: "na fila", working: "instalando", ok: "pronto", skipped: "pulado", waiting: "precisa de você", error: "erro" };

let order = [];       // etapas mostradas nesta execução
let steps = {};       // id → { state, detail, live, since }
let startedAt = 0;
let ticker = null;

function stepIcon(s) {
  if (s === "ok") return glyph("check", 14, 2.4);
  if (s === "working") return el("span", { class: "spin" });
  if (s === "waiting") return glyph("alert", 14, 2.4);
  if (s === "error") return glyph("x", 14, 2.4);
  if (s === "skipped") return glyph("dash", 14, 2.4);
  return glyph("dot", 14, 3);
}

function percent() {
  const total = order.reduce((n, id) => n + STEP_INFO[id].weight, 0);
  let done = 0;
  for (const id of order) {
    const st = steps[id] ?? { state: "pending" };
    const w = STEP_INFO[id].weight;
    if (st.state === "ok" || st.state === "skipped") done += w;
    // etapa em andamento: avança devagar com o tempo, sem nunca chegar ao fim antes de terminar de verdade
    else if (st.state === "working" && st.since) done += w * 0.9 * (1 - Math.exp(-(Date.now() - st.since) / 1000 / STEP_INFO[id].typical));
  }
  return Math.min(100, Math.round((done / total) * 100));
}

const minutes = (ms) => {
  const s = Math.round(ms / 1000);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
};

function drawSteps() {
  $("steps").replaceChildren(...order.map((id) => {
    const info = STEP_INFO[id];
    const st = steps[id] ?? { state: "pending" };
    return el("li", { class: st.state },
      el("span", { class: "ico" }, stepIcon(st.state)),
      el("div", {},
        el("div", { class: "name", text: info.name }),
        el("div", { class: "why", text: info.why }),
        st.detail && !/^(instalando|abrindo)…$/.test(st.detail) && el("div", { class: "msg", text: st.detail }),
        st.state === "working" && st.live && el("div", { class: "live", text: st.live, title: st.live })),
      el("span", { class: `pill ${st.state}`, text: STATE_TEXT[st.state] ?? st.state }));
  }));
  drawHero();
}

function drawHero() {
  const pct = percent();
  const all = order.map((id) => steps[id]?.state ?? "pending");
  const waiting = order.find((id) => steps[id]?.state === "waiting");
  const failed = all.includes("error");
  const finished = all.every((s) => s === "ok" || s === "skipped");
  const working = order.find((id) => steps[id]?.state === "working");
  const position = order.indexOf(working ?? waiting) + 1;

  $("percent").replaceChildren(String(pct), el("small", { text: "%" }));
  const bar = $("bar");
  bar.firstElementChild.style.width = `${pct}%`;
  bar.setAttribute("aria-valuenow", pct);
  bar.classList.toggle("busy", Boolean(working));
  bar.classList.toggle("done", finished);

  if (finished) {
    $("heroLabel").textContent = "Instalação concluída";
    $("heroTitle").textContent = state?.installed ? "Tudo instalado e funcionando." : "Tudo pronto. Abrindo o app…";
    $("heroSub").textContent = startedAt ? `Levou ${minutes(Date.now() - startedAt)}.` : "Nada a fazer por aqui.";
  } else if (failed) {
    $("heroLabel").textContent = "Instalação interrompida";
    $("heroTitle").textContent = "Algo deu errado. Veja o motivo abaixo e tente de novo.";
    $("heroSub").textContent = "O que já foi instalado fica guardado: tentar de novo continua de onde parou.";
  } else if (waiting) {
    $("heroLabel").textContent = `Etapa ${position} de ${order.length}`;
    $("heroTitle").textContent = `Precisa da sua ajuda: ${STEP_INFO[waiting].name}`;
    $("heroSub").textContent = "Siga a instrução da etapa marcada. Assim que resolver, a instalação continua sozinha.";
  } else if (working) {
    $("heroLabel").textContent = `Etapa ${position} de ${order.length}`;
    $("heroTitle").textContent = `${STEP_INFO[working].name}…`;
    $("heroSub").replaceChildren("Pode deixar esta janela aberta. ",
      el("b", { text: `Tempo até agora: ${minutes(Date.now() - startedAt)}.` }));
  }
  const status = finished ? ["ok", "Instalado"] : failed ? ["error", "Parou"] : waiting ? ["waiting", "Precisa de você"]
    : working ? ["working", `Instalando ${pct}%`] : null;
  $("status").replaceChildren(status ? el("span", { class: `pill ${status[0]}`, text: status[1] }) : "");
}

window.invest.onProgress((msg) => {
  const prev = steps[msg.id] ?? {};
  steps[msg.id] = { ...prev, ...msg, since: msg.state === "working" ? prev.since ?? Date.now() : prev.since, live: msg.state === "working" ? prev.live : "" };
  if (!order.includes(msg.id) && STEP_INFO[msg.id]) order.push(msg.id);
  drawSteps();
});

const ANSI = /\x1b\[[0-9;?]*[a-zA-Z]/g;
let logText = "";
let checking = null;  // checagem inicial em andamento: { since, line }
window.invest.onLog((raw) => {
  const line = raw.replace(ANSI, "").trim();
  if (!line) return;
  const code = line.match(/^Digite o código (\S+) em (\S+)/);
  if (code) return showOutlookCode(code[1], code[2]);
  logText = (logText + line + "\n").slice(-12000);
  const pre = $("log");
  pre.textContent = logText;
  pre.scrollTop = pre.scrollHeight;
  if (checking) { checking.line = line.slice(0, 160); drawChecking(); }
  const working = order.find((s) => steps[s]?.state === "working");
  if (working) { steps[working].live = line.slice(0, 160); drawSteps(); }
});

function showFail(message) {
  $("failText").textContent = friendly(message);
  $("failBox").hidden = false;
}

/** Erros técnicos comuns em palavras simples; o texto original continua nos detalhes técnicos. */
function friendly(message = "") {
  if (/ENOTFOUND|ECONNRESET|ETIMEDOUT|getaddrinfo|network|Could not resolve|Failed to download/i.test(message))
    return "Parece que a internet caiu ou está bloqueada. Confira a conexão e clique em Tentar de novo.";
  if (/ENOSPC|No space left/i.test(message)) return "Falta espaço no disco. A instalação precisa de uns 5 GB livres.";
  if (/EACCES|EPERM|Permission denied|Access is denied/i.test(message))
    return "O sistema bloqueou a gravação de arquivos (pode ser o antivírus). Libere o app e tente de novo.";
  if (/configuração fechada/.test(message)) return "A janela foi fechada antes do fim.";
  return message.length > 400 ? `${message.slice(0, 400)}…` : message;
}

async function runInstall(firstRun) {
  busy = true;
  document.querySelectorAll(".needs-install").forEach((n) => { n.disabled = true; });
  $("failBox").hidden = true;
  $("doneBox").hidden = true;
  order = ["uv", "deno", "python", "database", "browser", ...(firstRun ? ["open"] : [])];
  steps = {};
  startedAt = Date.now();
  drawSteps();
  clearInterval(ticker);
  ticker = setInterval(drawHero, 1000);
  const r = firstRun ? await window.invest.auto() : await window.invest.install();
  clearInterval(ticker);
  busy = false;
  if (!r.ok) {
    const current = order.find((s) => steps[s]?.state === "working") ?? order.find((s) => !steps[s]);
    if (current) steps[current] = { ...steps[current], state: "error", detail: "" };
    drawSteps();
    showFail(r.error);
    logText += `\nErro: ${r.error}\n`;
    $("log").textContent = logText;
  } else {
    drawSteps();
  }
  await loadState();
  if (state?.installed && !firstRun) $("doneBox").hidden = false;
}
$("retry").onclick = () => runInstall(!state?.installed);
$("repair").onclick = () => runInstall(false);

/** Aberta pelo menu com tudo instalado: mostra o resumo, sem reinstalar nada. */
function showInstalled() {
  order = ["uv", "deno", "python", "database", "browser"];
  const p = Object.fromEntries(state.prereqs.map((x) => [x.id, x]));
  steps = {
    uv: { state: p.uv?.ready ? "ok" : "waiting", detail: p.uv?.ready ? "" : "Não encontrado. Clique em Reinstalar o que faltar." },
    deno: { state: p.deno?.ready ? "ok" : "skipped", detail: p.deno?.ready ? "" : "Ainda não instalado; o app tenta de novo em segundo plano." },
    python: { state: "ok" }, database: { state: "ok" }, browser: { state: "ok" },
  };
  drawSteps();
  $("doneBox").hidden = false;
}
$("open").onclick = async () => {
  $("open").disabled = true;
  $("open").textContent = "Abrindo…";
  const r = await window.invest.open();
  $("open").disabled = false;
  $("open").textContent = "Abrir o Investiment Guide";
  if (!r.ok) showFail(r.error);
};

// ---------------------------------------------------------------- chaves

const FIELDS = {
  BRAPI_TOKEN: {
    where: "keysQuotes", title: "Token da brapi", what: "Libera as cotações de todas as ações e fundos da B3. Sem ele, as cotações ficam limitadas.",
    placeholder: "cole o token aqui", check: (v) => (v.length < 10 ? "Parece curto demais. Confira se copiou o token inteiro." : ""),
    howto: [["Crie uma conta grátis em ", ["brapi.dev", "https://brapi.dev"], "."], ["Abra o painel em ", ["brapi.dev/dashboard", "https://brapi.dev/dashboard"], "."], ["Copie o token e cole aqui."]],
  },
  ANTHROPIC_API_KEY: {
    where: "keysAi", title: "Claude (Anthropic)", what: "Resumos e análises com o Claude.", placeholder: "sk-ant-…",
    check: (v) => (v.startsWith("sk-ant-") ? "" : "Chaves da Anthropic começam com sk-ant-. Confira se copiou a chave inteira."),
    howto: [["Entre em ", ["console.anthropic.com", "https://console.anthropic.com/settings/keys"], " e abra API Keys."], ["Clique em Create Key e copie a chave (ela só aparece uma vez)."]],
  },
  OPENAI_API_KEY: {
    where: "keysAi", title: "ChatGPT (OpenAI)", what: "Resumos e análises com os modelos da OpenAI.", placeholder: "sk-…",
    check: (v) => (v.startsWith("sk-") ? "" : "Chaves da OpenAI começam com sk-. Confira se copiou a chave inteira."),
    howto: [["Entre em ", ["platform.openai.com/api-keys", "https://platform.openai.com/api-keys"], "."], ["Clique em Create new secret key e copie a chave."]],
  },
  OPENROUTER_API_KEY: {
    where: "keysAi", title: "OpenRouter", what: "Uma chave só para usar modelos de várias empresas.", placeholder: "sk-or-…",
    check: (v) => (v.startsWith("sk-or-") ? "" : "Chaves do OpenRouter começam com sk-or-. Confira se copiou a chave inteira."),
    howto: [["Entre em ", ["openrouter.ai/keys", "https://openrouter.ai/keys"], "."], ["Clique em Create Key e copie a chave."]],
  },
};

const link = ([text, href]) => el("a", { href, target: "_blank", text });
const savedPill = (saved) => el("span", { class: saved ? "pill ok" : "pill", text: saved ? "salva" : "não configurada" });

function peek(input) {
  return el("button", { class: "peek", type: "button", text: "mostrar", onclick: (e) => {
    input.type = input.type === "password" ? "text" : "password";
    e.target.textContent = input.type === "password" ? "mostrar" : "ocultar";
  } });
}

async function save(key, value, hint) {
  const r = await window.invest.saveKeys({ [key]: value });
  if (!r.ok) { hint.className = "hint warn"; hint.textContent = r.error; return false; }
  await loadState();
  return true;
}

function drawKeys() {
  $("keysQuotes").replaceChildren();
  $("keysAi").replaceChildren();
  for (const [key, f] of Object.entries(FIELDS)) {
    const saved = Boolean(state.keys[key]);
    const input = el("input", { class: "secret", type: "password", id: key, autocomplete: "off", spellcheck: "false",
      placeholder: saved ? "já salva. Cole outra para trocar" : f.placeholder, "aria-label": f.title });
    const hint = el("span", { class: "hint", text: saved ? "Salva e cifrada neste computador." : "Cole a chave e clique em Salvar." });
    const button = el("button", { class: "primary", type: "submit", text: "Salvar", disabled: true });
    input.oninput = () => {
      const v = input.value.trim();
      button.disabled = !v;
      const problem = v && f.check(v);
      input.setAttribute("aria-invalid", problem ? "true" : "false");
      hint.className = problem ? "hint warn" : "hint";
      hint.textContent = problem || (v ? "Pronto para salvar." : saved ? "Salva e cifrada neste computador." : "Cole a chave e clique em Salvar.");
    };
    const form = el("form", { class: "panel field", autocomplete: "off", onsubmit: async (e) => {
      e.preventDefault();
      button.disabled = true;
      button.textContent = "Salvando…";
      if (await save(key, input.value.trim(), hint)) return;
      button.disabled = false;
      button.textContent = "Salvar";
    } },
      el("div", { class: "field-head" }, el("div", {}, el("h3", { text: f.title }), el("p", { text: f.what })), savedPill(saved)),
      el("div", { class: "input-row" }, el("span", { class: "input-wrap" }, input, peek(input)), button,
        saved && el("button", { class: "ghost", type: "button", text: "Remover", onclick: async () => {
          if (confirm(`Remover a chave de ${f.title} deste computador?`)) await save(key, null, hint);
        } })),
      hint,
      el("details", { class: "more" }, el("summary", { text: "Onde conseguir" }),
        el("ol", { class: "howto" }, ...f.howto.map((parts) => el("li", {}, ...parts.map((p) => (Array.isArray(p) ? link(p) : p)))))));
    $(f.where).append(form);
  }
}

// ---------------------------------------------------------------- e-mail

const GUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function drawMs() {
  const saved = Boolean(state.keys.MS_CLIENT_ID);
  $("msStatus").replaceChildren(savedPill(saved));
  $("MS_CLIENT_ID").placeholder = saved ? "já salvo. Cole outro para trocar" : "00000000-0000-0000-0000-000000000000";
  $("outlook").disabled = !state.installed || busy || !saved;
  $("outlook").title = saved ? "" : "Salve o Client ID antes";
}
$("MS_CLIENT_ID").oninput = () => {
  const v = $("MS_CLIENT_ID").value.trim();
  const bad = v && !GUID.test(v);
  $("MS_CLIENT_ID").setAttribute("aria-invalid", bad ? "true" : "false");
  $("msHint").className = bad ? "hint warn" : "hint";
  $("msHint").textContent = bad ? "O formato esperado é 8-4-4-4-12 letras e números, como 1a2b3c4d-…" : "Um código no formato 8-4-4-4-12, criado uma vez no site da Microsoft.";
};
$("saveMs").onclick = async () => {
  const v = $("MS_CLIENT_ID").value.trim();
  if (!v) return;
  if (await save("MS_CLIENT_ID", v, $("msHint"))) {
    $("MS_CLIENT_ID").value = "";
    $("msHint").className = "hint good";
    $("msHint").textContent = "Client ID salvo. Agora clique em Conectar Hotmail/Outlook.";
  }
};

async function accounts() {
  const { value } = await window.invest.mailList();
  const list = value ?? [];
  $("accountsBox").hidden = !list.length;
  $("accounts").replaceChildren(...list.map((a) => {
    const button = el("button", { class: "ghost", type: "button", text: "Desconectar", onclick: async () => {
      if (!confirm(`Desconectar ${a.address}?`)) return;
      button.disabled = true;
      await window.invest.mailRemove(a);
      await accounts();
    } });
    return el("li", {}, el("span", {}, el("span", { class: "good", text: "✓ " }), a.address), button);
  }));
}

$("gmailPassword").oninput = () => {
  const v = $("gmailPassword").value.replace(/\s+/g, "");
  const bad = v && !/^[a-z]{16}$/i.test(v);
  $("gmailHint").className = bad ? "hint warn" : "hint";
  $("gmailHint").textContent = bad ? `A senha de app tem 16 letras; esta tem ${v.length} caracteres.` : "Pode colar com ou sem espaços.";
};
$("gmailForm").onsubmit = async (e) => {
  e.preventDefault();
  const button = $("gmail");
  const payload = { address: $("gmailAddress").value.trim(), password: $("gmailPassword").value.replace(/\s+/g, "") };
  button.disabled = true;
  button.textContent = "Conectando…";
  const r = await window.invest.mailGmail(payload);
  button.disabled = false;
  button.textContent = "Conectar Gmail";
  $("gmailHint").className = r.ok ? "hint good" : "hint warn";
  $("gmailHint").textContent = r.ok ? `${payload.address} conectado.` : `Não conectou: ${r.error}`;
  if (r.ok) { $("gmailPassword").value = ""; $("gmailAddress").value = ""; }
  await accounts();
};

function showOutlookCode(code, url) {
  const box = $("outlookCode");
  box.hidden = false;
  box.replaceChildren(el("div", { class: "label", text: "Digite este código na página da Microsoft" }), el("b", { text: code }),
    el("div", { class: "small" }, "A página abriu no navegador. Se não abriu, acesse ", el("a", { href: url, target: "_blank", text: url }), "."));
}
$("outlook").onclick = async () => {
  const button = $("outlook");
  button.disabled = true;
  button.textContent = "Aguardando a Microsoft…";
  const r = await window.invest.mailOutlook();
  button.textContent = "Conectar Hotmail/Outlook";
  $("outlookCode").hidden = true;
  $("msHint").className = r.ok ? "hint good" : "hint warn";
  $("msHint").textContent = r.ok ? "Conta conectada." : `Não conectou: ${r.error}`;
  drawMs();
  await accounts();
};

// ---------------------------------------------------------------- testar

$("check").onclick = async () => {
  const button = $("check");
  button.disabled = true;
  button.textContent = "Testando…";
  $("checks").replaceChildren(...[1, 2, 3].map(() => el("li", {}, el("div", { class: "skeleton", style: "width:60%" }))));
  const r = await window.invest.check();
  button.disabled = false;
  button.textContent = "Testar de novo";
  if (!r.ok) return $("checks").replaceChildren(el("li", {}, el("span", { class: "pill error", text: "erro" }), el("span", { text: r.error })));
  $("checks").replaceChildren(...r.value.map((c) => {
    const kind = c.ok ? ["ok", "funciona"] : c.skipped ? ["", "sem chave"] : ["error", "falhou"];
    return el("li", {}, el("span", { class: `pill ${kind[0]}`, text: kind[1] }), el("b", { text: c.name }), el("span", { text: c.message }));
  }));
};

// ---------------------------------------------------------------- início

/** Enquanto confere o que há no computador: relógio, o item em curso e, depois de 15 s, "Verificar de novo". */
function drawChecking() {
  if (!checking) return;
  const s = Math.round((Date.now() - checking.since) / 1000);
  $("heroLabel").textContent = "Preparando o Investiment Guide";
  $("heroTitle").textContent = "Verificando o que já está no computador…";
  $("heroSub").replaceChildren(el("b", { text: `Tempo até agora: ${minutes(Date.now() - checking.since)}.` }),
    checking.line ? ` Último passo: ${checking.line}` : " Conferindo uv, Deno e Ollama.");
  $("recheck").hidden = s < 15;
}

let generation = 0;
async function start() {
  const mine = ++generation;
  checking = { since: Date.now(), line: "" };
  $("failBox").hidden = true;
  drawChecking();
  const tick = setInterval(drawChecking, 1000);
  try {
    await loadState();
  } finally {
    clearInterval(tick);
    if (mine === generation) { checking = null; $("recheck").hidden = true; }
  }
  if (mine !== generation || !state) return;  // outra checagem começou depois desta
  // aberta pelo menu, com o app já instalado: mostra o resumo e as opções
  if (state.installed) return showInstalled();
  go("instalar");
  runInstall(true);
}
$("recheck").onclick = () => { if (!busy) start(); };
$("heroLogs").onclick = () => window.invest.openLogs();

go(location.hash.slice(1) || "instalar");
start();
