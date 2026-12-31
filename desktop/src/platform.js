// Tudo que muda entre macOS, Windows e Linux. Sem Electron, para poder testar com qualquer plataforma.
const os = require("node:os");
const path = require("node:path");

/** Apps abertos pela interface gráfica nem sempre herdam o PATH do terminal. */
function extraPaths(platform = process.platform, env = process.env, home = os.homedir()) {
  if (platform === "win32") {
    const local = env.LOCALAPPDATA || path.win32.join(home, "AppData", "Local");
    const programs = env.ProgramFiles || "C:\\Program Files";
    return [
      path.win32.join(home, ".local", "bin"), path.win32.join(home, ".deno", "bin"),
      path.win32.join(local, "Microsoft", "WinGet", "Links"), path.win32.join(local, "Programs", "Ollama"),
      path.win32.join(programs, "Docker", "Docker", "resources", "bin"),
    ];
  }
  const user = [path.posix.join(home, ".local/bin"), path.posix.join(home, ".deno/bin"), "/usr/local/bin"];
  if (platform !== "darwin") return user;
  // o Ollama baixado sem Homebrew fica em ~/Applications; o comando ollama vem dentro do app
  return ["/opt/homebrew/bin", ...user, "/Applications/Docker.app/Contents/Resources/bin",
    "/Applications/Ollama.app/Contents/Resources", path.posix.join(home, "Applications/Ollama.app/Contents/Resources")];
}

const venvExecutable = (venv, name, platform = process.platform) =>
  platform === "win32" ? path.join(venv, "Scripts", `${name}.exe`) : path.join(venv, "bin", name);

const PACKAGES = {
  uv: { brew: ["uv"], winget: "astral-sh.uv" },
  deno: { brew: ["deno"], winget: "DenoLand.Deno" },
  ollama: { brew: ["--cask", "ollama-app"], winget: "Ollama.Ollama" },
};

const UV_SCRIPT = "https://astral.sh/uv/install.sh";
const OLLAMA_MAC_ZIP = 'mkdir -p "$HOME/Applications" && curl -fsSL -o "$TMPDIR/ollama.zip" '
  + 'https://ollama.com/download/Ollama-darwin.zip && ditto -xk "$TMPDIR/ollama.zip" "$HOME/Applications" '
  + '&& rm -f "$TMPDIR/ollama.zip"';
// instalador do Windows (Inno Setup) em modo silencioso, só para o usuário: para quando não há winget
const OLLAMA_WIN = "$f = Join-Path $env:TEMP 'OllamaSetup.exe'; "
  + "Invoke-WebRequest -UseBasicParsing https://ollama.com/download/OllamaSetup.exe -OutFile $f; "
  + "Start-Process $f -ArgumentList '/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES' -Wait; Remove-Item $f";
const DENO_TARGET = { darwin: { arm64: "aarch64-apple-darwin", x64: "x86_64-apple-darwin" },
  linux: { arm64: "aarch64-unknown-linux-gnu", x64: "x86_64-unknown-linux-gnu" },
  win32: { arm64: "x86_64-pc-windows-msvc", x64: "x86_64-pc-windows-msvc" } };  // Windows ARM roda o x64

const release = (repo, file) => `https://github.com/${repo}/releases/latest/download/${file}`;
const FETCH_PY = () => require("node:fs").readFileSync(path.join(__dirname, "fetch.py"), "utf8");

/** Baixa e extrai com o Python do uv (instalado antes de tudo): não depende de unzip, zstd nem de senha. */
const fetchTo = (url, dest) => ["uv", ["run", "--no-project", "--python", "3.14", "python", "-c", FETCH_PY(), url, dest]];

/** Comandos que instalam o requisito, em ordem de preferência: se um falhar, o app tenta o próximo.
 * Todos gravam só na pasta do usuário ou usam o gerenciador do sistema que dispensa senha (Homebrew, winget). */
function installCommands(id, platform = process.platform, { brew = false, arch = process.arch, home = os.homedir() } = {}) {
  const out = [];
  const winget = (...scope) => ["winget", ["install", "--id", PACKAGES[id].winget, "--exact", "--silent", ...scope,
    "--accept-package-agreements", "--accept-source-agreements"]];
  // só para o usuário: sem --scope o winget pode escolher o instalador da máquina toda, e o pedido de
  // administrador (UAC) fica escondido atrás das janelas com --silent; a instalação parece travada
  if (platform === "win32") out.push(winget("--scope", "user"));
  if (platform === "darwin" && brew) out.push(["brew", ["install", ...PACKAGES[id].brew]]);
  const join = platform === "win32" ? path.win32.join : path.posix.join;
  if (id === "uv") {
    if (platform === "win32") out.push(["powershell", ["-NoProfile", "-ExecutionPolicy", "ByPass", "-Command",
      "irm https://astral.sh/uv/install.ps1 | iex"]]);
    else out.push(["sh", ["-c", `(curl -LsSf ${UV_SCRIPT} || wget -qO- ${UV_SCRIPT}) | sh`]]);
  }
  if (id === "deno") {
    const target = (DENO_TARGET[platform] ?? {})[arch === "arm64" ? "arm64" : "x64"];
    if (target) out.push(fetchTo(release("denoland/deno", `deno-${target}.zip`), join(home, ".deno", "bin")));
  }
  if (id === "ollama") {
    if (platform === "win32") out.push(["powershell", ["-NoProfile", "-ExecutionPolicy", "ByPass", "-Command", OLLAMA_WIN]]);
    if (platform === "darwin") out.push(["sh", ["-c", OLLAMA_MAC_ZIP]]);
    // Linux: o pacote oficial vai para ~/.local (bin/ollama e lib/ollama), sem o script que pede sudo
    if (platform === "linux") out.push(fetchTo(release("ollama/ollama", `ollama-linux-${arch === "arm64" ? "arm64" : "amd64"}.tar.zst`),
      join(home, ".local")));
  }
  // último recurso: o pacote que só existe para a máquina toda (aí sim o Windows pede administrador)
  if (platform === "win32") out.push(winget());
  return out;
}

