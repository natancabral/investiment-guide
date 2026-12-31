const { app, BrowserWindow, Menu, dialog, ipcMain, safeStorage, session, shell } = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
// No Linux a janela só mostra ícone se receber um (macOS e Windows usam o do executável)
const WINDOW_ICON = process.platform === "linux" ? { icon: path.join(__dirname, "icon.png") } : {};
const { extraPaths, venvExecutable, installCommands, manualSteps, startCommand, stopCommand, browserCandidates,
  longPathRisk, isLongPathError, longPathAdvice } = require("./platform");
const { LocalPostgres, binDir, VERSION_PACKAGE } = require("./postgres");
const { upgradeIfNeeded } = require("./pg-upgrade");
const { createLog, readLog, LOG_FILES } = require("./applog");

let API_PORT = Number(process.env.INVEST_API_PORT || 28418); // trocada por uma livre se estiver ocupada
let DB_PORT = Number(process.env.INVEST_DB_PORT || 25441); // trocada por uma livre se estiver ocupada
const LEGACY_DB_PORT = Number(process.env.INVEST_LEGACY_DB_PORT || 25440); // banco antigo, no Docker (só para trazer os dados)
const PROJECT = process.env.INVEST_PROJECT || "investment-guide-app";
let API = `http://127.0.0.1:${API_PORT}`;
const MODEL = "gemma3:4b";
const SECRET_KEYS = ["BRAPI_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "MS_CLIENT_ID", "PLUGGY_CLIENT_ID",
  "PLUGGY_CLIENT_SECRET"];
// IAs na nuvem que substituem o Ollama (nome usado pelo analyzer → chave)
const CLOUD_AI = { claude: "ANTHROPIC_API_KEY", openai: "OPENAI_API_KEY", openrouter: "OPENROUTER_API_KEY" };

// pasta de dados separada, para testar uma instalação do zero sem tocar na de verdade
if (process.env.INVEST_USER_DATA) app.setPath("userData", process.env.INVEST_USER_DATA);
const WINDOWS = process.platform === "win32";
// Windows: o mesmo id do atalho que o instalador cria; sem ele a barra de tarefas e as notificações não agrupam o app
if (WINDOWS) app.setAppUserModelId("dev.investguide.desktop");
process.env.PATH = [process.env.PATH, ...extraPaths()].join(path.delimiter);

let win = null;
let quitting = false; // fechando: erros de carregamento a partir daqui são esperados e não viram aviso
let setupWin = null;
let server = null;
let databaseStarted = false; // só para o Postgres na saída se ele subiu nesta sessão
const startedByApp = new Map(); // requisitos que o app abriu (id → processo, ou true se abriu pelo sistema)

const data = (...p) => path.join(app.getPath("userData"), ...p);
// logs/app.log: cada fase da abertura, avisos e erros, gravados na hora (a tela de logs lê daqui)
const applog = createLog(() => data("logs"));
let splashWin = null;
let logsWin = null;
/** Linha no log a cada 10 s enquanto a promessa não termina: mostra que a etapa segue esperando, e há quanto tempo. */
function heartbeat(label, promise) {
  const started = Date.now();
  const timer = setInterval(() => applog.info(`ainda esperando: ${label} (${Math.round((Date.now() - started) / 1000)}s)`), 10000);
  return promise.finally(() => clearInterval(timer));
}

/** Fase atual da abertura: vai para o app.log e para o texto da splash. */
function phase(text) {
  applog.info(text);
  if (splashWin && !splashWin.isDestroyed()) splashWin.webContents.send("splash:phase", text);
}
process.on("uncaughtException", (error) => {
  applog.error(`erro não tratado: ${error?.stack || error}`);
  // o mesmo aviso que o Electron mostraria, mas agora com o caminho dos logs
  if (!quitting) dialog.showErrorBox("Erro no Investiment Guide", `${error?.message || error}\n\nDetalhes em Logs (menu do app ou tela de abertura).`);
});
process.on("unhandledRejection", (reason) => applog.warn(`promessa rejeitada sem tratamento: ${reason?.stack || reason}`));
const runtime = (...p) => data("runtime", ...p);
const venvBin = () => venvExecutable(runtime("analyzer", ".venv"), "analyzer");
const installedFlag = () => data("installed.json");
const isInstalled = () => fs.existsSync(installedFlag()) && fs.existsSync(venvBin());

/** Copia o código empacotado para uma pasta gravável. Configurações editadas são mantidas. Diz se copiou (versão nova). */
function syncRuntime() {
  // app instalado: o código só muda com a versão. Recopiar a cada abertura apagava o cache de bytecode do Python
  const stamp = runtime(".versao");
  if (app.isPackaged && fs.existsSync(venvBin()) && fs.existsSync(stamp)
    && fs.readFileSync(stamp, "utf8") === app.getVersion()) return false;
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
  fs.writeFileSync(stamp, app.getVersion());
  return true;
}

