import { useState, type ReactNode } from "react";

/** Nome do arquivo no Content-Disposition (filename*=UTF-8''… ou filename="…"). */
function fileName(header: string | null, fallback: string) {
  const star = header?.match(/filename\*=UTF-8''([^;]+)/i);
  if (star) return decodeURIComponent(star[1]);
  return header?.match(/filename="?([^";]+)"?/i)?.[1] ?? fallback;
}

/** Spinner + texto, para botões que estão trabalhando. */
export const Busy = ({ children }: { children: ReactNode }) => <><span className="spin" aria-hidden="true" /> {children}</>;

/**
 * Botão de download que mostra "Baixando…" enquanto o servidor gera o arquivo.
 * Um <a download> comum não dá retorno nenhum: em arquivos grandes (backup) parecia que o app travou.
 */
export default function Download({ href, children, className = "", title, fallbackName = "arquivo" }: {
  href: string; children: ReactNode; className?: string; title?: string; fallbackName?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await fetch(href);
      if (!r.ok) {
        const text = await r.text();
        let msg = text; try { msg = JSON.parse(text).detail ?? text; } catch { /* texto puro */ }
        throw new Error(msg || `erro ${r.status}`);
      }
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = Object.assign(document.createElement("a"), { href: url, download: fileName(r.headers.get("Content-Disposition"), fallbackName) });
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(`Não foi possível baixar: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" className={className} title={title} disabled={busy} aria-busy={busy} onClick={run}>
        {busy ? <Busy>Baixando…</Busy> : children}
      </button>
      {error && <span className="err small" role="alert">{error}</span>}
    </>
  );
}
