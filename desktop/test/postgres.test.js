const test = require("node:test");
const assert = require("node:assert");
const { exec } = require("../src/postgres");

function collectUncaught() {
  const errors = [];
  const onUncaught = (error) => errors.push(error);
  process.on("uncaughtException", onUncaught);
  return {
    errors,
    stop() { process.off("uncaughtException", onUncaught); },
  };
}

test("comando que sai na hora, sem ler stdin, não dispara write EPIPE", async () => {
  const uncaught = collectUncaught();
  try {
    for (let i = 0; i < 200; i++) {
      const r = await exec(process.execPath, ["-e", "process.exit(0)"]);
      assert.equal(r.code, 0);
    }
    // o processo sai sem ler: a escrita grande ainda pode levar EPIPE no stdin
    await exec(process.execPath, ["-e", "process.exit(0)"], { input: "x".repeat(1e6) });
  } finally {
    uncaught.stop();
  }
  assert.deepEqual(uncaught.errors.map((e) => e.code), []);
});

test("entrada chega ao processo que lê stdin", async () => {
  const r = await exec(process.execPath, ["-e", "process.stdin.pipe(process.stdout)"], { input: "CREATE DATABASE invest;\n" });
  assert.equal(r.code, 0);
  assert.equal(r.out, "CREATE DATABASE invest;");
});

test("comando que deixa um processo rodando (como pg_ctl start) termina sem esperar por ele", async () => {
  const fs = require("node:fs");
  const os = require("node:os");
  const path = require("node:path");
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "invest-exec-"));
  const pidFile = path.join(dir, "pid");
  // o filho sobe um neto que herda stdout/stderr e continua vivo, e sai: no Windows é o que o pg_ctl faz com o postgres
  const script = `const c = require("node:child_process").spawn(process.execPath, ["-e", "setTimeout(() => {}, 30000)"],
    { stdio: "inherit", detached: true });
    require("node:fs").writeFileSync(${JSON.stringify(pidFile)}, String(c.pid)); c.unref(); process.exit(0);`;
  const t0 = Date.now();
  try {
    const r = await exec(process.execPath, ["-e", script], { daemon: true, timeout: 20000 });
    assert.equal(r.code, 0);
    assert.ok(Date.now() - t0 < 10000, `demorou ${Date.now() - t0} ms: esperou o processo que ficou rodando`);
  } finally {
    try { process.kill(Number(fs.readFileSync(pidFile, "utf8"))); } catch { /* já saiu */ }
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("processo que sai deixando um filho com a saída aberta (pg_ctl start no Windows) não trava a espera", async () => {
  // o filho herda stdout/stderr e segue vivo por 20 s, como o postgres.exe que o pg_ctl deixa rodando
  const script = "const { spawn } = require('node:child_process');"
    + "spawn(process.execPath, ['-e', 'setTimeout(() => {}, 20000)'], { stdio: 'inherit', detached: true }).unref();"
    + "console.log('servidor iniciado'); process.exit(0);";
  const started = Date.now();
  const r = await exec(process.execPath, ["-e", script]);
  assert.equal(r.code, 0);
  assert.match(r.out, /servidor iniciado/);
  assert.ok(Date.now() - started < 5000, `levou ${Date.now() - started} ms`);
});
