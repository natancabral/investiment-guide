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
  return platform === "darwin" ? ["/opt/homebrew/bin", ...user, "/Applications/Docker.app/Contents/Resources/bin"] : user;
}

const venvExecutable = (venv, name, platform = process.platform) =>
  platform === "win32" ? path.join(venv, "Scripts", `${name}.exe`) : path.join(venv, "bin", name);

const PACKAGES = {
  docker: { brew: ["--cask", "docker-desktop"], winget: "Docker.DockerDesktop" },
  uv: { brew: ["uv"], winget: "astral-sh.uv" },
  deno: { brew: ["deno"], winget: "DenoLand.Deno" },
  ollama: { brew: ["--cask", "ollama-app"], winget: "Ollama.Ollama" },
};

/** Comando que instala o requisito, ou null quando exige senha de administrador (Linux). */
function installCommand(id, platform = process.platform) {
  if (platform === "darwin") return ["brew", ["install", ...PACKAGES[id].brew]];
  if (platform === "win32")
    return ["winget", ["install", "--id", PACKAGES[id].winget, "--exact", "--accept-package-agreements", "--accept-source-agreements"]];
  return null;
}

/** Como abrir o Docker ou o Ollama já instalados. `detached` = processo que continua rodando. */
function startCommand(id, platform = process.platform, env = process.env) {
  const app = { docker: "Docker", ollama: "Ollama" }[id];
  if (!app) return null;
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

module.exports = { extraPaths, venvExecutable, installCommand, startCommand };