/** Windows sem caminhos longos (o padrão) recusa caminhos de mais de 260 caracteres. As bibliotecas do Python
 * ficam bem fundas dentro da pasta do app: com um nome de usuário longo a instalação falha sem dizer o motivo. */
const WIN_MAX_PATH = 260;
const DEEPEST_LIBRARY = 150; // folga para o caminho mais fundo dentro de site-packages

function longPathRisk(venvDir, platform = process.platform) {
  if (platform !== "win32") return null;
  const budget = WIN_MAX_PATH - path.win32.join(venvDir, "Lib", "site-packages").length;
  return budget < DEEPEST_LIBRARY ? budget : null;
}

/** Erro do Windows de caminho comprido demais, nas formas que o uv, o Python e o Windows escrevem. */
function isLongPathError(text) {
  return /os error 206|ERROR_FILENAME_EXCED_RANGE|filename or extension is too long|nome do arquivo ou a extensão é muito grande|path too long|WinError 206/i
    .test(String(text));
}

function longPathAdvice(venvDir) {
  return "O Windows recusou um caminho longo demais ao instalar as bibliotecas do Python "
    + `(a pasta do app é ${venvDir}). Para resolver, ligue os caminhos longos do Windows: abra o PowerShell como `
    + "administrador e rode  New-ItemProperty -Path HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem "
    + "-Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force  e depois clique em Tentar de novo.";
}

/** O que dizer quando nenhum comando funcionou (sem internet, antivírus bloqueando…). */
function manualSteps() {
  return "Não consegui instalar sozinho. Confira a internet ou instale pela página que abri; o app continua quando ele aparecer.";
}

/** Como abrir o Docker ou o Ollama já instalados. `detached` = processo que continua rodando. */
function startCommand(id, platform = process.platform, env = process.env) {
  const app = { docker: "Docker", ollama: "Ollama" }[id];
  if (!app) return null;
  // o Ollama baixado em ~/Applications ainda pode não estar registrado no sistema: abre pelo caminho
  if (platform === "darwin" && id === "ollama")
    return { cmd: "sh", args: ["-c", 'open -a Ollama 2>/dev/null || open "$HOME/Applications/Ollama.app"'] };
  if (platform === "darwin") return { cmd: "open", args: ["-a", app] };
  if (platform === "win32") {
    const exe = id === "docker"
      ? path.win32.join(env.ProgramFiles || "C:\\Program Files", "Docker", "Docker", "Docker Desktop.exe")
      : path.win32.join(env.LOCALAPPDATA || "", "Programs", "Ollama", "ollama app.exe");
    return { cmd: exe, args: [], detached: true };
  }
  if (id === "ollama") return { cmd: "ollama", args: ["serve"], detached: true };
  // Docker no Linux: Docker Desktop do usuário, se houver. O serviço do sistema exige sudo.
  return { cmd: "systemctl", args: ["--user", "start", "docker-desktop"] };
}

/** Como fechar o Ollama que o app abriu (no Linux o app guarda o processo do `ollama serve` e o encerra direto). */
function stopCommand(id, platform = process.platform) {
  if (id !== "ollama") return null;
  if (platform === "darwin") return { cmd: "osascript", args: ["-e", 'quit app "Ollama"'] };
  // "ollama app.exe" é o ícone da bandeja; o ollama.exe é o servidor que ele abre
  if (platform === "win32") return { cmd: "taskkill", args: ["/f", "/t", "/im", "ollama app.exe", "/im", "ollama.exe"] };
  return null;
}

/** Navegadores que o browser-use acha sozinho. Sem nenhum, a instalação baixa um Chromium próprio. */
function browserCandidates(platform = process.platform, env = process.env, home = os.homedir()) {
  if (platform === "darwin")
    return ["Google Chrome.app/Contents/MacOS/Google Chrome", "Chromium.app/Contents/MacOS/Chromium",
      "Brave Browser.app/Contents/MacOS/Brave Browser"]
      .flatMap((p) => [path.posix.join("/Applications", p), path.posix.join(home, "Applications", p)]);
  if (platform === "win32") {
    const programs = [env.ProgramFiles || "C:\\Program Files", env["ProgramFiles(x86)"] || "C:\\Program Files (x86)"];
    return programs.flatMap((p) => [path.win32.join(p, "Google", "Chrome", "Application", "chrome.exe"),
      path.win32.join(p, "Microsoft", "Edge", "Application", "msedge.exe")]);
  }
  return ["/usr/bin/google-chrome-stable", "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/snap/bin/chromium", "/usr/bin/brave-browser"];
}

module.exports = { extraPaths, venvExecutable, installCommands, manualSteps, startCommand, stopCommand, browserCandidates,
  longPathRisk, isLongPathError, longPathAdvice };
