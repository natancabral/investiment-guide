const test = require("node:test");
const assert = require("node:assert");
const { extraPaths, venvExecutable, installCommands, manualSteps, startCommand, stopCommand, browserCandidates } = require("../src/platform");

test("cada sistema tem seus caminhos", () => {
  assert.ok(extraPaths("darwin", {}, "/Users/a").includes("/opt/homebrew/bin"));
  assert.ok(!extraPaths("linux", {}, "/home/a").includes("/opt/homebrew/bin"));
  assert.ok(extraPaths("win32", {}, "C:\\Users\\a").every((p) => p.startsWith("C:\\")));
});

test("executável do ambiente Python", () => {
  assert.match(venvExecutable("v", "analyzer", "win32"), /Scripts.analyzer\.exe$/);
  assert.match(venvExecutable("v", "analyzer", "linux"), /bin.analyzer$/);
});

test("instalar sem senha em todos os sistemas, com alternativas em ordem", () => {
  const first = (id, platform, opts) => installCommands(id, platform, opts)[0];
  for (const id of ["uv", "deno", "ollama"]) {
    assert.equal(first(id, "darwin", { brew: true })[0], "brew");
    assert.equal(first(id, "win32")[0], "winget");
    // há sempre um plano B depois do gerenciador de pacotes, e nada exige sudo
    for (const platform of ["darwin", "linux", "win32"]) {
      const cmds = installCommands(id, platform, { brew: true, arch: "x64", home: "/h" });
      assert.ok(cmds.length >= (platform === "linux" ? 1 : 2), `${id} em ${platform}`);
      assert.ok(cmds.every(([cmd, args]) => cmd !== "sudo" && !args.join(" ").includes("sudo")));
    }
  }
  assert.match(installCommands("uv", "linux")[0][1][1], /astral\.sh\/uv\/install\.sh/);
  assert.match(installCommands("uv", "win32")[1][1].at(-1), /install\.ps1/);
  // Deno sem unzip e Ollama do Linux (.tar.zst) sem zstd: baixados e extraídos pelo Python do uv
  const deno = installCommands("deno", "linux", { arch: "arm64", home: "/home/a" })[0];
  assert.equal(deno[0], "uv");
  assert.ok(deno[1].includes("https://github.com/denoland/deno/releases/latest/download/deno-aarch64-unknown-linux-gnu.zip"));
  assert.equal(deno[1].at(-1), "/home/a/.deno/bin");
  const ollama = installCommands("ollama", "linux", { arch: "x64", home: "/home/a" })[0];
  assert.ok(ollama[1].some((a) => a.endsWith("ollama-linux-amd64.tar.zst")));
  assert.equal(ollama[1].at(-1), "/home/a/.local");
  assert.match(installCommands("ollama", "darwin")[0][1][1], /Ollama-darwin\.zip/);
  assert.match(installCommands("ollama", "win32")[1][1].at(-1), /OllamaSetup\.exe.*VERYSILENT/);
  assert.equal(installCommands("docker", "linux").length, 0);  // o app não usa mais o Docker
  assert.match(manualSteps("uv"), /instale pela página/);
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

test("winget instala só para o usuário primeiro; o da máquina toda fica por último", () => {
  for (const id of ["uv", "deno", "ollama"]) {
    const cmds = installCommands(id, "win32", { arch: "x64", home: "C:\\Users\\a" });
    assert.deepEqual(cmds[0][1].slice(-4, -2), ["--scope", "user"], id);
    const last = cmds[cmds.length - 1];
    assert.equal(last[0], "winget", id);
    assert.ok(!last[1].includes("--scope"), id);
    assert.ok(cmds.length >= 3, id);
  }
});

test("caminho longo: só no Windows, e só quando a pasta do app come a folga das bibliotecas", () => {
  const { longPathRisk, isLongPathError, longPathAdvice } = require("../src/platform");
  const short = "C:\\Users\\ana\\AppData\\Roaming\\Investiment Guide\\runtime\\analyzer\\.venv";
  const long = `C:\\Users\\${"maria.fernanda.oliveira.de.souza".repeat(2)}\\OneDrive - Empresa Muito Grande Ltda\\AppData\\Roaming\\Investiment Guide\\runtime\\analyzer\\.venv`;
  assert.equal(longPathRisk(short, "win32"), null);
  assert.ok(longPathRisk(long, "win32") < 150);
  assert.equal(longPathRisk(long, "darwin"), null);
  assert.ok(isLongPathError("error: failed to write file: O nome do arquivo ou a extensão é muito grande. (os error 206)"));
  assert.ok(isLongPathError("OSError: [WinError 206] The filename or extension is too long"));
  assert.ok(!isLongPathError("error: Failed to download distribution (network)"));
  assert.match(longPathAdvice(long), /LongPathsEnabled -Value 1/);
});
