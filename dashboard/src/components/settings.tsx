import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { api, put } from "../api";

export type SecretStatus = { configured: boolean; source: "tela" | "ambiente" | null; hint: string | null };

/** Linha de configuração: título e dica à esquerda, controles à direita (use dentro de `.sections`). */
export function Section({ title, hint, wide, children }: { title: string; hint?: ReactNode; wide?: boolean; children: ReactNode }) {
  return (
    <section aria-label={title} className={wide ? "wide" : undefined}>
      <header><h3>{title}</h3>{hint && <p>{hint}</p>}</header>
      <div>{children}</div>
    </section>
  );
}

export const errorText = (e: unknown) => <span className="err" role="alert">{(e as Error).message}</span>;
export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: () => api<any>("/config") });
export const useSecrets = () => useQuery({ queryKey: ["secrets"], queryFn: () => api<Record<string, SecretStatus>>("/secrets") });

/** Salva em /config ou /secrets e relê o que depende da mudança. */
export function useSave(path: "/config" | "/secrets", done: () => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: unknown) => put(path, body),
    onSuccess: async () => {
      await Promise.all(["config", "secrets", "llm", "models"].map((k) => qc.invalidateQueries({ queryKey: [k] })));
      done();
    },
  });
}

export function KeyField({ name, label, site }: { name: string; label: string; site?: string }) {
  const [value, setValue] = useState("");
  const status = useSecrets().data?.[name];
  const save = useSave("/secrets", () => setValue(""));
  const saved = status?.configured
    ? `${status.hint ? `termina em ${status.hint}, ` : ""}${status.source === "tela" ? "salva nesta tela" : "vinda do ambiente (.env ou app)"}`
    : "não informada";
  return (
    <form className="key-field" onSubmit={(e) => { e.preventDefault(); if (value.trim()) save.mutate({ [name]: value }); }}>
      <label className="f">{label}
        <input type="password" autoComplete="off" value={value} placeholder={status?.configured ? "digite para trocar" : "cole a chave"} onChange={(e) => setValue(e.target.value)} />
      </label>
      <div className="actions">
        <span className="muted small">Chave {saved}. {site && <a href={site} target="_blank" rel="noreferrer">Onde pegar ↗</a>}</span>
        {save.isError && errorText(save.error)}
        {status?.source === "tela" && <button type="button" className="sec" disabled={save.isPending} onClick={() => save.mutate({ [name]: null })}>Remover</button>}
        <button disabled={!value.trim() || save.isPending}>Salvar</button>
      </div>
    </form>
  );
}
