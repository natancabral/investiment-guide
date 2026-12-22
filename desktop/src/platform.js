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
  docker: { brew: ["--cask", "docker-desktop"], winget: "Docker.DockerDesktop" },
  uv: { brew: ["uv"], winget: "astral-sh.uv" },
  deno: { brew: ["deno"], winget: "DenoLand.Deno" },
  ollama: { brew: ["--cask", "ollama-app"], winget: "Ollama.Ollama" },
};

/** Instaladores oficiais que gravam só na pasta do usuário (sem sudo), para macOS sem Homebrew e Linux. */
const SCRIPTS = {
  uv: "curl -LsSf https://astral.sh/uv/install.sh | sh",
  deno: "curl -fsSL https://deno.land/install.sh | sh -s -- -y",
};
const OLLAMA_MAC_ZIP = 'mkdir -p "$HOME/Applications" && curl -fsSL -o "$TMPDIR/ollama.zip" '
  + 'https://ollama.com/download/Ollama-darwin.zip && ditto -xk "$TMPDIR/ollama.zip" "$HOME/Applications" '
  + '&& rm -f "$TMPDIR/ollama.zip"';

/** Comando que instala o requisito, ou null quando a pessoa precisa instalar (veja manualSteps). */
function installCommand(id, platform = process.platform, { brew = false } = {}) {
  if (platform === "win32")
    return ["winget", ["install", "--id", PACKAGES[id].winget, "--exact", "--accept-package-agreements", "--accept-source-agreements"]];
  if (platform === "darwin" && brew) return ["brew", ["install", ...PACKAGES[id].brew]];
  if (platform === "darwin" && id === "ollama") return ["sh", ["-c", OLLAMA_MAC_ZIP]];
  if (SCRIPTS[id]) return ["sh", ["-c", SCRIPTS[id]]];
  return null;
}

/** O que dizer quando não dá para instalar por aqui. */
function manualSteps(id, platform = process.platform) {
  if (platform === "linux" && id === "docker")
    return "No Linux o Docker pede senha de administrador. Num terminal, rode: "
      + "curl -fsSL https://get.docker.com | sudo sh && sudo usermod -aG docker $USER — depois saia e entre de novo na sessão.";
  if (platform === "linux" && id === "ollama")
    return "No Linux o Ollama pede senha de administrador. Num terminal, rode: curl -fsSL https://ollama.com/install.sh | sh";
  if (platform === "linux" && id === "deno")
    return "O instalador do Deno precisa do unzip (Ubuntu/Debian: sudo apt install unzip; Fedora: sudo dnf install unzip).";
  if (platform === "darwin" && id === "docker")
    return "Baixe o Docker Desktop na página que abri e arraste para Aplicativos (ou instale o Homebrew em brew.sh e clique em Instalar de novo).";
  if (platform === "win32")
    return "Se o winget não existir, atualize o \"Instalador de Aplicativo\" na Microsoft Store, ou instale pela página que abri.";
  return "Instale pela página que abri e clique em Verificar.";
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

module.exports = { extraPaths, venvExecutable, installCommand, manualSteps, startCommand, stopCommand, browserCandidates };
