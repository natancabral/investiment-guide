const { app, BrowserWindow, Menu, dialog, ipcMain, safeStorage, session, shell } = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
// No Linux a janela só mostra ícone se receber um (macOS e Windows usam o do executável)
const WINDOW_ICON = process.platform === "linux" ? { icon: path.join(__dirname, "icon.png") } : {};
const { extraPaths, venvExecutable, installCommand, manualSteps, startCommand, stopCommand, browserCandidates } = require("./platform");

let API_PORT = Number(process.env.INVEST_API_PORT || 28418); // trocada por uma livre se estiver ocupada
const DB_PORT = Number(process.env.INVEST_DB_PORT || 25440);
const PROJECT = process.env.INVEST_PROJECT || "investment-guide-app";
let API = `http://127.0.0.1:${API_PORT}`;
const MODEL = "gemma3:4b";
const SECRET_KEYS = ["BRAPI_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "MS_CLIENT_ID"];
// IAs na nuvem que substituem o Ollama (nome usado pelo analyzer → chave)
const CLOUD_AI = { claude: "ANTHROPIC_API_KEY", openai: "OPENAI_API_KEY", openrouter: "OPENROUTER_API_KEY" };

const WINDOWS = process.platform === "win32";
process.env.PATH = [process.env.PATH, ...extraPaths()].join(path.delimiter);

let win = null;
let setupWin = null;
let server = null;
let databaseStarted = false; // só para o Postgres na saída se o app o subiu nesta sessão
const startedByApp = new Map(); // requisitos que o app abriu (id → processo, ou true se abriu pelo sistema)

const data = (...p) => path.join(app.getPath("userData"), ...p);
const runtime = (...p) => data("runtime", ...p);
const venvBin = () => venvExecutable(runtime("analyzer", ".venv"), "analyzer");
const installedFlag = () => data("installed.json");
const isInstalled = () => fs.existsSync(installedFlag()) && fs.existsSync(venvBin());

/** Copia o código empacotado para uma pasta gravável. Configurações editadas são mantidas. */
function syncRuntime() {
  const repo = path.join(__dirname, "../..");
  const src = app.isPackaged ? path.join(process.resourcesPath, "runtime") : repo;
  const dashboard = app.isPackaged ? path.join(src, "dashboard") : path.join(repo, "dashboard/dist");
  const copy = (from, to) => fs.cpSync(from, to, { recursive: true, filter: (f) => !f.includes("__pycache__") });
  for (const dir of ["analyzer/src", "db", "dashboard"]) fs.rmSync(runtime(dir), { recursive: true, force: true });
  for (const item of ["analyzer/src", "analyzer/pyproject.toml", "analyzer/uv.lock", "db", "docker-compose.yml"])
    copy(path.join(src, item), runtime(item));
  copy(dashboard, runtime("dashboard"));
  fs.mkdirSync(runtime("config"), { recursive: true });
  // listas curadas que vêm com o app (ajustes do usuário ficam no banco) são sempre atualizadas
  const shipped = new Set(["institutions.yaml"]);
  for (const file of fs.readdirSync(path.join(src, "config")))
    if (shipped.has(file) || !fs.existsSync(runtime("config", file))) copy(path.join(src, "config", file), runtime("config", file));
}

function readSecrets() {
  try {
    return JSON.parse(safeStorage.decryptString(fs.readFileSync(data("secrets.bin"))));
  } catch {
    return {};
  }
}

function writeSecrets(values) {
  const next = readSecrets();
  for (const key of SECRET_KEYS) {
    if (values[key] === null) delete next[key];
    else if (typeof values[key] === "string" && values[key].trim()) next[key] = values[key].trim();
  }
  if (!safeStorage.isEncryptionAvailable())
    throw new Error("Não há cofre de senhas no sistema. No Linux, instale o gnome-keyring ou o KWallet e reabra o app.");
  fs.writeFileSync(data("secrets.bin"), safeStorage.encryptString(JSON.stringify(next)), { mode: 0o600 });
}

/** Sem Ollama instalado, a IA padrão passa a ser a primeira com chave salva (a aba IA do dashboard ainda manda). */
let ollamaMissing = false;
const cloudProvider = (secrets = readSecrets()) => Object.keys(CLOUD_AI).find((p) => secrets[CLOUD_AI[p]]);

const childEnv = () => ({
  ...process.env,
  ...readSecrets(),
  ...(ollamaMissing && cloudProvider() ? { LLM_PROVIDER: cloudProvider() } : {}),
  DATABASE_URL: `postgresql://invest:invest@127.0.0.1:${DB_PORT}/invest`,
  DB_PORT: String(DB_PORT),
  API_PORT: String(API_PORT),
  DASHBOARD_DIR: runtime("dashboard"),
  PYTHONUNBUFFERED: "1",
  PYTHONUTF8: "1", // no Windows o padrão seria cp1252
});

/** Roda um comando sem shell; devolve a saída e repassa cada linha para onLine. */
function run(cmd, args, { input, onLine, timeout } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { env: childEnv(), cwd: fs.existsSync(runtime()) ? runtime() : os.homedir(), timeout });
    let out = "";
    let err = "";
    const feed = (chunk, isErr) => {
      const text = chunk.toString();
      if (isErr) err = (err + text).slice(-4000);
      else out += text;
      if (onLine) text.split(/\r?\n|\r/).filter(Boolean).forEach(onLine);
    };
    child.stdout.on("data", (c) => feed(c, false));
    child.stderr.on("data", (c) => feed(c, true));
    child.on("error", reject);
    child.on("close", (code) => (code === 0 ? resolve(out) : reject(new Error((err || out).trim().slice(-800) || `${cmd} saiu com código ${code}`))));
    child.stdin.end(input ?? "");
  });
}

