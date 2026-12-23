import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, post, put } from "../api";
import { useRunning } from "../components/Activity";
import { Section } from "../components/settings";
import { Sk, SkPage, SkTable } from "../components/Skeleton";
import { Busy } from "../components/Download";

const split = (text: string) => text.split(/[\s,;]+/).filter(Boolean);

export default function Email() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["email"] });
  const { data } = useQuery({ queryKey: ["email"], queryFn: () => api<any>("/email") });
  const [statements, setStatements] = useState("");
  const [newsletters, setNewsletters] = useState("");
  const [sendDigest, setSendDigest] = useState(false);
  useEffect(() => {
    if (!data) return;
    setStatements(data.preferences.statement_senders.join("\n"));
    setNewsletters(data.preferences.newsletter_senders.join("\n"));
    setSendDigest(data.preferences.send_digest);
  }, [data]);
  const save = useMutation({ mutationFn: () => put("/email/preferences", { statement_senders: split(statements), newsletter_senders: split(newsletters), send_digest: sendDigest }), onSuccess: refresh });
  const sync = useMutation({ mutationFn: () => post("/run/email"), onSuccess: () => setTimeout(refresh, 8000) });
  const importDoc = useMutation({ mutationFn: (id: number) => post(`/email/documents/${id}/import`), onSuccess: () => { refresh(); qc.invalidateQueries({ queryKey: ["portfolio"] }); } });
  const syncing = useRunning(["email"]).length > 0;
  if (!data) return (
    <SkPage>
      <div className="row"><Sk w={300} h={96} r={9} /><Sk w={300} h={96} r={9} /></div>
      <h3>Anexos encontrados</h3><SkTable head={["Data", "Remetente", "Assunto", "Arquivo", ""]} rows={5} />
    </SkPage>
  );
  return (
    <div className="sections">
      <Section title="Conta" hint="Conecte em Investment Guide > Configuração, no menu do app.">
        {data.accounts.length
          ? <p className="kv-list">{data.accounts.map((a: any) => <span key={a.address}>{a.address}</span>)}</p>
          : <p className="muted">Nenhuma conta conectada.</p>}
      </Section>
      <Section title="Remetentes" hint="Só são lidas mensagens destes remetentes, um endereço ou domínio por linha. Com IA na nuvem, o texto das newsletters vai para esse serviço.">
        <div className="form">
          <label className="f">Notas e extratos<textarea rows={4} value={statements} onChange={(e) => setStatements(e.target.value)} /></label>
          <label className="f">Newsletters<textarea rows={4} value={newsletters} onChange={(e) => setNewsletters(e.target.value)} /></label>
        </div>
      </Section>
      <Section title="Resumo e busca">
        <label className="check"><input type="checkbox" checked={sendDigest} onChange={(e) => setSendDigest(e.target.checked)} /> Enviar o resumo diário para o meu e-mail</label>
        <div className="row">
          <button onClick={() => save.mutate()} disabled={save.isPending}>Salvar</button>
          <button className="sec" onClick={() => sync.mutate()} disabled={sync.isPending || syncing || !data.accounts.length}>{syncing ? <><span className="spin" aria-hidden="true" /> Buscando…</> : "Buscar e-mails agora"}</button>
        </div>
      </Section>
      <Section title="Anexos encontrados" hint="Anexos dos remetentes acima. Os que não são PDF podem ser importados na carteira." wide>
      {importDoc.isError && <p className="err">{(importDoc.error as Error).message}</p>}
      {data.documents.length === 0 ? <p className="muted">Nenhum anexo ainda.</p> : (
        <table><thead><tr><th>Data</th><th>Remetente</th><th>Assunto</th><th>Arquivo</th><th></th></tr></thead>
          <tbody>{data.documents.map((d: any) => <tr key={d.id}><td>{d.received_at && new Date(d.received_at).toLocaleDateString("pt-BR")}</td><td>{d.sender}</td><td>{d.subject}</td><td>{d.filename}</td>
            <td>{d.filename.toLowerCase().endsWith(".pdf") ? <span className="muted">PDF guardado</span> : <button className={d.imported_at ? "sec" : undefined} onClick={() => importDoc.mutate(d.id)} disabled={importDoc.isPending}>{importDoc.isPending && importDoc.variables === d.id ? <Busy>Importando…</Busy> : d.imported_at ? "Importar de novo" : "Importar na carteira"}</button>}</td></tr>)}</tbody></table>
      )}
      </Section>
    </div>
  );
}
