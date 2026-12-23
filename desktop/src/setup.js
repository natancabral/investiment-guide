const $ = (id) => document.getElementById(id);
const KEYS = ["BRAPI_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "MS_CLIENT_ID"];
let installing = false;

function el(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text ?? "";
  if (className) node.className = className;
  return node;
}

/** Desativa o botão enquanto roda e mostra o erro no topo. */
async function act(button, fn) {
  $("error").textContent = "";
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Aguarde…";
  try {
    const result = await fn();
    if (result && result.ok === false) {
      $("error").textContent = result.error;
      $("error").scrollIntoView();
    }
    return result;
  } finally {
    button.textContent = label;
    button.disabled = false;
  }
}

async function refresh() {
  const { value: state, error } = await window.invest.state();
  if (!state) return void ($("error").textContent = error);
  $("prereqs").replaceChildren(...state.prereqs.map((p) => {
    const line = el("div", "", "line");
    const mark = p.ready ? "✓" : p.optional ? "–" : "✗";
    line.append(el("span", `${mark} ${p.label}${p.optional && !p.ready ? " (opcional)" : ""}`,
      p.ready ? "ok" : p.optional ? "muted" : "bad"));
    // nada de botão: o que falta é instalado sozinho, aqui na primeira abertura ou em segundo plano depois
    if (!p.ready && p.optional) line.append(el("span", "instala sozinho em segundo plano", "muted"));
    return line;
  }));
  $("install").disabled = installing || !state.prereqs.every((p) => p.ready || p.optional);
  $("aiNotice").hidden = state.hasCloudAi || state.prereqs.some((p) => p.id === "ollama" && p.ready);
  $("wingetTerms").hidden = state.platform !== "win32";
  $("installed").textContent = state.installed ? "✓ instalado" : "";
  document.querySelectorAll(".needs-install").forEach((n) => { n.disabled = !state.installed; });
  for (const key of KEYS) $(key).placeholder = state.keys[key] ? "já salvo (digite para trocar)" : "";
  if (state.installed) await accounts();
}

async function accounts() {
  const { value } = await window.invest.mailList();
  $("accounts").replaceChildren(...(value ?? []).map((a) => {
    const line = el("div", "", "line");
    const button = el("button", "Desconectar");
    button.onclick = async () => { await act(button, () => window.invest.mailRemove(a)); await accounts(); };
    line.append(el("span", `✓ ${a.address}`, "ok"), button);
    return line;
  }));
}

window.invest.onLog((line) => {
  if (line.startsWith("Digite o código")) return void ($("outlookCode").textContent = line);
  const log = $("log");
  log.hidden = false;
  log.textContent = (log.textContent + line + "\n").slice(-6000);
  log.scrollTop = log.scrollHeight;
});

$("refresh").onclick = () => act($("refresh"), refresh);
$("install").onclick = async () => {
  installing = true;
  await act($("install"), () => window.invest.install());
  installing = false;
  await refresh();
};
$("saveKeys").onclick = async () => {
  const values = Object.fromEntries(KEYS.map((k) => [k, $(k).value]));
  const r = await act($("saveKeys"), () => window.invest.saveKeys(values));
  if (!r.ok) return;
  KEYS.forEach((k) => { $(k).value = ""; });
  $("keysSaved").textContent = "✓ salvo no seu computador, cifrado";
  await refresh();
};
$("check").onclick = async () => {
  $("checks").replaceChildren();
  const r = await act($("check"), () => window.invest.check());
  if (r.ok) $("checks").replaceChildren(...r.value.map((c) =>
    el("div", `${c.ok ? "✓" : c.skipped ? "–" : "✗"} ${c.name}: ${c.message}`, c.ok ? "ok" : c.skipped ? "muted" : "bad")));
};
$("gmail").onclick = async () => {
  const payload = { address: $("gmailAddress").value, password: $("gmailPassword").value };
  if (!payload.address || !payload.password) return void ($("error").textContent = "Preencha o e-mail e a senha de app.");
  const r = await act($("gmail"), () => window.invest.mailGmail(payload));
  if (r.ok) $("gmailPassword").value = "";
  await accounts();
};
$("outlook").onclick = async () => {
  await act($("outlook"), () => window.invest.mailOutlook());
  $("outlookCode").textContent = "";
  await accounts();
};
$("open").onclick = () => act($("open"), () => window.invest.open());

// ---------------------------------------------------------------- primeira abertura, sem cliques

const STEPS = [["uv", "Instalador do Python (uv)"], ["deno", "Áudio de vídeos (opcional)"],
  ["install", "Banco de dados, Python e bibliotecas"], ["open", "Abrir o Investiment Guide"]];
const MARKS = { ok: "✓", working: "…", waiting: "!", skipped: "–", error: "✗" };

function drawSteps(states) {
  $("steps").replaceChildren(...STEPS.map(([id, label]) => {
    const st = states[id] ?? { state: "pending" };
    const line = el("div", "", `step ${st.state}`);
    line.append(el("span", MARKS[st.state] ?? "·", "mark"), el("span", label),
      el("span", st.detail ?? "", "detail"));
    return line;
  }));
}

let states = {};
window.invest.onProgress((msg) => { states[msg.id] = msg; drawSteps(states); });

async function autoSetup() {
  states = {};
  drawSteps(states);
  $("retry").hidden = true;
  $("error").textContent = "";
  const r = await window.invest.auto();
  if (!r.ok) {
    const current = STEPS.find(([id]) => states[id]?.state === "working");
    if (current) states[current[0]] = { state: "error", detail: "" };
    drawSteps(states);
    $("error").textContent = r.error;
    $("retry").hidden = false;
  }
}
$("retry").onclick = autoSetup;

(async () => {
  await refresh();
  const { value: state } = await window.invest.state();
  // Configuração aberta pelo menu, com o app já instalado: mostra só as opções
  if (state?.installed) return void ($("advanced").open = true);
  $("auto").hidden = false;
  autoSetup();
})();