const works = (cmd, args) => run(cmd, args, { timeout: 20000 }).then(() => true, () => false);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(check, seconds, message) {
  for (let i = 0; i < seconds / 2; i++) {
    if (await check()) return;
    await sleep(2000);
  }
  throw new Error(message);
}

const PREREQS = {
  docker: {
    label: "Docker Desktop",
    installed: () => works("docker", ["--version"]),
    ready: () => works("docker", ["info"]),
    page: "https://www.docker.com/products/docker-desktop/",
  },
  uv: {
    label: "uv (instala o Python 3.13 e as bibliotecas)",
    installed: () => works("uv", ["--version"]),
    ready: () => works("uv", ["--version"]),
    page: "https://docs.astral.sh/uv/getting-started/installation/",
  },
  deno: {
    label: "Deno (usado para baixar o áudio de vídeos do YouTube)",
    installed: () => works("deno", ["--version"]),
    ready: () => works("deno", ["--version"]),
    page: "https://docs.deno.com/runtime/getting_started/installation/",
  },
  ollama: {
    label: "Ollama (IA local)",
    installed: () => works("ollama", ["--version"]),
    ready: () => works("ollama", ["list"]),
    page: "https://ollama.com/download",
  },
};

async function prereqStatus() {
  const out = [];
  for (const [id, p] of Object.entries(PREREQS)) {
    const installed = await p.installed();
    // a IA não impede a instalação: sem Ollama nem chave, o app abre com um aviso
    const optional = id === "ollama";
    out.push({ id, label: p.label, installed, optional, ready: installed && (await p.ready()) });
  }
  ollamaMissing = !out.find((p) => p.id === "ollama").installed;
  return out;
}

async function startPrereq(id) {
  const { cmd, args, detached } = startCommand(id);
  try {
    startedByApp.set(id, true);
    if (!detached) return void (await run(cmd, args));
    await new Promise((resolve, reject) => {
      // Ollama aberto pelo app: um modelo carregado e uma resposta por vez (cada uma reserva memória de contexto)
      const env = id === "ollama" ? { OLLAMA_MAX_LOADED_MODELS: "1", OLLAMA_NUM_PARALLEL: "1", ...childEnv() } : childEnv();
      const child = spawn(cmd, args, { env, detached: true, stdio: "ignore" });
      child.on("error", reject);
      child.on("spawn", () => { child.unref(); startedByApp.set(id, child); resolve(); });
    });
  } catch {
    throw new Error(notResponding(id));
  }
}

const notResponding = (id) => process.platform === "linux" && id === "docker"
  ? "O Docker não respondeu. Rode: sudo systemctl start docker. Seu usuário precisa estar no grupo docker (sudo usermod -aG docker $USER, depois saia e entre na sessão)."
  : `${PREREQS[id].label} não respondeu. Abra o aplicativo, conclua a primeira configuração e tente de novo.`;

