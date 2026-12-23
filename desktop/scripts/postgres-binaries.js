// Copia os binários do Postgres embutido (pacote @embedded-postgres desta máquina) para build/postgres, que o
// electron-builder põe em resources/postgres. No macOS e no Linux, bibliotecas idênticas (o pacote traz
// libicudata.dylib, libicudata.68.dylib… como cópias, não links) viram links: o instalador fica ~150 MB menor.
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { binDir } = require("../src/postgres");

const native = path.dirname(binDir());
const out = path.join(__dirname, "..", "build", "postgres");
if (!fs.existsSync(native)) throw new Error(`binários do Postgres não encontrados em ${native}: rode npm install`);
fs.rmSync(out, { recursive: true, force: true });
fs.cpSync(native, out, { recursive: true, verbatimSymlinks: true });

if (process.platform !== "win32") {
  const lib = path.join(out, "lib");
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
  console.log(`Postgres em build/postgres (${Math.round(saved / 1024 ** 2)} MB economizados com links)`);
}
