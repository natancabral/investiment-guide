const test = require("node:test");
const assert = require("node:assert");
const { extraPaths, venvExecutable, installCommand, startCommand } = require("../src/platform");

test("cada sistema tem seus caminhos", () => {
  assert.ok(extraPaths("darwin", {}, "/Users/a").includes("/opt/homebrew/bin"));
  assert.ok(!extraPaths("linux", {}, "/home/a").includes("/opt/homebrew/bin"));
  assert.ok(extraPaths("win32", {}, "C:\\Users\\a").every((p) => p.startsWith("C:\\")));
});

test("executável do ambiente Python", () => {
  assert.match(venvExecutable("v", "analyzer", "win32"), /Scripts.analyzer\.exe$/);
  assert.match(venvExecutable("v", "analyzer", "linux"), /bin.analyzer$/);
});

test("instalar e iniciar requisitos", () => {
  for (const id of ["docker", "uv", "deno", "ollama"]) {
    assert.equal(installCommand(id, "darwin")[0], "brew");
    assert.equal(installCommand(id, "win32")[0], "winget");
    assert.equal(installCommand(id, "linux"), null);
  }
  assert.equal(startCommand("uv", "linux"), null);
  assert.deepEqual(startCommand("ollama", "linux"), { cmd: "ollama", args: ["serve"], detached: true });
});
