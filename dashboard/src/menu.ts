export type Entry = [to: string, label: string];

/** Menus do topo: rótulo do grupo e as páginas dele. */
export const MENUS: [string, Entry[]][] = [
  ["Aprender", [["/habitos", "Dinheiro no dia a dia"], ["/aprender", "Investir: aula para iniciantes"]]],
  ["Mercado", [["/mercado", "Ações, FIIs e ETFs"], ["/fiis", "Nota de FIIs"], ["/cripto", "Cripto"], ["/noticias", "Notícias e vídeos"], ["/videos", "Vídeos transcritos"]]],
  ["Planejar", [["/plano", "Plano de Ação"], ["/compras", "Compras e alertas"], ["/avaliar", "Avaliar ações"], ["/renda-fixa", "Renda fixa: ofertas"], ["/instituicoes", "Bancos e corretoras"], ["/projecao", "Projeção 2046"]]],
  ["IR", [["/irpf", "Simplificada x completa e PGBL"], ["/irpf?aba=regras", "Regras e fontes oficiais"], ["/ir", "IR da bolsa"], ["/impostos", "Impostos 2027 (investimentos)"]]],
];

/** Páginas soltas no topo (fora dos menus). */
export const TOP: Entry[] = [["/carteira", "Carteira"]];

/** Item ativo do menu. O NavLink ignora a query (?aba=), então "/irpf" e "/irpf?aba=regras" acenderiam juntos:
 * vale o item com caminho e query iguais; sem nenhum assim, o item sem query do mesmo caminho. */
export function activeEntry(items: Entry[], pathname: string, search: string): string | null {
  const here = pathname + search;
  if (items.some(([to]) => to === here)) return here;
  return items.find(([to]) => to === pathname)?.[0] ?? null;
}

/** Caminho da página para o topo: "IR > Regras e fontes oficiais". Null no Início, nas Configurações
 * (que têm o próprio caminho) e fora dos menus. */
export function crumbs(pathname: string, search: string): string[] | null {
  for (const [label, items] of MENUS) {
    const active = activeEntry(items, pathname, search);
    if (active) return [label, items.find(([to]) => to === active)![1]];
  }
  const top = TOP.find(([to]) => to === pathname);
  return top ? ["Início", top[1]] : null;
}
