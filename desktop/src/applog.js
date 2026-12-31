// Log do processo principal em logs/app.log, gravado na hora: se a abertura travar, a última linha diz onde.
// Também leitura incremental dos logs para a tela de logs (só arquivos da lista, sem caminho vindo de fora).
const fs = require("node:fs");
const path = require("node:path");

/** Arquivos que a tela de logs pode ler: id → nome em logs/. */
const LOG_FILES = {
  app: { file: "app.log", label: "Abertura e app" },
  analyzer: { file: "analyzer.log", label: "Serviço (API e agendador)" },
  background: { file: "segundo-plano.log", label: "Segundo plano (IA, Deno)" },
  postgres: { file: "postgres.log", label: "Banco de dados (Postgres)" },
  timing: { file: "abertura.log", label: "Tempo das aberturas" },
};

const MAX_BYTES = 5 * 1024 * 1024; // acima disso o app.log vira app.log.1 na abertura
const TAIL_BYTES = 256 * 1024; // primeira leitura: só o fim do arquivo

/** Hora local (é a que a pessoa vê no relógio), com milissegundos. */
function stamp(date = new Date()) {
  const p = (n, w = 2) => String(n).padStart(w, "0");
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())} `
    + `${p(date.getHours())}:${p(date.getMinutes())}:${p(date.getSeconds())}.${p(date.getMilliseconds(), 3)}`;
}

/** dir(): pasta logs/ (função porque o userData só é conhecido depois). */
function createLog(dir) {
  const listeners = new Set();
  let rotated = false;
  const file = () => path.join(dir(), LOG_FILES.app.file);

  function write(level, message) {
    const text = String(message instanceof Error ? message.stack || message.message : message);
    const line = `${stamp()} ${level.padEnd(5)} ${text.replace(/\r?\n/g, "\n    ")}`;
    try {
      fs.mkdirSync(dir(), { recursive: true });
      if (!rotated) {
        rotated = true;
        if (fs.existsSync(file()) && fs.statSync(file()).size > MAX_BYTES) fs.renameSync(file(), `${file()}.1`);
      }
      fs.appendFileSync(file(), `${line}\n`);
    } catch { /* disco cheio ou sem permissão: o log nunca derruba o app */ }
    for (const fn of listeners) {
      try { fn(line); } catch { /* janela fechando */ }
    }
    return line;
  }

  return {
    info: (m) => write("INFO", m),
    warn: (m) => write("WARN", m),
    error: (m) => write("ERROR", m),
    onLine: (fn) => { listeners.add(fn); return () => listeners.delete(fn); },
    file,
  };
}

/** Lê um log a partir de offset. Sem offset (ou arquivo que encolheu/rodou), devolve só o fim. */
function readLog(dir, id, offset) {
  const entry = LOG_FILES[id];
  if (!entry) throw new Error("log desconhecido");
  const file = path.join(dir, entry.file);
  let size = 0;
  let mtime = null;
  try {
    const st = fs.statSync(file);
    size = st.size;
    mtime = st.mtime.toISOString();
  } catch {
    return { id, text: "", size: 0, mtime: null, exists: false, reset: true };
  }
  const reset = !Number.isInteger(offset) || offset < 0 || offset > size;
  const start = reset ? Math.max(0, size - TAIL_BYTES) : offset;
  const length = Math.min(size - start, TAIL_BYTES);
  let text = "";
  if (length > 0) {
    const fd = fs.openSync(file, "r");
    try {
      const buffer = Buffer.alloc(length);
      fs.readSync(fd, buffer, 0, length, start);
      text = buffer.toString("utf8");
    } finally {
      fs.closeSync(fd);
    }
    // começou no meio de uma linha: descarta o pedaço
    if (reset && start > 0) text = text.slice(text.indexOf("\n") + 1);
  }
  return { id, text, size: start + length, mtime, exists: true, reset };
}

module.exports = { createLog, readLog, LOG_FILES, stamp };
