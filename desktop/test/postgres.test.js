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
