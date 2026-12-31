// Postgres embutido: os binários vêm com o app (pacotes @embedded-postgres, sem Docker) e o banco fica na pasta
// de dados do usuário. Sem Electron, para poder testar com node.
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const VERSION_PACKAGE = (platform, arch) => `@embedded-postgres/${platform === "win32" ? "windows" : platform}-${arch}`;

/** Pasta bin dos binários: no app empacotado, em resources/postgres; rodando do código, no node_modules. */
function binDir({ packaged, resourcesPath, platform = process.platform, arch = process.arch } = {}) {
  if (packaged) return path.join(resourcesPath, "postgres", "bin");
  // o pacote só exporta um módulo ESM: o caminho vem direto do node_modules do desktop
  return path.join(__dirname, "..", "node_modules", VERSION_PACKAGE(platform, arch), "native", "bin");
}

/** Roda o comando e devolve o código de saída e a saída. `daemon`: o comando deixa um processo rodando (pg_ctl start).
 * No Windows esse processo herda os pipes de stdout/stderr e o `close` só viria quando ele saísse: o app travava em
 * "Iniciando o banco de dados…" com o banco já pronto. Então sem pipes (a saída do servidor vai para o -l) e fim no `exit`. */
function exec(cmd, args, { input, env, timeout = 120000, daemon = false } = {}) {
  return new Promise((resolve, reject) => {
    // pg_ctl/initdb não leem stdin e saem na hora: abrir o pipe e fechá-lo depois virava write EPIPE no app
    const child = spawn(cmd, args, {
      env: { ...process.env, ...env },
      windowsHide: true,
      timeout,
      stdio: daemon ? "ignore" : [input != null ? "pipe" : "ignore", "pipe", "pipe"],
    });
    let out = "";
    let done = false;
    const finish = (code) => {
      if (done) return;
      done = true;
      // solta a saída: se o comando deixou um filho segurando os pipes (Windows), eles ficariam abertos para sempre
      child.stdout?.destroy();
      child.stderr?.destroy();
      resolve({ code, out: out.trim() });
    };
    child.stdout?.on("data", (c) => { out += c; });
    child.stderr?.on("data", (c) => { out += c; });
    child.on("error", (error) => { if (!done) { done = true; reject(error); } });
    child.on("close", (code) => finish(code));
    // termina quando o processo sai, não quando a saída fecha: vale também para comandos sem `daemon` que deixem um
    // processo rodando. Os 300 ms dão tempo para o resto da saída chegar.
    child.on("exit", (code) => setTimeout(() => finish(code), daemon ? 0 : 300));
    if (!child.stdin) return;
    // postgres --single lê o SQL e pode sair antes do fim da escrita (no Windows o erro vem como EOF, não EPIPE)
    child.stdin.on("error", (error) => {
      if (!["EPIPE", "ECONNRESET", "EOF"].includes(error.code)) reject(error);
    });
    child.stdin.end(input);
  });
}

class LocalPostgres {
  constructor({ bin, dataDir, logFile, user = "invest", password = "invest", database = "invest" }) {
    Object.assign(this, { bin, dataDir, logFile, user, password, database });
  }

  exe(name) {
    return path.join(this.bin, process.platform === "win32" ? `${name}.exe` : name);
  }

  get initialised() {
    return fs.existsSync(path.join(this.dataDir, "PG_VERSION"));
  }

  /** Cria o cluster e o banco. Se falhar no meio, apaga o que criou para a próxima tentativa começar do zero. */
  async init() {
    fs.mkdirSync(path.dirname(this.dataDir), { recursive: true });
    const pwfile = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "invest-pg-")), "pw");
    fs.writeFileSync(pwfile, this.password, { mode: 0o600 });
    try {
      const init = await exec(this.exe("initdb"), ["-D", this.dataDir, "-U", this.user, `--pwfile=${pwfile}`,
        "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C"]);
      if (init.code !== 0) throw new Error(`initdb falhou: ${init.out.slice(-600)}`);
      // sem createdb entre os binários: o modo de usuário único cria o banco antes de o servidor subir
      const create = await exec(this.exe("postgres"), ["--single", "-D", this.dataDir, "postgres"],
        { input: `CREATE DATABASE ${this.database};\n` });
      if (create.code !== 0 || /ERROR/.test(create.out)) throw new Error(`não criou o banco: ${create.out.slice(-600)}`);
    } catch (error) {
      fs.rmSync(this.dataDir, { recursive: true, force: true });
      throw error;
    } finally {
      fs.rmSync(path.dirname(pwfile), { recursive: true, force: true });
    }
  }

  /** Porta do servidor deste cluster se ele já estiver rodando (o app fechou sem parar o banco), senão null. */
  async runningPort() {
    if (!this.initialised) return null;
    const status = await exec(this.exe("pg_ctl"), ["status", "-D", this.dataDir], { timeout: 15000 });
    if (status.code !== 0) return null;
    try {
      return Number(fs.readFileSync(path.join(this.dataDir, "postmaster.pid"), "utf8").split(/\r?\n/)[3]) || null;
    } catch {
      return null;
    }
  }

  /** Sobe o servidor (só em 127.0.0.1) e espera aceitar conexões. Devolve a porta em uso. */
  async start(port) {
    if (!this.initialised) await this.init();
    const running = await this.runningPort();
    if (running) return running;
    fs.mkdirSync(path.dirname(this.logFile), { recursive: true });
    const r = await exec(this.exe("pg_ctl"), ["start", "-D", this.dataDir, "-w", "-t", "90", "-l", this.logFile,
      "-o", `-p ${port} -c listen_addresses=127.0.0.1`], { daemon: true });
    if (r.code !== 0) {
      let tail = "";
      try { tail = fs.readFileSync(this.logFile, "utf8").slice(-600); } catch { /* sem log */ }
      throw new Error(`O banco de dados não subiu: ${(tail || r.out).trim().slice(-600)}`);
    }
    return port;
  }

  /** Parada rápida e limpa (pg_ctl também funciona no Windows, onde não há sinais). */
  async stop() {
    if (!(await this.runningPort())) return;
    await exec(this.exe("pg_ctl"), ["stop", "-D", this.dataDir, "-m", "fast", "-w", "-t", "20"]);
  }
}

module.exports = { LocalPostgres, binDir, VERSION_PACKAGE, exec };
