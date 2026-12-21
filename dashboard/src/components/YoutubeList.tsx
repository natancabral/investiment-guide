import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, post, put } from "../api";
import { errorText } from "./settings";

type Item = { line: string; ok: boolean; error?: string; kind?: "channel" | "video"; name?: string; title?: string; author?: string; duplicate?: boolean };
type State = { text: string; items: Item[]; included: { name: string; url: string }[] };

const EXAMPLE = "@investidorsardinha\nhttps://www.youtube.com/@auvpcapital\nhttps://www.youtube.com/watch?v=…";

function describe(i: Item) {
  if (!i.ok) return <span className="negativo">✗ {i.error}</span>;
  if (i.kind === "video") return <span className="positivo">▶ Vídeo: {i.title}{i.author ? ` (${i.author})` : ""}</span>;
  return <span className={i.duplicate ? "neutro" : "positivo"}>● Canal: {i.name}{i.duplicate ? " (já incluído por padrão)" : ""}</span>;
}

/** Canais e vídeos do YouTube indicados pelo usuário: transcritos e analisados como as demais fontes. */
export default function YoutubeList() {
  const qc = useQueryClient();
  const state = useQuery({ queryKey: ["youtube"], queryFn: () => api<State>("/youtube") });
  const [draft, setDraft] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (text: string) => put<State>("/youtube", { text }),
    onSuccess: (data) => { qc.setQueryData(["youtube"], data); setDraft(null); },
  });
  const collect = useMutation({ mutationFn: () => post("/run/collect") });
  const text = draft ?? state.data?.text ?? "";

  return (
    <>
      <h3>Canais e vídeos do YouTube</h3>
      <p className="sub">Um por linha: o endereço ou @ do canal, ou o link de um vídeo. De cada canal entram os vídeos novos; um vídeo avulso entra uma vez. A IA transcreve o vídeo e tira dele o resumo, os tickers e a tese, que aparecem em Notícias e vídeos. Linhas começando com # são ignoradas.</p>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(text); }}>
        <label className="f">Canais e vídeos
          <textarea rows={8} value={text} placeholder={EXAMPLE} spellCheck={false} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <div className="row">
          <button disabled={draft === null || save.isPending}>{save.isPending ? "Verificando…" : "Salvar"}</button>
          {draft !== null && <button type="button" className="sec" onClick={() => setDraft(null)}>Descartar</button>}
          <button type="button" className="sec" disabled={collect.isPending || draft !== null} onClick={() => collect.mutate()}>Coletar agora</button>
          {collect.isSuccess && <span className="positivo">Coleta iniciada. A transcrição roda no próximo ciclo de análise.</span>}
          {save.isError && errorText(save.error)}{collect.isError && errorText(collect.error)}
        </div>
      </form>
      {!!state.data?.items.length && (
        <ul className="plain" aria-label="Resultado de cada linha">
          {state.data.items.map((i) => <li key={i.line}><code>{i.line}</code> {describe(i)}</li>)}
        </ul>
      )}
      {!!state.data?.included.length && (
        <details>
          <summary className="muted">Canais já incluídos por padrão ({state.data.included.length})</summary>
          <ul className="plain">{state.data.included.map((c) => <li key={c.url}><a href={c.url} target="_blank" rel="noreferrer">{c.name}</a></li>)}</ul>
        </details>
      )}
    </>
  );
}
