import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type NewsItem } from "../api";
import Zone from "./Zone";
import { SkNews } from "./Skeleton";

const KINDS: [string, string][] = [["", "Tudo"], ["article", "Matérias"], ["video", "Vídeos"]];

/** Últimas notícias e vídeos com o resumo da IA, para o Início. A lista completa fica em Mercado > Notícias e vídeos. */
export default function LatestNews() {
  const [kind, setKind] = useState("");
  const qs = new URLSearchParams({ limit: "8" });
  if (kind) qs.set("kind", kind);
  const news = useQuery({ queryKey: ["news", qs.toString()], queryFn: () => api<NewsItem[]>(`/news?${qs}`), refetchInterval: 120_000 });
  return (
    <>
      <div className="h3-row">
        <h3>Últimas notícias e vídeos</h3>
        <div className="pills" role="group" aria-label="Tipo">{KINDS.map(([k, t]) => <button key={k} type="button" className={k === kind ? "on" : ""} aria-pressed={k === kind} onClick={() => setKind(k)}>{t}</button>)}</div>
      </div>
      {news.isLoading ? <SkNews n={3} /> : !news.data?.length ? <p className="muted">Nada ainda. O coletor grava aqui a cada ciclo.</p> : (
        <div className="news-grid">
          {news.data.map((n) => (
            <article className="card news-card" key={n.id}>
              <div className="muted small">{n.kind === "video" ? "▶ Vídeo" : "Matéria"} · {n.preferred ? "★ " : ""}{n.source} · {new Date(n.published_at ?? n.collected_at).toLocaleDateString("pt-BR")}</div>
              <b>{n.url.startsWith("http") ? <a href={n.url} target="_blank" rel="noreferrer">{n.title}</a> : n.title}</b>
              {n.summary ? <p>{n.summary}</p> : <p className="muted">{n.status === "new" ? "Aguardando resumo da IA." : "Sem resumo."}</p>}
              <div>{n.sentiment_label && <Zone zone={n.sentiment_label} />} {n.tickers.slice(0, 4).map((t) => <span className="tag" key={t}>{t}</span>)}</div>
            </article>
          ))}
        </div>
      )}
      <p className="muted">Resumos feitos pela IA configurada; podem errar, confira a fonte. <Link to="/noticias">Ver todas as notícias e vídeos</Link></p>
    </>
  );
}
