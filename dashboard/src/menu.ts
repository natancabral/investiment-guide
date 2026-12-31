export type Entry = [to: string, label: string];
export type Icon = "home" | "wallet" | "target" | "chart" | "receipt" | "book";

/** Seções da barra lateral; cada uma abre na primeira aba e mostra as outras no topo. */
export interface Section { id: string; label: string; icon: Icon; tabs: Entry[] }

export const SECTIONS: Section[] = [
  { id: "inicio", label: "Início", icon: "home", tabs: [["/", "Resumo"]] },
  { id: "carteira", label: "Carteira", icon: "wallet",
    tabs: [["/carteira", "Posições"], ["/carteira/lancamentos", "Compras e vendas"], ["/carteira/proventos", "Proventos"],
      ["/compras", "Plano × comprado"]] },
  { id: "planejar", label: "Planejar", icon: "target",
    tabs: [["/plano", "Plano de Ação"], ["/ordens", "Ordens"], ["/cripto/recorrente", "Compra recorrente"], ["/avaliar", "Avaliar ações"], ["/renda-fixa", "Renda fixa"],
      ["/instituicoes", "Bancos e corretoras"], ["/projecao", "Projeção"]] },
  { id: "mercado", label: "Mercado", icon: "chart",
    tabs: [["/mercado", "Ações, FIIs e ETFs"], ["/fiis", "Nota de FIIs"], ["/cripto", "Cripto"], ["/noticias", "Notícias"],
      ["/videos", "Vídeos transcritos"]] },
  { id: "imposto", label: "Imposto", icon: "receipt",
    tabs: [["/irpf", "Simplificada × completa"], ["/irpf?aba=regras", "Regras e fontes"], ["/ir", "IR da bolsa"],
      ["/impostos", "Impostos 2027"]] },
  { id: "aprender", label: "Aprender", icon: "book", tabs: [["/habitos", "Dinheiro no dia a dia"], ["/aprender", "Investir"]] },
];

export const SETTINGS: Entry = ["/config", "Ajustes"];

/** Item ativo do menu. O NavLink ignora a query (?aba=), então "/irpf" e "/irpf?aba=regras" acenderiam juntos:
 * vale o item com caminho e query iguais; sem nenhum assim, o item sem query do mesmo caminho. */
export function activeEntry(items: Entry[], pathname: string, search: string): string | null {
  const here = pathname + search;
  if (items.some(([to]) => to === here)) return here;
  return items.find(([to]) => to === pathname)?.[0] ?? null;
}

/** Seção e aba da página atual. Null nas Ajustes e fora do menu. */
export function locate(pathname: string, search: string): { section: Section; tab: string } | null {
  for (const section of SECTIONS) {
    const tab = activeEntry(section.tabs, pathname, search);
    if (tab) return { section, tab };
  }
  return null;
}
