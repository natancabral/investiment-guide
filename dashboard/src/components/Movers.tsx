import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, CLASS_NAMES, num, pct, type Signal } from "../api";
import Avatar from "./Avatar";
import { SkMovers } from "./Skeleton";

interface Mover { symbol: string; kind: string; close: number; change: number }

export default function Movers() {
  const sig = useQuery({ queryKey: ["signals"], queryFn: () => api<Signal[]>("/signals") });
  const list = (sig.data ?? []).filter((s) => s.asset_class !== "cripto");
  const quotes = useQueries({
    queries: list.map((s) => ({ queryKey: ["quotes-recent", s.symbol], queryFn: () => api<{ close: number | null }[]>(`/quotes/${s.symbol}?days=15`) })),
  });
  const movers: Mover[] = list.flatMap((s, i) => {
    const closes = (quotes[i]?.data ?? []).flatMap((q) => (q.close ? [q.close] : []));
    if (closes.length < 2) return [];
    const [prev, close] = closes.slice(-2);
    return [{ symbol: s.symbol, kind: s.asset_class, close, change: close / prev - 1 }];
  });
  if (sig.isLoading || quotes.some((q) => q.isLoading)) return <SkMovers />;
  if (movers.length === 0) return <p className="muted">Sem cotações ainda. Use “Atualizar agora”.</p>;

  const sorted = [...movers].sort((a, b) => b.change - a.change);
  const boxes: [string, string, Mover[]][] = [
    ["↑ Maiores altas", "positivo", sorted.filter((m) => m.change > 0).slice(0, 5)],
    ["↓ Maiores baixas", "negativo", sorted.filter((m) => m.change < 0).reverse().slice(0, 5)],
  ];
  return (
    <>
      <div className="two">
        {boxes.map(([title, tone, rows]) => (
          <section className="card movers" key={title}>
            <h4 className={tone}>{title}</h4>
            {rows.map((m) => (
              <Link className="mover" to="/mercado" key={m.symbol}>
                <Avatar symbol={m.symbol} />
                <div><b>{m.symbol}</b><div className="muted">{CLASS_NAMES[m.kind] ?? m.kind}</div></div>
                <i />
                <div className="num"><small className="sr">Valor (R$) </small>{num(m.close)}</div>
                <div className={`num ${tone}`}><small className="sr">Variação </small>{pct(m.change, 2)}</div>
              </Link>
            ))}
            {rows.length === 0 && <p className="muted">Nenhum ativo neste lado no último pregão.</p>}
          </section>
        ))}
      </div>
      <p className="muted">Último fechamento contra o anterior, só entre os ativos da sua lista. <Link to="/mercado">Ver todos</Link></p>
    </>
  );
}
