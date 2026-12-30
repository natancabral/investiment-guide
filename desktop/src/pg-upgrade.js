// Troca de versão maior do Postgres embutido (16 → 17…). A pasta de dados de uma versão maior não abre na outra, e o
// app só traz os binários da versão nova. Então, quando a pasta é de outra versão:
//   1. ela é renomeada para pgdata-pg<antiga> (e nunca é apagada pelo app);
//   2. os binários da versão antiga vêm do registro do npm (mesmo pacote @embedded-postgres do build, conferido pelo
//      hash do registro) e ficam numa pasta temporária do app;
//   3. o servidor antigo sobe nessa cópia, um cluster novo é criado e o analyzer copia tudo (db-import);
//   4. o servidor antigo para e os binários baixados são apagados.
// Se algo falha, o cluster novo é apagado e a pasta antiga volta ao nome de antes: a próxima abertura tenta de novo.
// Um arquivo de marcação na pasta de dados cobre o app fechado (ou a energia caindo) no meio da troca.
// Sem Electron, para poder testar com node.
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { execFile } = require("node:child_process");
const { LocalPostgres } = require("./postgres");

const REGISTRY = "https://registry.npmjs.org";
const MARKER = "pgdata-upgrade.json";

/** Versão maior: "16" de "16", "16.16", "postgres (PostgreSQL) 16.16" ou "16.16.0-beta.19". */
function majorOf(text) {
  const m = String(text).match(/(\d+)(?:\.\d+)*/);
  return m ? Number(m[1]) : null;
}

/** Versão maior da pasta de dados (arquivo PG_VERSION), ou null se não houver cluster. */
function dataMajor(dataDir) {
  try {
    return majorOf(fs.readFileSync(path.join(dataDir, "PG_VERSION"), "utf8"));
  } catch {
    return null;
  }
}

function run(cmd, args, { timeout = 0 } = {}) {
  return new Promise((resolve, reject) => {
    execFile(cmd, args, { windowsHide: true, timeout }, (error, stdout, stderr) =>
      (error ? reject(new Error(`${path.basename(cmd)}: ${(stderr || error.message).trim().slice(-400)}`)) : resolve(stdout)));
  });
}

/** Versão maior dos binários (postgres -V). */
async function binMajor(pg) {
  return majorOf(await run(pg.exe("postgres"), ["-V"], { timeout: 15000 }));
}

/** Ordena versões do npm: números primeiro, depois a final antes das prévias (beta.20 > beta.19). */
function compareVersions(a, b) {
  const parse = (v) => {
    const [main, pre] = v.split("-");
    return { nums: main.split(".").map(Number), pre: pre ? pre.split(".").map((p) => (/^\d+$/.test(p) ? Number(p) : p)) : null };
  };
  const x = parse(a);
  const y = parse(b);
  for (let i = 0; i < 3; i++) if ((x.nums[i] || 0) !== (y.nums[i] || 0)) return (x.nums[i] || 0) - (y.nums[i] || 0);
  if (!x.pre || !y.pre) return (x.pre ? -1 : 0) - (y.pre ? -1 : 0);
  for (let i = 0; i < Math.max(x.pre.length, y.pre.length); i++) {
    const p = x.pre[i];
    const q = y.pre[i];
    if (p === q) continue;
    if (p === undefined) return -1;
    if (q === undefined) return 1;
    return typeof p === "number" && typeof q === "number" ? p - q : String(p).localeCompare(String(q));
  }
  return 0;
}

/** A versão mais nova do pacote com essa versão maior do Postgres (o pacote segue a numeração do Postgres). */
function pickVersion(packument, major) {
  const versions = Object.keys(packument.versions || {}).filter((v) => majorOf(v) === major);
  if (!versions.length) throw new Error(`não há binários do Postgres ${major} no registro`);
  return versions.sort(compareVersions).at(-1);
}

/** Confere o arquivo com o "integrity" do registro (sha512-<base64>). */
function checkIntegrity(buffer, integrity) {
  const [algo, expected] = String(integrity).split("-", 2);
  if (!["sha512", "sha384", "sha256"].includes(algo) || !expected) throw new Error(`hash do registro inválido: ${integrity}`);
  const actual = crypto.createHash(algo).update(buffer).digest("base64");
  if (actual !== expected) throw new Error("o pacote baixado não confere com o hash do registro");
}

/** Recria os links que o postinstall do pacote faria (pg-symlinks.json). */
function hydrateSymlinks(root) {
  const file = path.join(root, "native", "pg-symlinks.json");
  if (!fs.existsSync(file)) return;
  for (const { source, target } of JSON.parse(fs.readFileSync(file, "utf8"))) {
    const to = path.resolve(root, target);
    if (!fs.existsSync(to)) fs.symlinkSync(path.relative(path.dirname(to), path.resolve(root, source)), to);
  }
}

