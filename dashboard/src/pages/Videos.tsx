import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { SkNews, SkText } from "../components/Skeleton";
import Zone from "../components/Zone";
import Download from "../components/Download";

interface VideoRow {
  id: number; title: string; url: string; published_at: string | null; collected_at: string; source_slug: string; source: string;
  origin: string; language: string | null; chars: number; transcribed_at: string; summary: string | null;
  sentiment_label: string | null; tickers: string[];
}
interface Channel { slug: string; name: string; transcribed: number; waiting: number }
interface VideoDetail {
  id: number; title: string; url: string; published_at: string | null; source: string; origin: string; language: string | null;
  markdown: string; paragraphs: { start: number | null; text: string }[]; has_srt: boolean;
  summary: string | null; sentiment_label: string | null; tickers: string[]; thesis: string | null; horizon: string | null;
}

const ORIGIN: Record<string, string> = { captions: "legenda do YouTube", whisper: "transcrito no seu computador (Whisper)" };
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("pt-BR") : "sem data");
const clock = (s: number) => {
  const t = Math.floor(s), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), sec = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${String(m).padStart(2, "0")}:${sec}`;
};
const at = (url: string, s: number) => `${url}${url.includes("?") ? "&" : "?"}t=${Math.floor(s)}s`;

function useDebounced<T>(value: T, ms = 350) {
  const [v, setV] = useState(value);
  useEffect(() => { const id = setTimeout(() => setV(value), ms); return () => clearTimeout(id); }, [value, ms]);
  return v;
}

function Reader({ id }: { id: number }) {
  const d = useQuery({ queryKey: ["video", id], queryFn: () => api<VideoDetail>(`/videos/${id}`) });
  const [copied, setCopied] = useState(false);
  if (d.isLoading) return <div className="news"><SkText lines={10} label="Abrindo transcrição…" /></div>;
  if (d.isError || !d.data) return <div className="news"><p className="err">Não consegui abrir esta transcrição.</p></div>;
  const v = d.data;
  const copy = async () => { await navigator.clipboard.writeText(v.markdown); setCopied(true); setTimeout(() => setCopied(false), 1500); };
  return (
    <article className="news video-reader">
      <h3 style={{ marginTop: 0 }}><a href={v.url} target="_blank" rel="noreferrer">▶ {v.title}</a></h3>
      <div className="muted">{v.source} · {day(v.published_at)} · {ORIGIN[v.origin] ?? v.origin}{v.language ? ` (${v.language})` : ""}</div>
      <div className="row" style={{ margin: "10px 0" }}>
        <Download href={`/api/videos/${v.id}/transcript.md`} fallbackName="transcricao.md">Baixar .md</Download>
        {v.has_srt && <Download href={`/api/videos/${v.id}/transcript.srt`} fallbackName="legenda.srt">Baixar legenda .srt</Download>}
        <button type="button" className="sec" onClick={copy}>{copied ? "Copiado" : "Copiar Markdown"}</button>
      </div>
      {(v.summary || v.thesis) && (
        <div className="hint" style={{ marginBottom: 12 }}>
          {v.summary && <p style={{ marginTop: 0 }}><b>Resumo da IA:</b> {v.summary}</p>}
          {v.thesis && <p><b>Tese:</b> {v.thesis}</p>}
          <div>{v.sentiment_label && <Zone zone={v.sentiment_label} />}{v.horizon && v.horizon !== "indefinido" && <span className="muted"> horizonte {v.horizon} </span>}
            {v.tickers.map((t) => <span className="tag" key={t}>{t}</span>)}</div>
        </div>
      )}
      <h4>Transcrição</h4>
      {v.paragraphs.map((p, i) => (
        <p key={i} className="transcript-p">
          {p.start !== null && <a className="ts" href={at(v.url, p.start)} target="_blank" rel="noreferrer">{clock(p.start)}</a>}
          {p.text}
        </p>
      ))}
    </article>
  );
}

export default function Videos() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [source, setSource] = useState("");
  const query = useDebounced(q);
  const qs = new URLSearchParams({ limit: "300" });
  if (query.trim()) qs.set("q", query.trim());
  if (source) qs.set("source", source);
  const list = useQuery({ queryKey: ["videos", qs.toString()], queryFn: () => api<{ items: VideoRow[]; channels: Channel[] }>(`/videos?${qs}`), placeholderData: keepPreviousData });
  const selected = Number(params.get("v")) || list.data?.items[0]?.id || null;
  const waiting = list.data?.channels.reduce((n, c) => n + c.waiting, 0) ?? 0;

  return (
    <>
      <h2>Vídeos transcritos</h2>
      <p className="sub">
        Tudo o que os canais disseram, em texto. A cada coleta o app busca os vídeos dos últimos 3 meses de cada canal,
        transcreve (legenda do YouTube ou Whisper) e guarda a transcrição com o minuto de cada trecho. Baixe em Markdown ou como legenda .srt.
      </p>
      <div className="row">
        <input placeholder="Procurar no título ou no que foi dito (ex.: Selic, HGLG11)" value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: "1 1 280px" }} />
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">Todos os canais</option>
          {list.data?.channels.map((c) => <option key={c.slug} value={c.slug}>{c.name} ({c.transcribed})</option>)}
        </select>
        {waiting > 0 && <span className="muted">{waiting} vídeo(s) na fila para transcrever</span>}
      </div>
      {list.isLoading && <SkNews />}
      {list.data && list.data.items.length === 0 && (
        <p className="muted">{query || source ? "Nada encontrado com esse filtro." : "Nenhum vídeo transcrito ainda. A coleta roda a cada hora; depois a análise transcreve os vídeos da fila."}</p>
      )}
      {list.data && list.data.items.length > 0 && (
        <div className={`videos${list.isPlaceholderData ? " refreshing" : ""}`}>
          <ul className="video-list">
            {list.data.items.map((v) => (
              <li key={v.id}>
                <button type="button" className={v.id === selected ? "active" : ""} onClick={() => setParams({ v: String(v.id) }, { replace: true })}>
                  <b>{v.title}</b>
                  <span className="muted">{v.source} · {day(v.published_at ?? v.collected_at)} · {Math.max(1, Math.round(v.chars / 1000))} mil caracteres</span>
                  {v.tickers.length > 0 && <span>{v.tickers.slice(0, 5).map((t) => <span className="tag" key={t}>{t}</span>)}</span>}
                </button>
              </li>
            ))}
          </ul>
          {selected && <Reader key={selected} id={selected} />}
        </div>
      )}
    </>
  );
}
