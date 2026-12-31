const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createLog, readLog } = require("../src/applog");

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), "applog-"));

test("grava cada linha na hora, com nível, e avisa quem está ouvindo", () => {
  const dir = tmp();
  const log = createLog(() => dir);
  const seen = [];
  log.onLine((line) => seen.push(line));
  log.info("Iniciando o banco de dados…");
  log.warn("verificação demorando");
  log.error(new Error("A API não respondeu a tempo."));
  const text = fs.readFileSync(path.join(dir, "app.log"), "utf8");
  assert.match(text, /INFO  Iniciando o banco/);
  assert.match(text, /WARN  verificação demorando/);
  assert.match(text, /ERROR Error: A API não respondeu a tempo\.\n {4,}at /);  // stack indentada
  assert.equal(seen.length, 3);
});

test("log que falha ao gravar não derruba o app", () => {
  const file = path.join(tmp(), "arquivo");
  fs.writeFileSync(file, "");
  const log = createLog(() => path.join(file, "logs"));  // pasta impossível: dentro de um arquivo
  assert.doesNotThrow(() => log.error("sem disco"));
});

test("lê do início, depois só o que chegou, e recomeça se o arquivo encolher", () => {
  const dir = tmp();
  const file = path.join(dir, "analyzer.log");
  fs.writeFileSync(file, "linha 1\nlinha 2\n");
  const first = readLog(dir, "analyzer");
  assert.equal(first.text, "linha 1\nlinha 2\n");
  assert.equal(first.reset, true);
  fs.appendFileSync(file, "linha 3\n");
  const next = readLog(dir, "analyzer", first.size);
  assert.equal(next.text, "linha 3\n");
  assert.equal(next.reset, false);
  fs.writeFileSync(file, "novo\n");
  const again = readLog(dir, "analyzer", next.size);
  assert.equal(again.reset, true);
  assert.equal(again.text, "novo\n");
});

test("só lê os logs da lista e diz quando ainda não existe", () => {
  const dir = tmp();
  assert.throws(() => readLog(dir, "../../secrets"), /log desconhecido/);
  assert.deepEqual({ ...readLog(dir, "app"), mtime: null }, { id: "app", text: "", size: 0, mtime: null, exists: false, reset: true });
});

test("arquivo grande: a primeira leitura traz só o fim, a partir de uma linha inteira", () => {
  const dir = tmp();
  const line = `${"x".repeat(99)}\n`;
  fs.writeFileSync(path.join(dir, "app.log"), line.repeat(5000));  // ~500 KB
  const r = readLog(dir, "app");
  assert.ok(r.text.length <= 256 * 1024);
  assert.ok(r.text.startsWith("x"));
  assert.equal(r.size, 500000);
});