async function fixPrereq(id, log) {
  const p = PREREQS[id];
  if (!p) throw new Error("requisito desconhecido");
  if (!(await p.installed())) {
    const command = installCommand(id, process.platform, { brew: await works("brew", ["--version"]) });
    try {
      if (!command) throw new Error("precisa ser instalado por você");
      await run(...command, { onLine: log });
      if (!(await p.installed())) throw new Error("instalou, mas o comando ainda não aparece");
    } catch (error) {
      await shell.openExternal(p.page);
      throw new Error(`Não consegui instalar por aqui. ${manualSteps(id)} Depois clique em Verificar. (${error.message.slice(-200)})`);
    }
  }
  if (startCommand(id) && !(await p.ready())) {
    await startPrereq(id);
    await waitFor(p.ready, 120, notResponding(id));
  }
}

const compose = (args, log) => run("docker", ["compose", "-p", PROJECT, "-f", runtime("docker-compose.yml"), ...args], { onLine: log });

async function startDatabase(log) {
  if (!(await PREREQS.docker.ready())) {
    await startPrereq("docker");
    await waitFor(PREREQS.docker.ready, 120, notResponding("docker"));
  }
  // as migrações rodam no próprio analyzer, na primeira conexão com o banco
  await compose(["up", "-d", "--wait", "postgres"], log);
  databaseStarted = true;
}

async function install(log) {
  syncRuntime();
  log("Subindo o banco de dados…");
  await startDatabase(log);
  log("Instalando Python 3.13 e bibliotecas (a primeira vez baixa alguns GB)…");
  await run("uv", ["sync", "--frozen", "--no-dev", "--python", "3.13", "--extra", "ai", "--extra", "browser",
    "--project", runtime("analyzer")], { onLine: log });
  await ensureBrowser(log);
  if (await PREREQS.ollama.ready()) {
    log(`Baixando o modelo ${MODEL}…`);
    let last = 0;
    await run("ollama", ["pull", MODEL], { onLine: (l) => { if (Date.now() - last > 1000) { last = Date.now(); log(l.replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "")); } } });
  } else if (cloudProvider()) {
    log(`Sem Ollama: a IA vai usar a chave salva (${cloudProvider()}). Dá para trocar na aba IA.`);
  } else {
    log("Aviso: nenhuma IA configurada. O app abre, mas resumos, análise de notícias e o plano com IA não vão funcionar direito."
      + " Instale o Ollama ou salve uma chave do Claude, da OpenAI ou do OpenRouter no passo 3.");
  }
  fs.writeFileSync(installedFlag(), JSON.stringify({ version: app.getVersion(), at: new Date().toISOString() }));
  log("Instalação concluída.");
}

/** O browser-use lê sites que dependem de JavaScript com um Chrome. Sem nenhum no sistema, baixa um Chromium
 * só para o app (na pasta do usuário, sem senha). Falhar aqui não impede o resto. */
async function ensureBrowser(log) {
  if (browserCandidates().some((p) => fs.existsSync(p))) return;
  log("Nenhum Chrome encontrado: baixando um Chromium para ler sites que dependem de JavaScript…");
  try {
    await run("uvx", ["playwright", "install", "chromium"], { onLine: log });
  } catch (error) {
    log(`Aviso: não consegui baixar o Chromium (${error.message.slice(-200)}). Só a leitura de alguns sites fica de fora.`
      + (process.platform === "linux" ? " No Linux, instalar o chromium pelo gerenciador de pacotes resolve." : ""));
  }
}

const portBusy = (port) => new Promise((resolve) => {
  const socket = net.connect(port, "127.0.0.1");
  socket.once("connect", () => { socket.destroy(); resolve(true); });
  socket.once("error", () => resolve(false));
});

/** Uma porta livre escolhida pelo sistema. */
const freePort = () => new Promise((resolve, reject) => {
  const probe = net.createServer();
  probe.once("error", reject);
  probe.listen(0, "127.0.0.1", () => { const { port } = probe.address(); probe.close(() => resolve(port)); });
});

/** Encerra o processo e os que ele abriu (Chromium do browser-use, yt-dlp…). No Windows, analyzer.exe só lança o
 * Python: taskkill /t leva a árvore toda. No macOS e no Linux o servidor roda num grupo de processos próprio. */
