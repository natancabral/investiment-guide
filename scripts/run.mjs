// Um comando faz tudo: instala o que falta e roda. Uso: node scripts/run.mjs start|dev|test|build [alvos]
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const DESKTOP = path.join(ROOT, "desktop");
const DASHBOARD = path.join(ROOT, "dashboard");
// .noindex: o Spotlight não mostra os .app desempacotados (mac/, mac-arm64/) como apps duplicados
const RELEASE = path.join(DESKTOP, "release.noindex");
const INSTALLER = /\.(dmg|zip|exe|deb|rpm|AppImage)(\.blockmap)?$/;
const WINDOWS = process.platform === "win32";

// no Windows npm/npx são .cmd e só rodam pelo shell
const options = (cwd) => ({ cwd, stdio: "inherit", shell: WINDOWS });

function run(cmd, args, cwd = ROOT) {
  console.log(`\n> ${cmd} ${args.join(" ")}`);
  const { status, error } = spawnSync(cmd, args, options(cwd));
  if (error || status !== 0) fail(`Falhou: ${cmd} ${args.join(" ")}${error ? ` (${error.message})` : ""}`);
}

const has = (cmd) => spawnSync(cmd, ["--version"], { stdio: "ignore", shell: WINDOWS }).status === 0;

function fail(message) {
  console.error(`\n✗ ${message}`);
  process.exit(1);
}

/** `npm ci` só na primeira vez ou quando o package-lock muda. */
function deps(dir) {
  const installed = path.join(dir, "node_modules", ".package-lock.json");
  const lock = path.join(dir, "package-lock.json");
  if (fs.existsSync(installed) && fs.statSync(installed).mtimeMs >= fs.statSync(lock).mtimeMs) return;
  run("npm", ["ci"], dir);
}

function prepare() {
  deps(DASHBOARD);
  deps(DESKTOP);
}

function start() {
  prepare();
  run("npm", ["run", "build"], DASHBOARD);
  // o próprio app instala Docker, uv/Python, Deno e Ollama na primeira abertura
  run("npx", ["--no", "--", "electron", "."], DESKTOP);
}

const HOSTS = { mac: ["darwin"], win: ["darwin", "win32"], deb: ["darwin", "linux"], rpm: ["darwin", "linux"] };
// binários do Postgres embutido de cada instalador (os-arch como o electron-builder chama)
const POSTGRES = { mac: ["mac-arm64", "mac-x64"], win: ["win-x64"], deb: ["linux-x64"], rpm: ["linux-x64"] };
const ARGS = { mac: ["--mac"], win: ["--win", "--x64"], deb: ["--linux", "deb", "--x64"], rpm: ["--linux", "rpm", "--x64"] };

function ensureRpm() {
  if (has("rpmbuild")) return;
  if (process.platform === "darwin" && has("brew")) return run("brew", ["install", "rpm"]);
  fail("Falta o rpmbuild. Debian/Ubuntu: sudo apt install rpm. Fedora: sudo dnf install rpm-build.");
}

function build(wanted) {
  const all = Object.keys(HOSTS);
  const unknown = wanted.filter((t) => !all.includes(t));
  if (unknown.length) fail(`Alvo desconhecido: ${unknown.join(", ")}. Use: ${all.join(", ")}`);
  const blocked = wanted.filter((t) => !HOSTS[t].includes(process.platform));
  if (blocked.length) fail(`Este sistema não gera: ${blocked.join(", ")}`);
  const targets = wanted.length ? wanted : all.filter((t) => HOSTS[t].includes(process.platform));
  prepare();
  if (targets.includes("rpm")) ensureRpm();
  // a versão só sobe aqui, antes do dashboard, para o app já mostrar a nova
  run(has("python3") ? "python3" : "python", [path.join("scripts", "bump-version.py"), "--build"]);
  run("npm", ["run", "build"], DASHBOARD);
  run("npm", ["run", "postgres", "--", ...new Set(targets.flatMap((t) => POSTGRES[t]))], DESKTOP);
  const version = JSON.parse(fs.readFileSync(path.join(DESKTOP, "package.json"), "utf8")).version;
  // instaladores de outras versões saem da pasta (cada um tem 100-180 MB; as versões publicadas ficam no GitHub)
  if (fs.existsSync(RELEASE))
    for (const name of fs.readdirSync(RELEASE))
      if (INSTALLER.test(name) && !name.includes(`-${version}-`)) fs.rmSync(path.join(RELEASE, name));
  for (const target of targets)
    run("npx", ["--no", "--", "electron-builder", ...ARGS[target], "--publish", "never"], DESKTOP);
  const files = fs.readdirSync(RELEASE).filter((n) => INSTALLER.test(n) && !n.endsWith(".blockmap")).sort();
  const sums = files.map((n) => `${crypto.createHash("sha256").update(fs.readFileSync(path.join(RELEASE, n))).digest("hex")}  ${n}`);
  fs.writeFileSync(path.join(RELEASE, "SHA256SUMS.txt"), sums.join("\n") + "\n");
  console.log(`\n✓ Pronto (${version}): ${targets.join(", ")} em desktop/release.noindex/\n  ${files.join("\n  ")}\n  SHA256SUMS.txt`);
}

const busy = (port) => new Promise((resolve) => {
  const socket = net.connect(port, "localhost");
  socket.once("connect", () => { socket.destroy(); resolve(true); });
  socket.once("error", () => resolve(false));
});

/** Ambiente de desenvolvimento num terminal só: banco, API e dashboard. Ctrl+C para os dois. */
async function dev() {
  for (const cmd of ["docker", "uv"]) if (!has(cmd)) fail(`Instale o ${cmd} (ou use "npm start", que instala pelo assistente).`);
  for (const port of [28417, 36254]) if (await busy(port)) fail(`Porta ${port} ocupada: o ambiente já está rodando? (make stop)`);
  const env = path.join(ROOT, ".env");
  if (!fs.existsSync(env)) fs.copyFileSync(path.join(ROOT, ".env.example"), env);
  deps(DASHBOARD);
  run("docker", ["compose", "up", "-d", "--wait", "postgres"]);
  const children = [
    spawn("uv", ["run", "analyzer", "serve"], options(path.join(ROOT, "analyzer"))),
    spawn("npm", ["run", "dev"], options(DASHBOARD)),
  ];
  console.log("\n✓ Dashboard em http://localhost:36254 (Ctrl+C para parar)\n");
  let stopping = false;
  const stop = (code = 0) => {
    if (stopping) return;
    stopping = true;
    process.exitCode = code;
    for (const child of children) {
      if (WINDOWS) spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"]);
      else child.kill("SIGTERM");
    }
  };
  for (const child of children) child.on("exit", (code) => stop(code ?? 0));
  process.on("SIGINT", () => stop());
  process.on("SIGTERM", () => stop());
}

function test() {
  prepare();
  run("npm", ["test"], DESKTOP);
  run("npm", ["run", "build"], DASHBOARD);
  run("uv", ["run", "--extra", "dev", "pytest", "-q"], path.join(ROOT, "analyzer"));
}

const [command, ...rest] = process.argv.slice(2);
const commands = { start, dev, test, build: () => build(rest) };
if (!commands[command]) fail(`Use: ${Object.keys(commands).join(" | ")}`);
await commands[command]();
