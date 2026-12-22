const test = require("node:test");
const assert = require("node:assert");
const { extraPaths, venvExecutable, installCommand, manualSteps, startCommand, stopCommand, browserCandidates } = require("../src/platform");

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
    assert.equal(installCommand(id, "darwin", { brew: true })[0], "brew");
    assert.equal(installCommand(id, "win32")[0], "winget");
  }
  // sem Homebrew e no Linux: instaladores oficiais na pasta do usuário, sem sudo
  for (const platform of ["darwin", "linux"]) {
    assert.match(installCommand("uv", platform)[1][1], /astral\.sh\/uv\/install\.sh/);
    assert.match(installCommand("deno", platform)[1][1], /deno\.land\/install\.sh/);
  }
  assert.match(installCommand("ollama", "darwin")[1][1], /Ollama-darwin\.zip/);
  // o que exige senha de administrador fica com a pessoa, com o comando exato
  assert.equal(installCommand("docker", "darwin"), null);
  assert.equal(installCommand("docker", "linux"), null);
  assert.equal(installCommand("ollama", "linux"), null);
  assert.match(manualSteps("docker", "linux"), /get\.docker\.com/);
  assert.match(manualSteps("ollama", "linux"), /ollama\.com\/install\.sh/);
  assert.match(manualSteps("docker", "darwin"), /brew\.sh/);
  assert.equal(startCommand("uv", "linux"), null);
  assert.deepEqual(startCommand("ollama", "linux"), { cmd: "ollama", args: ["serve"], detached: true });
  assert.ok(extraPaths("darwin", {}, "/Users/a").includes("/Users/a/Applications/Ollama.app/Contents/Resources"));
});

test("navegadores conhecidos por sistema", () => {
  assert.ok(browserCandidates("darwin", {}, "/Users/a").includes("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"));
  assert.ok(browserCandidates("win32", { ProgramFiles: "C:\\Program Files" }).some((p) => p.endsWith("msedge.exe")));
  assert.ok(browserCandidates("linux").includes("/usr/bin/chromium"));
});

test("fechar o Ollama que o app abriu", () => {
  assert.equal(stopCommand("ollama", "darwin").cmd, "osascript");
  assert.deepEqual(stopCommand("ollama", "win32").args.filter((a) => a.endsWith(".exe")), ["ollama app.exe", "ollama.exe"]);
  assert.equal(stopCommand("ollama", "linux"), null);  // no Linux o app encerra o próprio `ollama serve`
  assert.equal(stopCommand("docker", "darwin"), null); // o Docker fica aberto
});