/** syncRuntime e limpa o cache da janela a cada abertura: o endereço é o mesmo entre versões, e a página guardada
 * de uma versão anterior seguia mostrando as telas antigas depois de atualizar. O painel é local, recarregar é rápido.
 * Só o cache HTTP sai: dados do site (localStorage, tema, avisos fechados) ficam. */
async function refreshRuntime() {
  const updated = syncRuntime();
  await session.defaultSession.clearCache().catch((error) => applog.warn(`não deu para limpar o cache: ${error}`));
  if (updated) applog.info(`versão ${app.getVersion()}: código copiado e cache limpo`);
}

/** Senhas decifradas uma vez ao abrir o app e mantidas em memória: as funções do cofre são assíncronas,
 * e o ambiente dos processos filhos é montado de forma síncrona. */
let secrets = {};
const readSecrets = () => secrets;

async function loadSecrets() {
  let file;
  try {
    file = fs.readFileSync(data("secrets.bin"));
  } catch {
    return;  // ainda não há senhas salvas
  }
  try {
    const { result, shouldReEncrypt } = await safeStorage.decryptStringAsync(file);
    secrets = JSON.parse(result);
    // a chave do cofre mudou: grava de novo com a chave atual
    if (shouldReEncrypt) await saveSecrets(secrets).catch(() => {});
  } catch {
    secrets = {};
  }
}

async function saveSecrets(next) {
  if (!(await safeStorage.isAsyncEncryptionAvailable()))
    throw new Error("Não há cofre de senhas no sistema. No Linux, instale o gnome-keyring ou o KWallet e reabra o app.");
  fs.writeFileSync(data("secrets.bin"), await safeStorage.encryptStringAsync(JSON.stringify(next)), { mode: 0o600 });
  secrets = next;
}

async function writeSecrets(values) {
  const next = { ...secrets };
  for (const key of SECRET_KEYS) {
    if (values[key] === null) delete next[key];
    else if (typeof values[key] === "string" && values[key].trim()) next[key] = values[key].trim();
  }
  await saveSecrets(next);
}

/** Sem Ollama instalado, a IA padrão passa a ser a primeira com chave salva (a aba IA do dashboard ainda manda). */
let ollamaMissing = false;
const cloudProvider = (secrets = readSecrets()) => Object.keys(CLOUD_AI).find((p) => secrets[CLOUD_AI[p]]);