function killTree(child, signal = "SIGTERM") {
  if (!child?.pid || child.exitCode !== null || child.signalCode !== null) return;
  if (WINDOWS) return void spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"]);
  try { process.kill(-child.pid, signal); } catch { try { child.kill(signal); } catch { /* já saiu */ } }
}

/** Pede para encerrar e, se em `graceMs` não sair, força. */
function stopProcess(child, graceMs = 5000) {
  if (!child?.pid || child.exitCode !== null || child.signalCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    const timer = setTimeout(() => { killTree(child, "SIGKILL"); resolve(); }, graceMs);
    child.once("exit", () => { clearTimeout(timer); resolve(); });
    killTree(child);
  });
}

function stopServer() {
  const child = server;
  server = null;
  return stopProcess(child);
}

async function startServer() {
  await stopServer();
  ollamaMissing = !(await PREREQS.ollama.installed());
  if (await portBusy(API_PORT)) {
    // outro programa (ex.: a API de desenvolvimento) já usa a porta: sobe numa livre, sem aviso
    API_PORT = await freePort();
    API = `http://127.0.0.1:${API_PORT}`;
  }
  fs.mkdirSync(data("logs"), { recursive: true });
  const logFile = fs.openSync(data("logs", "analyzer.log"), "a");
  const child = spawn(venvBin(), ["serve", "--port", String(API_PORT)],
    { env: childEnv(), cwd: runtime(), stdio: ["ignore", logFile, logFile], detached: !WINDOWS });
  fs.closeSync(logFile);
  server = child;
  let exited = false;
  child.on("error", () => { exited = true; });
  child.on("exit", () => { exited = true; if (server === child) server = null; });
  await waitFor(async () => {
    if (exited) throw new Error(`O serviço parou ao subir. Veja ${data("logs", "analyzer.log")}`);
    return fetch(`${API}/api/health`).then((r) => r.ok, () => false);
  }, 90, "A API não respondeu a tempo.");
}

/** Links externos vão para o navegador; a janela não sai do próprio app. */
function lockNavigation(window, allowed) {
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event, url) => { if (!url.startsWith(allowed)) event.preventDefault(); });
}

/** O Electron concede qualquer permissão pedida por uma página. Aqui só o dashboard e a configuração podem
 * copiar para a área de transferência; câmera, microfone, notificações, localização etc. são negados. */
const ALLOWED_PERMISSIONS = new Set(["clipboard-sanitized-write"]);
const isAppOrigin = (url) => {
  try {
    const { protocol, origin } = new URL(url);
    return protocol === "file:" || origin === API;
  } catch {
    return false;
  }
};

function lockPermissions() {
  const ses = session.defaultSession;
  ses.setPermissionRequestHandler((_wc, permission, callback, details) =>
    callback(ALLOWED_PERMISSIONS.has(permission) && isAppOrigin(details.requestingUrl)));
  ses.setPermissionCheckHandler((_wc, permission, origin) => ALLOWED_PERMISSIONS.has(permission) && isAppOrigin(origin));
  ses.setDevicePermissionHandler(() => false);
}

function showSetup() {
  if (setupWin) return setupWin.focus();
  setupWin = new BrowserWindow({ width: 760, height: 860, title: "Configuração", ...WINDOW_ICON,
    webPreferences: { preload: path.join(__dirname, "preload.js") } });
  lockNavigation(setupWin, "file://");
  setupWin.loadFile(path.join(__dirname, "setup.html"));
  setupWin.on("closed", () => { setupWin = null; });
}

async function openDashboard() {
  syncRuntime();
  await startDatabase();
  if (await PREREQS.ollama.installed()) PREREQS.ollama.ready().then((ok) => ok || startPrereq("ollama")).catch(() => {});
  await startServer();
  if (!win) {
    win = new BrowserWindow({ width: 1280, height: 860, title: "Investiment Guide", ...WINDOW_ICON });
    lockNavigation(win, API);
    win.on("closed", () => { win = null; });
  }
  await win.loadURL(API);
  win.show();
  setupWin?.close();
}

/** Ao sair: para o analyzer (API, agendador e o que ele abriu), o Postgres do app e o Ollama, se foi o app que o abriu.
 * O Docker fica aberto: outros programas podem usá-lo. */
