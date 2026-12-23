import { useEffect, useRef, useState, type RefObject } from "react";
import { Busy } from "./Download";
import { exportMarkdown, exportPdf, exportXlsx } from "../exportPage";

const OPTIONS = [
  { key: "pdf", label: "PDF", hint: "com títulos e gráficos", run: exportPdf },
  { key: "xlsx", label: "Excel", hint: "uma aba por tabela", run: exportXlsx },
  { key: "md", label: "Markdown", hint: "texto e tabelas (.md)", run: exportMarkdown },
] as const;

/** Botão "Exportar" com submenu de formatos. Exporta o que está dentro de `target`. */
export default function ExportMenu({ target, name }: { target: RefObject<HTMLElement | null>; name: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);

  const run = async (o: (typeof OPTIONS)[number]) => {
    if (!target.current) return;
    setOpen(false);
    setBusy(o.key);
    setError(null);
    // deixa o navegador pintar o "Gerando…" antes: montar PDF/Excel ocupa a tela por alguns segundos
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
    try { await o.run(target.current, name); } catch (e) { setError(`Não foi possível exportar: ${(e as Error).message}`); } finally { setBusy(null); }
  };

  return (
    <div className="export" ref={box} data-export="skip">
      <button type="button" className="sec" aria-haspopup="menu" aria-expanded={open} disabled={busy !== null} onClick={() => setOpen(!open)}>
        {busy ? <Busy>Gerando…</Busy> : "Exportar"}
      </button>
      {open && (
        <div className="export-menu" role="menu">
          {OPTIONS.map((o) => (
            <button key={o.key} type="button" role="menuitem" onClick={() => run(o)}>
              <b>{o.label}</b><span>{o.hint}</span>
            </button>
          ))}
        </div>
      )}
      {error && <span className="err small">{error}</span>}
    </div>
  );
}
