import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, type NewsItem } from "../api";
import Zone from "../components/Zone";
import { SkNews, SkTable } from "../components/Skeleton";

export default function News() {
  const [kind, setKind] = useState("");
  const [category, setCategory] = useState("");
  const [preferred, setPreferred] = useState(false);
  const [ticker, setTicker] = useState("");
  const qs = new URLSearchParams({ limit: "80" });
  if (kind) qs.set("kind", kind);
  if (category) qs.set("category", category);
  if (preferred) qs.set("preferred", "true");
  if (ticker) qs.set("ticker", ticker);
  const news = useQuery({ queryKey: ["news", qs.toString()], queryFn: () => api<NewsItem[]>(`/news?${qs}`), placeholderData: keepPreviousData });
  const sent = useQuery({ queryKey: ["news-sentiment"], queryFn: () => api<any[]>("/news/sentiment") });
  return (
    <>
      <h2>Notícias e vídeos</h2>
      <p className="sub">Portais, canais e fontes oficiais. Resumo, sentimento e tickers vêm da IA configurada (Ollama ou Claude) e podem errar: confira a fonte.</p>
      <div className="row">
        <select value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Matérias e vídeos</option><option value="article">Matérias</option><option value="video">Vídeos</option></select>
        <select value={category} onChange={(e) => setCategory(e.target.value)}><option value="">Todas as categorias</option><option value="investidor">Investidores</option><option value="portal">Portais</option><option value="oficial">Oficiais</option><option value="cripto">Cripto</option></select>
        <label><input type="checkbox" checked={preferred} onChange={(e) => setPreferred(e.target.checked)} /> só preferidos</label>
        <input placeholder="Ticker (ex.: PETR4)" value={ticker} onChange={(e) => setTicker(e.target.value)} style={{ width: 150 }} />
      </div>
      {sent.isLoading && <div style={{ marginBottom: 16 }}><SkTable head={["Fonte (14 dias)", "Itens analisados", "Sentimento médio"]} rows={4} /></div>}
      {sent.data && sent.data.length > 0 && (
        <table style={{ marginBottom: 16 }}><thead><tr><th>Fonte (14 dias)</th><th>Itens analisados</th><th>Sentimento médio</th></tr></thead>
          <tbody>{sent.data.map((s) => <tr key={s.source}><td>{s.preferred ? "★ " : ""}{s.source}</td><td>{s.n}</td><td className={s.avg_sentiment > 0.15 ? "positivo" : s.avg_sentiment < -0.15 ? "negativo" : "neutro"}>{s.avg_sentiment?.toFixed(2)}</td></tr>)}</tbody></table>
      )}
      {news.isLoading && <SkNews />}
      <div className={news.isPlaceholderData ? "refreshing" : undefined}>
      {news.data?.map((n) => (
        <div className="news" key={n.id}>
          <h4>{n.url.startsWith("http") ? <a href={n.url} target="_blank" rel="noreferrer">{n.kind === "video" ? "▶ " : ""}{n.title}</a> : n.title}</h4>
          <div className="muted">{n.preferred ? "★ " : ""}{n.source} · {new Date(n.published_at ?? n.collected_at).toLocaleString("pt-BR")}
            {n.sentiment_label && <> · <Zone zone={n.sentiment_label} /></>}{n.horizon && n.horizon !== "indefinido" && <> · horizonte {n.horizon}</>}</div>
          {n.summary ? <p>{n.summary}</p> : <p className="muted">{n.status === "new" ? "Aguardando análise." : n.status === "skipped" ? "Sem texto para analisar." : n.status === "failed" ? "A análise falhou." : ""}</p>}
          {n.thesis && <p><b>Tese:</b> {n.thesis}</p>}
          <div>{n.tickers.map((t) => <span className="tag" key={t}>{t}</span>)}{n.model && <span className="muted"> {n.provider}:{n.model}</span>}
            {n.has_transcript && <> · <Link to={`/videos?v=${n.id}`}>Ler transcrição</Link></>}</div>
        </div>
      ))}
      </div>
      {news.data?.length === 0 && <p className="muted">Nada ainda. O coletor de notícias grava aqui a cada ciclo.</p>}
    </>
  );
}