async function shutdown() {
  for (const w of BrowserWindow.getAllWindows()) w.destroy();
  const limit = (promise, ms) => Promise.race([promise, new Promise((resolve) => setTimeout(resolve, ms))]).catch(() => {});
  await Promise.all([
    limit(stopServer(), 8000),
    limit(stopOllama(), 8000),
    databaseStarted && limit(compose(["stop", "-t", "10", "postgres"]), 20000),
  ]);
}

async function stopOllama() {
  const started = startedByApp.get("ollama");
  if (!started) return;
  if (started !== true && !WINDOWS) return stopProcess(started);  // `ollama serve` aberto pelo app no Linux
  const cmd = stopCommand("ollama");
  if (cmd) await run(cmd.cmd, cmd.args).catch(() => {});
}

async function boot() {
  if (!isInstalled()) return showSetup();
  const splash = new BrowserWindow({ width: 420, height: 200, frame: false, resizable: false, ...WINDOW_ICON });
  splash.loadFile(path.join(__dirname, "splash.html"));
  try {
    await openDashboard();
  } catch (error) {
    showSetup();
    dialog.showErrorBox("Não foi possível abrir", error.message);
  } finally {
    splash.destroy();
  }
}

function handle(channel, fn) {
  ipcMain.handle(channel, async (event, arg) => {
    // só a janela de configuração fala com o processo principal
    if (!setupWin || event.sender !== setupWin.webContents) throw new Error("origem não autorizada");
    try {
      return { ok: true, value: await fn(arg, (line) => !event.sender.isDestroyed() && event.sender.send("log", line)) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });
}

async function mail(action, payload, onLine) {
  if (!isInstalled()) throw new Error("conclua a instalação antes");
  await startDatabase();
  const out = await run(venvBin(), ["mail", action], { input: payload && JSON.stringify(payload), onLine });
  const last = JSON.parse(out.trim().split("\n").pop());
  if (last.ok === false) throw new Error(last.error);
  return last;
}

handle("state", async () => ({
  prereqs: await prereqStatus(),
  installed: isInstalled(),
  platform: process.platform,
  hasCloudAi: Boolean(cloudProvider()),
  keys: Object.fromEntries(SECRET_KEYS.map((k) => [k, Boolean(readSecrets()[k])])),
}));
handle("fix", fixPrereq);
handle("install", (_, log) => install(log));
handle("keys", (values) => writeSecrets(values ?? {}));
handle("check", async () => {
  if (!isInstalled()) throw new Error("conclua a instalação antes");
  return JSON.parse((await run(venvBin(), ["check"])).trim().split("\n").pop());
});
handle("mail:list", async () => (await mail("list")).accounts);
handle("mail:gmail", (payload) => mail("add-gmail", payload));
handle("mail:remove", (payload) => mail("remove", payload));
handle("mail:outlook", (_, log) => mail("add-outlook", null, (line) => {
  let msg;
  try { msg = JSON.parse(line); } catch { return; }
  if (!msg.code) return;
  log(`Digite o código ${msg.code} em ${msg.url}`);
  if (/^https:\/\/([\w-]+\.)*(microsoft|microsoftonline|live)\.com\//.test(msg.url)) shell.openExternal(msg.url);
}));
handle("open", openDashboard);

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => (win ?? setupWin)?.focus());
  app.whenReady().then(() => {
    lockPermissions();
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: app.name, submenu: [
        { role: "about" },
        { label: "Configuração…", accelerator: "CmdOrCtrl+,", click: showSetup },
        { label: "Abrir pasta de dados e logs", click: () => shell.openPath(app.getPath("userData")) },
        { type: "separator" }, ...(process.platform === "darwin" ? [{ role: "hide" }] : []), { role: "quit" },
      ] },
      { role: "editMenu" }, { role: "viewMenu" }, { role: "windowMenu" },
    ]));
    boot();
    app.on("activate", () => {
      if (win || setupWin) return;
      if (server) {
        win = new BrowserWindow({ width: 1280, height: 860, title: "Investiment Guide", ...WINDOW_ICON });
        lockNavigation(win, API);
        win.on("closed", () => { win = null; });
        win.loadURL(API);
      } else boot();
    });
  });
  // fechar a última janela encerra o app, inclusive no Mac (antes ele seguia no Dock coletando dados)
  app.on("window-all-closed", () => app.quit());
  let quitting = false;
  app.on("before-quit", (event) => {
    if (quitting) return;
    quitting = true;
    event.preventDefault();
    shutdown().finally(() => app.exit(0));
  });
}