const childEnv = () => ({
  ...Object.fromEntries(Object.entries(process.env).filter(([k]) => k !== "PYTHONDONTWRITEBYTECODE")),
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
function run(cmd, args, { input, onLine, timeout, env } = {}) {
  return new Promise((resolve, reject) => {
    // sem payload o comando não lê stdin: pipe aberto + end() virava write EPIPE se o processo já tivesse saído
    const child = spawn(cmd, args, { env: { ...childEnv(), ...env }, windowsHide: true,
      cwd: fs.existsSync(runtime()) ? runtime() : os.homedir(), timeout,
      stdio: [input != null ? "pipe" : "ignore", "pipe", "pipe"] });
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
    let done = false;
    const finish = (code) => {
      if (done) return;
      done = true;
      child.stdout.destroy();
      child.stderr.destroy();
      if (code === 0) resolve(out);
      else reject(new Error((err || out).trim().slice(-800) || `${cmd} saiu com código ${code}`));
    };
    child.on("error", (error) => { if (!done) { done = true; reject(error); } });
    child.on("close", finish);
    // como em postgres.js: um programa que abre outro e sai (instalador do Ollama, pg_ctl) deixa os pipes com o
    // filho no Windows, e o "close" não chega. Termina pela saída do processo.
    child.on("exit", (code) => setTimeout(() => finish(code), 300));
    if (!child.stdin) return;
    child.stdin.on("error", (error) => {
      // no Windows a escrita num processo que já saiu dá "EOF", não "EPIPE"
      if (!["EPIPE", "ECONNRESET", "EOF"].includes(error.code)) reject(error);
    });
    child.stdin.end(input);
  });
}

const works = (cmd, args) => run(cmd, args, { timeout: 20000 }).then(() => true, () => false);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(check, seconds, message, everyMs = 2000, label = message) {
  const started = Date.now();
  const until = started + seconds * 1000;
  let beat = started;
  while (Date.now() < until) {
    // batimento a cada 10 s: na tela de logs dá para ver que está esperando, não travado
    if (label && Date.now() - beat >= 10000) {
      beat = Date.now();
      applog.info(`ainda esperando: ${label} (${Math.round((beat - started) / 1000)}s de ${seconds}s)`);
    }
    const left = Math.max(1, until - Date.now());
    // um check pendurado (fetch sem resposta, PowerShell no Windows) não pode prender a splash para sempre
    let timer;
    const timed = new Promise((resolve) => { timer = setTimeout(() => resolve({ timeout: true }), Math.min(8000, left)); });
    const ran = Promise.resolve().then(check).then((ok) => ({ ok }), (error) => ({ error }));
    const result = await Promise.race([ran, timed]);
    clearTimeout(timer);
    if (result.timeout) { ran.catch(() => {}); applog.warn(`verificação demorando mais de 8s: ${label}`); }
    else if (result.error) throw result.error;
    else if (result.ok) return;
    await sleep(everyMs);
  }
  if (label) applog.error(`desisti de esperar: ${label} (${seconds}s)`);
  throw new Error(message);
}

const PREREQS = {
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
    optional: true,  // só o áudio de vídeos do YouTube depende dele
  },
  ollama: {
    label: "Ollama (IA local)",
    installed: () => works("ollama", ["--version"]),
    ready: () => works("ollama", ["list"]),
    page: "https://ollama.com/download",
    optional: true,  // sem IA o app abre; ela é instalada em segundo plano depois (ensureLocalAi)
  },
};

async function prereqStatus(log = () => {}) {
  // em paralelo e com cada resultado no log: num Windows lento cada comando pode levar segundos
  const out = await Promise.all(Object.entries(PREREQS).map(async ([id, p]) => {
    const t0 = Date.now();
    log(`conferindo ${id}…`);
    const installed = await p.installed();
    const ready = installed && (await p.ready());
    const s = ((Date.now() - t0) / 1000).toFixed(1);
    const line = `${id}: ${ready ? "pronto" : installed ? "instalado, ainda não respondeu" : "não encontrado"} (${s}s)`;
    applog.info(`checagem: ${line}`);
    log(line);
    return { id, label: p.label, installed, optional: Boolean(p.optional), ready };
  }));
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

const notResponding = (id) => `${PREREQS[id]?.label ?? id} não respondeu. Abra o aplicativo uma vez e tente de novo.`;

/** Erro que só a pessoa resolve (sem internet, antivírus bloqueando o instalador…). */
class NeedsPerson extends Error {}

/** Tenta cada forma de instalar, na ordem (Homebrew/winget, instalador oficial, download direto). */
async function installPrereq(id, log) {
  const p = PREREQS[id];
  const errors = [];
  for (const [cmd, args] of installCommands(id, process.platform, { brew: await works("brew", ["--version"]) })) {
    try {
      await run(cmd, args, { onLine: log });
      if (await p.installed()) return;
      errors.push(`${cmd}: instalou, mas o comando ainda não aparece`);
    } catch (error) {
      errors.push(`${cmd}: ${error.message.slice(-200)}`);
    }
  }
  throw new Error(errors.join(" | ") || "nenhuma forma de instalar neste sistema");
}

async function fixPrereq(id, log, { auto = false } = {}) {
  const p = PREREQS[id];
  if (!p) throw new Error("requisito desconhecido");
  if (!(await p.installed())) {
    try {
      await installPrereq(id, log);
    } catch (error) {
      if (!auto || !p.optional) await shell.openExternal(p.page);
      throw new NeedsPerson(`${manualSteps(id)} (${error.message.slice(-300)})`);
    }
  }
  if (startCommand(id) && !(await p.ready())) {
    await startPrereq(id);
    await waitFor(p.ready, 120, notResponding(id));
  }
}

/** Postgres embutido: vem com o app e guarda os dados em <pasta de dados>/pgdata. Nada de Docker. */
const postgres = new LocalPostgres({
  bin: binDir({ packaged: app.isPackaged, resourcesPath: process.resourcesPath }),
  dataDir: data("pgdata"),
  logFile: data("logs", "postgres.log"),
});
let databaseUp = null;

async function startDatabase(log = () => {}) {
  databaseUp ??= (async () => {
    applog.info(`banco: conferindo a versão dos dados em ${data("pgdata")}`);
    await upgradeDatabase(log);
    const fresh = !postgres.initialised;
    if (fresh) log("Criando o banco de dados…");
    applog.info("banco: conferindo se já está rodando (pg_ctl status)");
    if (!(await postgres.runningPort()) && (await portBusy(DB_PORT))) DB_PORT = await freePort();
    applog.info(`banco: iniciando o Postgres na porta ${DB_PORT} (pg_ctl start; log em ${data("logs", "postgres.log")})`);
    DB_PORT = await postgres.start(DB_PORT);
    databaseStarted = true;
    // as migrações rodam no próprio analyzer, na primeira conexão com o banco
    if (fresh && isInstalled()) {
      try {
        await importFromDocker(log);
      } catch (error) {
        // banco novo e vazio: apaga para a próxima abertura tentar trazer os dados de novo
        await postgres.stop().catch(() => {});
        databaseStarted = false;
        fs.rmSync(data("pgdata"), { recursive: true, force: true });
        throw error;
      }
    }
  })();
  try {
    await databaseUp;
  } catch (error) {
    databaseUp = null;
    throw error;
  }
}

/** App com uma versão maior nova do Postgres e dados da anterior: os dados vão para um cluster novo (src/pg-upgrade.js).
 * A cópia usa o analyzer, que já está instalado sempre que há dados. */
async function upgradeDatabase(log) {
  await upgradeIfNeeded(postgres, {
    pkg: VERSION_PACKAGE(process.platform, process.arch),
    workDir: data("tmp"),
    port: freePort,
    startNew: async () => {
      DB_PORT = await postgres.start(await freePort());
      databaseStarted = true;
    },
    copy: (url) => {
      if (!fs.existsSync(venvBin())) throw new Error("o ambiente Python do app não está instalado");
      return run(venvBin(), ["db-import", "--from", url], { onLine: log });
    },
    log,
  });
}

/** Quem já usava o app tinha o banco no Docker: na primeira abertura desta versão, os dados vêm para o banco
 * embutido. O banco antigo fica intocado no Docker. */
async function importFromDocker(log) {
  const volume = `${PROJECT}_pgdata`;
  if (!(await works("docker", ["--version"]))) return;
  if (!(await works("docker", ["info"]))) {
    log("Abrindo o Docker uma última vez para trazer seus dados do banco antigo…");
    const { cmd, args } = startCommand("docker");
    await run(cmd, args).catch(() => {});
    await waitFor(() => works("docker", ["info"]), 180,
      "Seus dados ainda estão no banco antigo, dentro do Docker, que não abriu. Abra o Docker Desktop e depois o app de novo.");
  }
  if (!(await works("docker", ["volume", "inspect", volume]))) return;
  log("Trazendo seus dados do banco antigo (Docker) para o banco novo…");
  const legacy = { env: { DB_PORT: String(LEGACY_DB_PORT) }, onLine: log };
  const compose = (...args) => run("docker", ["compose", "-p", PROJECT, "-f", runtime("docker-compose.yml"), ...args], legacy);
  await compose("up", "-d", "--wait", "postgres");
  try {
    await run(venvBin(), ["db-import", "--from", `postgresql://invest:invest@127.0.0.1:${LEGACY_DB_PORT}/invest`], { onLine: log });
  } finally {
    await compose("stop", "-t", "10", "postgres").catch(() => {});
  }
  log("Dados trazidos. O Docker não é mais usado pelo app; o banco antigo continua lá, se quiser conferir.");
}

/** Banco, Python e bibliotecas. `progress` recebe cada etapa ({ id, state, detail }) para a tela de instalação. */
async function install(log, progress = () => {}) {
  await refreshRuntime();
  progress({ id: "python", state: "working", detail: "a primeira vez baixa alguns GB; pode levar uns minutos" });
  log("Instalando Python 3.13 e bibliotecas (a primeira vez baixa alguns GB)…");
  const venv = runtime("analyzer", ".venv");
  const budget = longPathRisk(venv);
  if (budget !== null && !(await longPathsEnabled())) {
    applog.warn(`caminho da pasta do app longo (sobram ${budget} caracteres) e caminhos longos desligados no Windows`);
    log("Aviso: a pasta do app tem um caminho longo e o Windows está com caminhos longos desligados; se a instalação falhar, siga a instrução que aparecer.");
  }
  // --compile-bytecode: compila as bibliotecas já aqui, e a primeira abertura não espera por isso
  await run("uv", ["sync", "--frozen", "--no-dev", "--compile-bytecode", "--python", "3.13", "--extra", "ai", "--extra", "browser",
    "--project", runtime("analyzer")], { onLine: log }).catch((error) => {
    if (WINDOWS && isLongPathError(error.message)) throw new Error(longPathAdvice(venv));
    throw error;
  });
  progress({ id: "python", state: "ok" });
  progress({ id: "database", state: "working", detail: "criando o banco no seu computador" });
  await startDatabase(log);
  progress({ id: "database", state: "ok" });
  await ensureBrowser(log, progress);
  // a IA não segura a instalação: o modelo local (alguns GB) baixa em segundo plano com o app já aberto
  fs.writeFileSync(installedFlag(), JSON.stringify({ version: app.getVersion(), at: new Date().toISOString() }));
  log("Instalação concluída.");
}

const REQUIRED = Object.keys(PREREQS).filter((id) => !PREREQS[id].optional);

/** Espera a pessoa resolver algo fora do app, conferindo a cada 3 s. Para se a janela de configuração fechar. */
async function waitForPerson(check) {
  while (setupWin) {
    if (await check().catch(() => false)) return;
    await sleep(3000);
  }
  throw new Error("configuração fechada");
}

/** Deixa um requisito pronto sem cliques. Quando só a pessoa resolve, abre a página, avisa e segue sozinho depois. */
async function ensurePrereq(id, log, progress) {
  const p = PREREQS[id];
  if (await p.ready()) return progress({ id, state: "ok" });
  progress({ id, state: "working", detail: (await p.installed()) ? "abrindo…" : "instalando…" });
  try {
    await fixPrereq(id, log, { auto: true });
  } catch (error) {
    if (p.optional) return progress({ id, state: "skipped", detail: "fica para depois (opcional)" });
    progress({ id, state: "waiting", detail: error instanceof NeedsPerson ? error.message
      : `${error.message} Continuo sozinho assim que ele responder.` });
    await waitForPerson(p.installed);
    if (startCommand(id) && !(await p.ready())) await startPrereq(id).catch(() => {});
    await waitForPerson(p.ready);
  }
  progress({ id, state: "ok" });
}

/** Windows: a opção LongPathsEnabled ligada aceita caminhos de mais de 260 caracteres. Sem conseguir ler, supõe desligada. */
async function longPathsEnabled() {
  const out = await run("reg", ["query", "HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem", "/v", "LongPathsEnabled"],
    { timeout: 5000 }).catch(() => "");
  return /LongPathsEnabled\s+REG_DWORD\s+0x1\b/i.test(out);
}

/** Instala tudo o que falta, sem botões. Na primeira abertura já abre o app no fim; ao reinstalar pela
 * configuração (`open: false`), só instala. */
async function autoSetup(log, progress, { open = true } = {}) {
  for (const id of Object.keys(PREREQS)) {
    if (id === "ollama") continue;  // vem depois, em segundo plano
    await ensurePrereq(id, log, progress);
  }
  await install(log, progress);
  if (!open) return;
  progress({ id: "open", state: "working", detail: "abrindo…" });
  await openDashboard();
}

/** Opcionais em segundo plano, com o app já aberto: o Deno, se faltar, e a IA local (Ollama e o modelo) se não houver
 * chave de IA na nuvem. Roda a cada abertura até dar certo. Falhar aqui não atrapalha nada: o app segue sem eles. */
let backgroundRunning = false;
async function ensureOptional() {
  if (backgroundRunning) return;
  backgroundRunning = true;
  fs.mkdirSync(data("logs"), { recursive: true });
  const logFile = data("logs", "segundo-plano.log");
  const log = (line) => fs.appendFileSync(logFile, `${new Date().toISOString()} ${line.replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "")}\n`);
  try {
    if (!(await PREREQS.deno.installed())) {
      log("Instalando o Deno…");
      await installPrereq("deno", log).catch((error) => log(`Deno não instalou: ${error.message}`));
    }
    if (cloudProvider()) return;
    if (os.totalmem() < 8 * 1024 ** 3) return log(`Pouca memória (${Math.round(os.totalmem() / 1024 ** 3)} GB) para IA local: use uma chave na nuvem.`);
    if (!(await PREREQS.ollama.installed())) {
      log("Instalando o Ollama…");
      await installPrereq("ollama", log);
    }
    if (!(await PREREQS.ollama.ready())) {
      await startPrereq("ollama");
      await waitFor(PREREQS.ollama.ready, 120, notResponding("ollama"));
    }
    if ((await run("ollama", ["list"])).includes(MODEL)) return;
    log(`Baixando o modelo ${MODEL}…`);
    let last = 0;
    await run("ollama", ["pull", MODEL], { onLine: (l) => { if (Date.now() - last > 5000) { last = Date.now(); log(l); } } });
    log("IA local pronta.");
  } catch (error) {
    log(`IA local não ficou pronta: ${error.message}`);
  } finally {
    backgroundRunning = false;
  }
}

/** O browser-use lê sites que dependem de JavaScript com um Chrome. Sem nenhum no sistema, baixa um Chromium
 * só para o app (na pasta do usuário, sem senha). Falhar aqui não impede o resto. */
async function ensureBrowser(log, progress = () => {}) {
  if (browserCandidates().some((p) => fs.existsSync(p))) return progress({ id: "browser", state: "ok", detail: "usa o navegador que já está no computador" });
  progress({ id: "browser", state: "working", detail: "baixando um Chromium só para o app" });
  log("Nenhum Chrome encontrado: baixando um Chromium para ler sites que dependem de JavaScript…");
  try {
    await run("uvx", ["playwright", "install", "chromium"], { onLine: log });
    progress({ id: "browser", state: "ok" });
  } catch (error) {
    progress({ id: "browser", state: "skipped", detail: "não baixou; só a leitura de alguns sites fica de fora" });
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

/** Servidores desta instalação que ficaram rodando sem o app (fechado à força, Ctrl+C no npm start, travou).
 * Só pega o executável da pasta de dados deste app, com o comando serve. */
async function orphanServers() {
  const exe = venvBin();
  if (WINDOWS) {
    const ps = `Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*${exe.replace(/'/g, "''")}* serve*' }`
      + " | ForEach-Object { $_.ProcessId }";
    const out = await run("powershell.exe", ["-NoProfile", "-Command", ps], { timeout: 15000 }).catch(() => "");
    return out.split(/\s+/).map(Number).filter(Boolean);
  }
  const out = await run("ps", ["-Ao", "pid=,args="]).catch(() => "");
  return out.split("\n").map((l) => l.trim().match(/^(\d+)\s+(.*)$/)).filter(Boolean)
    .filter(([, , args]) => args.includes(exe) && / serve( |$)/.test(args)).map(([, pid]) => Number(pid));
}

async function stopOrphans() {
  const mine = server?.pid;
  const orphans = (await orphanServers()).filter((pid) => pid !== mine);
  for (const pid of orphans) {
    if (WINDOWS) spawnSync("taskkill", ["/pid", String(pid), "/t", "/f"]);
    else try { process.kill(-pid, "SIGTERM"); } catch { try { process.kill(pid, "SIGTERM"); } catch { /* já saiu */ } }
  }
  // dá tempo de liberarem a porta de sempre, para não subir mais um numa porta nova
  if (orphans.length) await waitFor(async () => !(await portBusy(API_PORT)), 16, "").catch(() => {});
}

async function startServer() {
  phase("Encerrando serviços de aberturas anteriores…");
  await stopServer();
  await stopOrphans();
  phase("Conferindo a IA local (opcional)…");
  // Ollama é opcional: se o comando travar, o app abre mesmo assim; lento não é ausente, então mantém o que já se sabia
  const ollama = await Promise.race([PREREQS.ollama.installed(), sleep(4000).then(() => null)]);
  if (ollama !== null) ollamaMissing = !ollama;
  if (await portBusy(API_PORT)) {
    // outro programa (ex.: a API de desenvolvimento) já usa a porta: sobe numa livre, sem aviso
    API_PORT = await freePort();
    API = `http://127.0.0.1:${API_PORT}`;
  }
  fs.mkdirSync(data("logs"), { recursive: true });
  const logFile = fs.openSync(data("logs", "analyzer.log"), "a");
  // stdin fica como um pipe aberto: se o app morrer de qualquer jeito, o servidor percebe e se encerra
  const child = spawn(venvBin(), ["serve", "--port", String(API_PORT)],
    { env: { ...childEnv(), INVEST_EXIT_WITH_PARENT: "1" }, cwd: runtime(), stdio: ["pipe", logFile, logFile],
      detached: !WINDOWS, windowsHide: true });
  fs.closeSync(logFile);
  server = child;
  let exited = false;
  child.on("error", () => { exited = true; });
  child.on("exit", (code, signal) => {
    exited = true;
    if (server === child) server = null;
    if (!quitting) applog.warn(`o serviço (analyzer) saiu: código ${code ?? "-"}${signal ? `, sinal ${signal}` : ""}`);
  });
  phase(`Iniciando o serviço na porta ${API_PORT}…`);
  try {
    await waitFor(async () => {
      if (exited) throw new Error("O serviço parou ao subir.");
      return fetch(`${API}/api/health`, { signal: AbortSignal.timeout(3000) }).then((r) => r.ok, () => false);
    }, 90, "O serviço não respondeu em 90 segundos.", 250, `o serviço responder em ${API}/api/health (veja Serviço)`);
  } catch (error) {
    // não deixa um serviço travado para trás, e o aviso já diz o motivo que o Python escreveu
    await stopServer().catch(() => {});
    const tail = lastLines(data("logs", "analyzer.log"), 12);
    applog.error(`o serviço não subiu; fim do analyzer.log:\n${tail || "(vazio)"}`);
    throw new Error(`${error.message}${tail ? `\n\nÚltimas linhas do serviço:\n${tail}` : ""}`);
  }
  applog.info("serviço respondeu");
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

function showSetup(hash) {
  if (setupWin) {
    setupWin.focus();
    if (hash) setupWin.webContents.executeJavaScript(`location.hash=${JSON.stringify(hash)}`).catch(() => {});
    return setupWin;
  }
  setupWin = new BrowserWindow({ width: 980, height: 820, minWidth: 420, minHeight: 520, title: "Configuração", ...WINDOW_ICON,
    webPreferences: { preload: path.join(__dirname, "preload.js") } });
  lockNavigation(setupWin, "file://");
  setupWin.loadFile(path.join(__dirname, "setup.html"), hash ? { hash } : undefined);
  setupWin.on("closed", () => { setupWin = null; });
  return setupWin;
}

/** Últimas n linhas de um arquivo de log (lê só o fim), para mostrar no aviso de erro. */
function lastLines(file, n) {
  try {
    const { text } = readLog(path.dirname(file), Object.keys(LOG_FILES).find((id) => LOG_FILES[id].file === path.basename(file)));
    return text.split(/\r?\n/).filter((l) => l.trim()).slice(-n).join("\n").slice(-1500);
  } catch {
    return "";
  }
}

/** Janela que mostra os logs ao vivo: abre por cima da splash e da configuração. */
function showLogs(hash) {
  if (logsWin) { logsWin.show(); logsWin.focus(); return logsWin; }
  logsWin = new BrowserWindow({ width: 980, height: 680, minWidth: 480, minHeight: 360, title: "Logs", ...WINDOW_ICON,
    webPreferences: { preload: path.join(__dirname, "logs-preload.js") } });
  lockNavigation(logsWin, "file://");
  logsWin.loadFile(path.join(__dirname, "logs.html"), hash ? { hash } : undefined);
  logsWin.on("closed", () => { logsWin = null; });
  return logsWin;
}

/** Tempo de cada fase da abertura, em logs/abertura.log: mostra onde a espera está. */
function stopwatch() {
  const t0 = Date.now();
  let last = t0;
  const parts = [];
  return {
    lap(name) {
      const now = Date.now();
      parts.push(`${name} ${((now - last) / 1000).toFixed(1)}s`);
      applog.info(`ok: ${name} em ${((now - last) / 1000).toFixed(1)}s`);
      last = now;
    },
    save() {
      fs.mkdirSync(data("logs"), { recursive: true });
      fs.appendFileSync(data("logs", "abertura.log"),
        `${new Date().toISOString()} total ${((Date.now() - t0) / 1000).toFixed(1)}s: ${parts.join(", ")}\n`);
    },
  };
}

async function openDashboard() {
  const t = stopwatch();
  phase("Preparando os arquivos do app…");
  await refreshRuntime();
  t.lap("copiar código");
  phase("Iniciando o banco de dados…");
  await heartbeat("o banco de dados subir", startDatabase((line) => applog.info(line)));
  t.lap("banco");
  applog.info(`banco na porta ${DB_PORT}`);
  PREREQS.ollama.installed().then((ok) => ok && PREREQS.ollama.ready().then((up) => up || startPrereq("ollama"))).catch(() => {});
  await startServer();
  t.lap("servidor");
  if (!win) {
    win = new BrowserWindow({ width: 1280, height: 860, title: "Investiment Guide", show: false, ...WINDOW_ICON });
    lockNavigation(win, API);
    win.on("closed", () => { win = null; });
  }
  phase("Abrindo o painel…");
  await win.loadURL(API);
  if (quitting || !win || win.isDestroyed()) return;
  win.show();
  t.lap("página");
  applog.info("app aberto");
  t.save();
  setupWin?.close();
  ensureOptional();
}

/** Ao sair: para o analyzer (API, agendador e o que ele abriu), o Postgres do app e o Ollama, se foi o app que o abriu.
 * O Docker fica aberto: outros programas podem usá-lo. */
async function shutdown() {
  for (const w of BrowserWindow.getAllWindows()) w.destroy();
  const limit = (promise, ms) => Promise.race([promise, new Promise((resolve) => setTimeout(resolve, ms))]).catch(() => {});
  await Promise.all([
    limit(stopServer(), 8000),
    limit(stopOllama(), 8000),
    databaseStarted && limit(postgres.stop(), 25000),
  ]);
}

async function stopOllama() {
  const started = startedByApp.get("ollama");
  if (!started) return;
  if (started !== true && !WINDOWS) return stopProcess(started);  // `ollama serve` aberto pelo app no Linux
  const cmd = stopCommand("ollama");
  if (cmd) await run(cmd.cmd, cmd.args).catch(() => {});
}

/** A versão Intel (mac-x64) aberta num Mac com chip Apple roda pelo Rosetta: funciona, mas mais lenta. Avisa sem travar a abertura. */
function warnIntelBuildOnAppleChip() {
  applog.warn("versão Intel rodando pelo Rosetta num Mac com chip Apple: o certo é o instalador mac-arm64");
  dialog.showMessageBox({
    type: "info",
    message: "Esta é a versão para Mac com processador Intel",
    detail: "Seu Mac tem chip Apple (M1, M2, M3…). O app funciona assim, mas fica mais rápido com o instalador "
      + "que termina em mac-arm64.dmg.",
    buttons: ["Baixar a versão certa", "Continuar"],
    defaultId: 0,
    cancelId: 1,
  }).then(({ response }) => {
    if (response === 0) shell.openExternal("https://github.com/natancabral/investiment-guide/releases/latest");
  }).catch(() => {});
}

async function boot() {
  if (!isInstalled()) { applog.info("app ainda não instalado: abrindo a configuração"); return showSetup(); }
  applog.info(`abrindo ${app.getVersion()} em ${process.platform}-${process.arch} (${os.release()}), dados em ${app.getPath("userData")}`);
  if (process.platform === "darwin" && app.runningUnderARM64Translation) warnIntelBuildOnAppleChip();
  const splash = new BrowserWindow({ width: 420, height: 380, frame: false, resizable: false, show: false,
    backgroundColor: "#431193", center: true, ...WINDOW_ICON,
    webPreferences: { preload: path.join(__dirname, "splash-preload.js") } });
  splash.once("ready-to-show", () => !splash.isDestroyed() && splash.show());
  splash.loadFile(path.join(__dirname, "splash.html"));
  splashWin = splash;
  try {
    await openDashboard();
  } catch (error) {
    // fechar o app durante a abertura aborta o carregamento (ERR_ABORTED): não é erro, é só sair
    if (quitting) return;
    applog.error(`a abertura falhou: ${error?.stack || error}`);
    showSetup("chaves");
    showLogs("app");
    dialog.showErrorBox("Não foi possível abrir", error.message);
  } finally {
    if (!splash.isDestroyed()) splash.destroy();
    splashWin = null;
  }
}

function handle(channel, fn) {
  ipcMain.handle(channel, async (event, arg) => {
    // só a janela de configuração fala com o processo principal
    if (!setupWin || event.sender !== setupWin.webContents) throw new Error("origem não autorizada");
    try {
      const send = (channel) => (msg) => !event.sender.isDestroyed() && event.sender.send(channel, msg);
      // o que a configuração mostra também fica no app.log, para a tela de logs e para quem for ajudar
      const log = (line) => { applog.info(String(line).replace(/\x1b\[[0-9;?]*[a-zA-Z]/g, "")); send("log")(line); };
      return { ok: true, value: await fn(arg, log, send("progress")) };
    } catch (error) {
      applog.error(`${channel}: ${error?.stack || error}`);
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

handle("state", async (_, log) => ({
  prereqs: await prereqStatus(log),
  installed: isInstalled(),
  platform: process.platform,
  hasCloudAi: Boolean(cloudProvider()),
  keys: Object.fromEntries(SECRET_KEYS.map((k) => [k, Boolean(readSecrets()[k])])),
}));
handle("install", (_, log, progress) => autoSetup(log, progress, { open: false }));
handle("auto", (_, log, progress) => autoSetup(log, progress));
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
const fromSplash = (event) => Boolean(splashWin && !splashWin.isDestroyed() && event.sender === splashWin.webContents);
ipcMain.handle("splash:setup", (event) => { if (fromSplash(event)) showSetup("chaves"); });
ipcMain.handle("splash:logs", (event) => { if (fromSplash(event)) showLogs(); });
handle("logs:open", () => { showLogs(); });
// só a janela de logs lê os logs, e só os arquivos da lista
const fromLogs = (event) => {
  if (!logsWin || event.sender !== logsWin.webContents) throw new Error("origem não autorizada");
};
ipcMain.handle("logs:files", (event) => {
  fromLogs(event);
  return { ok: true, value: Object.entries(LOG_FILES).map(([id, f]) => ({ id, label: f.label })) };
});
ipcMain.handle("logs:read", (event, arg) => {
  fromLogs(event);
  try {
    return { ok: true, value: readLog(data("logs"), String(arg?.id), arg?.offset) };
  } catch (error) {
    return { ok: false, error: error.message };
  }
});
ipcMain.handle("logs:folder", (event) => {
  fromLogs(event);
  fs.mkdirSync(data("logs"), { recursive: true });
  return shell.openPath(data("logs"));
});

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => (win ?? setupWin)?.focus());
  app.whenReady().then(async () => {
    lockPermissions();
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: app.name, submenu: [
        { role: "about" },
        { label: "Configuração…", accelerator: "CmdOrCtrl+,", click: () => showSetup() },
        { label: "Ver logs…", accelerator: "CmdOrCtrl+Shift+L", click: () => showLogs() },
        { label: "Abrir pasta de dados e logs", click: () => shell.openPath(app.getPath("userData")) },
        { type: "separator" }, ...(process.platform === "darwin" ? [{ role: "hide" }] : []), { role: "quit" },
      ] },
      { role: "editMenu" }, { role: "viewMenu" }, { role: "windowMenu" },
    ]));
    await loadSecrets();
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
  app.on("before-quit", (event) => {
    // o shutdown fecha as janelas, o que pede para sair de novo: segura até banco e servidor pararem
    event.preventDefault();
    if (quitting) return;
    quitting = true;
    shutdown().finally(() => app.exit(0));  // app.exit não passa de novo por aqui
  });
}
