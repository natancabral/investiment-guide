// Prepara os binários do Postgres embutido para cada instalador, em build/postgres/<os>-<arch> (os e arch como o
// electron-builder chama: mac, win, linux; x64, arm64). O extraResources do package.json pega a pasta do alvo que
// está sendo empacotado e a põe em resources/postgres.
//
// Uso: node scripts/postgres-binaries.js mac-arm64 mac-x64 win-x64 linux-x64   (sem argumentos: esta máquina)
//
// O pacote @embedded-postgres desta máquina já está no node_modules. Os das outras plataformas o npm não instala
// (os/cpu do pacote), então vêm do registro com `npm pack`, na mesma versão do package.json.
// No macOS e no Linux, bibliotecas idênticas (o pacote traz libicudata.dylib, libicudata.68.dylib… como cópias, não
// links) viram links: o instalador fica ~150 MB menor.
const { execFileSync } = require("node:child_process");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const OUT = path.join(ROOT, "build", "postgres");
const PKG = require(path.join(ROOT, "package.json"));
const NODE_OS = { mac: "darwin", win: "win32", linux: "linux" };
const BUILDER_OS = { darwin: "mac", win32: "win", linux: "linux" };
const WINDOWS = process.platform === "win32";

const packageName = (target) => {
  const [system, arch] = target.split("-");
  if (!NODE_OS[system] || !["x64", "arm64"].includes(arch)) throw new Error(`alvo inválido: ${target} (ex.: mac-arm64)`);
  return `@embedded-postgres/${system === "win" ? "windows" : NODE_OS[system]}-${arch}`;
};

/** Pasta native/ do pacote: a do node_modules, ou baixada do registro numa pasta temporária. */
function nativeDir(name, tmp) {
  const local = path.join(ROOT, "node_modules", name, "native");
  if (fs.existsSync(path.join(local, "bin"))) return local;
  const version = PKG.optionalDependencies?.[name];
  if (!version) throw new Error(`${name} não está em optionalDependencies do desktop/package.json`);
  console.log(`baixando ${name}@${version}`);
  const file = execFileSync("npm", ["pack", `${name}@${version}`, "--pack-destination", tmp, "--silent"],
    { cwd: tmp, encoding: "utf8", shell: WINDOWS }).trim().split("\n").pop();
  const dir = path.join(tmp, path.basename(file, ".tgz"));
  fs.mkdirSync(dir);
  execFileSync("tar", ["-xzf", path.join(tmp, file), "-C", dir]);
  const root = path.join(dir, "package");
  // o que o postinstall do pacote faria: recria os links listados em pg-symlinks.json
  const links = path.join(root, "native", "pg-symlinks.json");
  for (const { source, target } of fs.existsSync(links) ? JSON.parse(fs.readFileSync(links, "utf8")) : []) {
    const to = path.resolve(root, target);
    if (!fs.existsSync(to)) fs.symlinkSync(path.relative(path.dirname(to), path.resolve(root, source)), to);
  }
  return path.join(root, "native");
}

function dedupe(lib) {
  const seen = new Map();
  let saved = 0;
  for (const name of fs.readdirSync(lib).sort((a, b) => a.length - b.length)) {
    const file = path.join(lib, name);
    const stat = fs.lstatSync(file);
    if (!stat.isFile()) continue;
    const hash = crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    const first = seen.get(hash);
    if (!first) { seen.set(hash, name); continue; }
    fs.rmSync(file);
    fs.symlinkSync(first, file);  // link relativo, dentro da mesma pasta
    saved += stat.size;
  }
  return saved;
}

const targets = process.argv.slice(2);
if (!targets.length) targets.push(`${BUILDER_OS[process.platform]}-${process.arch}`);
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "pg-binaries-"));
try {
  fs.rmSync(OUT, { recursive: true, force: true });
  for (const target of targets) {
    const out = path.join(OUT, target);
    fs.cpSync(nativeDir(packageName(target), tmp), out, { recursive: true, verbatimSymlinks: true });
    fs.rmSync(path.join(out, "pg-symlinks.json"), { force: true });
    const saved = target.startsWith("win") || WINDOWS ? 0 : dedupe(path.join(out, "lib"));
    console.log(`Postgres em build/postgres/${target}${saved ? ` (${Math.round(saved / 1024 ** 2)} MB economizados com links)` : ""}`);
  }
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
