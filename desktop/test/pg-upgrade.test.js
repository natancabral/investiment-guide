const test = require("node:test");
const assert = require("node:assert");
const crypto = require("node:crypto");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { LocalPostgres, binDir } = require("../src/postgres");
const { upgradeIfNeeded, majorOf, pickVersion, compareVersions, checkIntegrity, rollback, MARKER } = require("../src/pg-upgrade");

test("versão maior de cada formato", () => {
  assert.equal(majorOf("16\n"), 16);
  assert.equal(majorOf("postgres (PostgreSQL) 17.2"), 17);
  assert.equal(majorOf("16.16.0-beta.19"), 16);
  assert.equal(majorOf("nada"), null);
});

test("escolhe o pacote mais novo da versão maior", () => {
  const versions = Object.fromEntries(["16.15.0-beta.19", "16.16.0-beta.18", "16.16.0-beta.19", "17.12.0-beta.19",
    "16.9.0", "16.16.0-beta.2"].map((v) => [v, {}]));
  assert.equal(pickVersion({ versions }, 16), "16.16.0-beta.19");
  assert.equal(pickVersion({ versions }, 17), "17.12.0-beta.19");
  assert.throws(() => pickVersion({ versions }, 14), /Postgres 14/);
  assert.ok(compareVersions("16.16.0", "16.16.0-beta.19") > 0);  // a final vem depois das prévias
});

test("confere o hash do registro", () => {
  const buffer = Buffer.from("binários");
  const integrity = `sha512-${crypto.createHash("sha512").update(buffer).digest("base64")}`;
  checkIntegrity(buffer, integrity);
  assert.throws(() => checkIntegrity(Buffer.from("outro"), integrity), /não confere/);
  assert.throws(() => checkIntegrity(buffer, "md5-abc"), /inválido/);
});

test("troca interrompida volta ao estado de antes", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "pgup-"));
  const dataDir = path.join(root, "pgdata");
  const oldDir = path.join(root, "pgdata-pg16");
  fs.mkdirSync(oldDir);
  fs.writeFileSync(path.join(oldDir, "PG_VERSION"), "16\n");
  fs.mkdirSync(dataDir);  // cluster novo pela metade
  fs.writeFileSync(path.join(root, MARKER), JSON.stringify({ oldDir }));
  assert.equal(rollback(dataDir), true);
  assert.equal(fs.readFileSync(path.join(dataDir, "PG_VERSION"), "utf8"), "16\n");
  assert.ok(!fs.existsSync(oldDir) && !fs.existsSync(path.join(root, MARKER)));
  assert.equal(rollback(dataDir), false);
  fs.rmSync(root, { recursive: true, force: true });
});

// Com os binários desta máquina: um cluster de verdade, e a troca simulada com targetMajor.
const bin = binDir();
const hasBinaries = fs.existsSync(path.join(bin, process.platform === "win32" ? "postgres.exe" : "postgres"));
const freePort = () => new Promise((resolve) => {
  const s = net.createServer().listen(0, "127.0.0.1", () => { const { port } = s.address(); s.close(() => resolve(port)); });
});
const reachable = (port) => new Promise((resolve) => {
  const s = net.connect(port, "127.0.0.1", () => { s.end(); resolve(true); }).on("error", () => resolve(false));
});

async function cluster() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "pgup-"));
  const pg = new LocalPostgres({ bin, dataDir: path.join(root, "pgdata"), logFile: path.join(root, "logs", "postgres.log") });
  await pg.init();
  const major = majorOf(fs.readFileSync(path.join(pg.dataDir, "PG_VERSION"), "utf8"));
  const options = { workDir: root, port: freePort, oldBinaries: async () => bin, targetMajor: major + 1 };
  return { root, pg, major, options };
}

test("mesma versão: nada muda", { skip: !hasBinaries }, async () => {
  const { root, pg, options } = await cluster();
  assert.equal(await upgradeIfNeeded(pg, { ...options, targetMajor: undefined, copy: () => assert.fail("não copia") }), null);
  fs.rmSync(root, { recursive: true, force: true });
});

test("dados mais novos que o app: recusa sem mexer", { skip: !hasBinaries }, async () => {
  const { root, pg, major, options } = await cluster();
  await assert.rejects(upgradeIfNeeded(pg, { ...options, targetMajor: major - 1, copy: () => {} }), /mais novo/);
  assert.ok(pg.initialised);
  fs.rmSync(root, { recursive: true, force: true });
});

test("troca de versão: cluster novo, dados copiados do antigo, cópia antiga guardada", { skip: !hasBinaries }, async () => {
  const { root, pg, major, options } = await cluster();
  let source = null;
  const result = await upgradeIfNeeded(pg, { ...options, copy: async (url) => {
    source = url;
    assert.ok(await reachable(Number(new URL(url).port)), "servidor antigo no ar durante a cópia");
    assert.ok(await pg.runningPort(), "servidor novo no ar durante a cópia");
  } });
  try {
    assert.match(source, /^postgresql:\/\/invest:invest@127\.0\.0\.1:\d+\/invest$/);
    assert.deepEqual([result.from, result.to], [major, major + 1]);
    assert.equal(result.oldDir, `${pg.dataDir}-pg${major}`);
    assert.ok(fs.existsSync(path.join(result.oldDir, "PG_VERSION")), "cópia antiga guardada");
    assert.ok(pg.initialised, "cluster novo criado");
    assert.ok(!fs.existsSync(path.join(root, MARKER)));
    assert.ok(!(await new LocalPostgres({ bin, dataDir: result.oldDir, logFile: pg.logFile }).runningPort()), "antigo parado");
  } finally {
    await pg.stop();
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("cópia falha: dados de volta no lugar, nada rodando", { skip: !hasBinaries }, async () => {
  const { root, pg, options } = await cluster();
  const before = fs.readFileSync(path.join(pg.dataDir, "global", "pg_control"));
  await assert.rejects(upgradeIfNeeded(pg, { ...options, copy: async () => { throw new Error("db-import quebrou"); } }),
    /seus dados não mudaram\. db-import quebrou/);
  try {
    assert.ok(pg.initialised);
    assert.equal(fs.readdirSync(root).filter((f) => f.startsWith("pgdata")).join(), "pgdata");
    assert.ok(!fs.existsSync(path.join(root, MARKER)));
    assert.ok(!(await pg.runningPort()));
    // é o cluster antigo (o system identifier do pg_control fica nos primeiros 8 bytes)
    assert.ok(fs.readFileSync(path.join(pg.dataDir, "global", "pg_control")).subarray(0, 8).equals(before.subarray(0, 8)));
  } finally {
    await pg.stop();
    fs.rmSync(root, { recursive: true, force: true });
  }
});