/** Baixa os binários de uma versão maior para dir e devolve a pasta bin. fetchImpl: o fetch global, trocável nos testes. */
async function downloadBinaries({ pkg, major, dir, fetchImpl = fetch, log = () => {} }) {
  const get = async (url) => {
    const res = await fetchImpl(url);
    if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
    return res;
  };
  const packument = await (await get(`${REGISTRY}/${pkg.replace("/", "%2f")}`)).json();
  const version = pickVersion(packument, major);
  const { tarball, integrity } = packument.versions[version].dist;
  log(`Baixando o Postgres ${major} (${version}) para ler os dados antigos…`);
  const buffer = Buffer.from(await (await get(tarball)).arrayBuffer());
  checkIntegrity(buffer, integrity);
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, "package.tgz");
  fs.writeFileSync(file, buffer);
  await run("tar", ["-xzf", file, "-C", dir]);  // sem prazo: num disco lento extrair leva mais que segundos; há tar no macOS, no Linux e no Windows 10+
  fs.rmSync(file);
  const root = path.join(dir, "package");
  hydrateSymlinks(root);
  return path.join(root, "native", "bin");
}

/** Desfaz uma troca interrompida: apaga o cluster novo e devolve o nome da pasta antiga. */
function rollback(dataDir) {
  const marker = path.join(path.dirname(dataDir), MARKER);
  if (!fs.existsSync(marker)) return false;
  const { oldDir } = JSON.parse(fs.readFileSync(marker, "utf8"));
  if (fs.existsSync(path.join(oldDir, "PG_VERSION"))) {
    fs.rmSync(dataDir, { recursive: true, force: true });
    fs.renameSync(oldDir, dataDir);
  }
  fs.rmSync(marker, { force: true });
  return true;
}

function freeName(base) {
  if (!fs.existsSync(base)) return base;
  return `${base}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}`;
}

/**
 * Se a pasta de dados de `pg` for de outra versão maior, traz os dados para um cluster novo desta versão.
 * Devolve null se nada precisou mudar, ou { from, to, oldDir } depois da troca.
 *
 * - port(): uma porta livre para o servidor antigo;
 * - copy(sourceUrl): copia tudo de sourceUrl para o banco de `pg`, já rodando (no app: analyzer db-import);
 * - oldBinaries(major): pasta bin da versão antiga (padrão: baixa do registro para workDir);
 * - startNew(): sobe o cluster novo (padrão: pg.start numa porta de port()); no app, guarda a porta para o copy.
 */
async function upgradeIfNeeded(pg, { pkg, workDir, port, copy, log = () => {}, oldBinaries, startNew, targetMajor }) {
  if (rollback(pg.dataDir)) log("A troca de versão do banco anterior não terminou; recomeçando.");
  const from = dataMajor(pg.dataDir);
  if (from === null) return null;
  const to = targetMajor ?? await binMajor(pg);  // targetMajor: só para os testes simularem a troca
  if (from === to) return null;
  if (from > to)
    throw new Error(`Os dados são do Postgres ${from}, mais novo que o ${to} deste app. Instale a versão mais nova do app.`);

  log(`Atualizando o banco de dados do Postgres ${from} para o ${to}…`);
  const binDir = path.join(workDir, `postgres-${from}`);
  const oldBin = oldBinaries ? await oldBinaries(from) : await downloadBinaries({ pkg, major: from, dir: binDir, log });
  const oldDir = freeName(`${pg.dataDir}-pg${from}`);
  const marker = path.join(path.dirname(pg.dataDir), MARKER);
  const old = new LocalPostgres({ bin: oldBin, dataDir: oldDir, logFile: path.join(path.dirname(pg.logFile), `postgres-${from}.log`),
    user: pg.user, password: pg.password, database: pg.database });

  // um servidor antigo que ficou rodando (o app fechou sem pará-lo) precisa parar antes de a pasta mudar de nome
  await new LocalPostgres({ ...old, dataDir: pg.dataDir }).stop();
  // a marcação vem antes do rename: se o app fechar entre os dois, rollback() vê a pasta antiga ainda no lugar
  fs.writeFileSync(marker, JSON.stringify({ from, to, oldDir, at: new Date().toISOString() }));
  fs.renameSync(pg.dataDir, oldDir);
  let newStarted = false;
  try {
    const oldPort = await old.start(await port());
    await (startNew ? startNew() : pg.start(await port()));
    newStarted = true;
    log("Copiando seus dados para o banco novo…");
    await copy(`postgresql://${old.user}:${old.password}@127.0.0.1:${oldPort}/${old.database}`);
  } catch (error) {
    await old.stop().catch(() => {});
    if (newStarted) await pg.stop().catch(() => {});
    rollback(pg.dataDir);
    throw new Error(`Não foi possível atualizar o banco do Postgres ${from} para o ${to}; seus dados não mudaram. ${error.message}`);
  }
  await old.stop().catch(() => {});
  fs.rmSync(marker, { force: true });
  if (!oldBinaries) fs.rmSync(binDir, { recursive: true, force: true });
  log(`Banco atualizado. A cópia antiga ficou em ${oldDir}; pode apagá-la depois de conferir os dados.`);
  return { from, to, oldDir };
}

module.exports = { upgradeIfNeeded, majorOf, dataMajor, pickVersion, compareVersions, checkIntegrity, rollback, MARKER };
