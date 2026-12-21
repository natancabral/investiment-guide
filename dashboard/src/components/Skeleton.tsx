import type { CSSProperties, ReactNode } from "react";

/* Placeholders com o formato do conteúdo que vai chegar. Leitores de tela ouvem só "Carregando…". */

type Size = number | string;

export function Sk({ w = "100%", h = 12, r = 6, style }: { w?: Size; h?: Size; r?: Size; style?: CSSProperties }) {
  return <span className="sk" aria-hidden="true" style={{ width: w, height: h, borderRadius: r, ...style }} />;
}

function Busy({ label = "Carregando…", children, className }: { label?: string; children: ReactNode; className?: string }) {
  return (
    <div className={className} role="status" aria-busy="true" aria-live="polite">
      <span className="sr">{label}</span>
      {children}
    </div>
  );
}

const widths = ["92%", "78%", "86%", "64%", "71%"];

export function SkText({ lines = 3, label }: { lines?: number; label?: string }) {
  return <Busy label={label} className="sk-stack">{Array.from({ length: lines }, (_, i) => <Sk key={i} w={i === lines - 1 ? "48%" : widths[i % widths.length]} />)}</Busy>;
}

export function SkCards({ n = 6, label }: { n?: number; label?: string }) {
  return (
    <Busy label={label} className="grid">
      {Array.from({ length: n }, (_, i) => (
        <div className="card sk-stack" key={i}><Sk w="60%" h={11} /><Sk w="75%" h={20} /><Sk w="40%" h={9} /></div>
      ))}
    </Busy>
  );
}

export function SkChips({ n = 5 }: { n?: number }) {
  return (
    <Busy className="chips">
      {Array.from({ length: n }, (_, i) => (
        <div className="chip" key={i}><div className="sk-stack" style={{ flex: 1 }}><Sk w="55%" h={11} /><Sk w="40%" h={10} /></div><Sk w={52} h={20} r={99} /></div>
      ))}
    </Busy>
  );
}

/** Tabela com o cabeçalho real (quando conhecido) e linhas falsas. */
export function SkTable({ head, cols = head?.length ?? 4, rows = 6, label }: { head?: string[]; cols?: number; rows?: number; label?: string }) {
  return (
    <Busy label={label}>
      <table className="sk-table">
        <thead><tr>{Array.from({ length: cols }, (_, c) => <th key={c}>{head?.[c] ?? <Sk w={60} h={10} />}</th>)}</tr></thead>
        <tbody>{Array.from({ length: rows }, (_, r) => (
          <tr key={r}>{Array.from({ length: cols }, (_, c) => <td key={c}><Sk w={c === 0 ? "70%" : widths[(r + c) % widths.length]} /></td>)}</tr>
        ))}</tbody>
      </table>
    </Busy>
  );
}

export function SkChart({ h = 300, label = "Carregando gráfico…", bare }: { h?: number; label?: string; bare?: boolean }) {
  const body = (
    <>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}><Sk w={140} h={22} /><Sk w={220} h={18} r={99} /></div>
      <div className="sk-chart" style={{ height: h }}><Sk h="100%" r={8} /></div>
    </>
  );
  return <Busy label={label} className={bare ? undefined : "chartbox"}>{body}</Busy>;
}

export function SkNews({ n = 4 }: { n?: number }) {
  return (
    <Busy label="Carregando notícias…">
      {Array.from({ length: n }, (_, i) => (
        <div className="news sk-stack" key={i}><Sk w="70%" h={16} /><Sk w="35%" h={10} /><Sk /><Sk w="88%" /><div className="row" style={{ margin: 0 }}><Sk w={54} h={16} /><Sk w={54} h={16} /></div></div>
      ))}
    </Busy>
  );
}

export function SkMovers() {
  return (
    <Busy label="Carregando cotações…" className="two">
      {[0, 1].map((b) => (
        <section className="card movers" key={b}>
          <Sk w={130} h={14} style={{ marginBottom: 10 }} />
          {Array.from({ length: 5 }, (_, i) => (
            <div className="mover" key={i}><Sk w={32} h={32} r={99} /><div className="sk-stack"><Sk w={64} /><Sk w={40} h={9} /></div><i /><Sk w={56} /><Sk w={48} /></div>
          ))}
        </section>
      ))}
    </Busy>
  );
}

/** Página inteira: título, subtítulo e um bloco do conteúdo. */
export function SkPage({ children }: { children?: ReactNode }) {
  return (
    <>
      <div className="sk-stack" style={{ marginBottom: 14 }}><Sk w={180} h={20} /><Sk w="55%" h={11} /></div>
      {children ?? <SkCards />}
    </>
  );
}
