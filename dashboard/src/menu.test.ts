import { describe, expect, it } from "vitest";
import { activeEntry, crumbs, type Entry } from "./menu";

const IR: Entry[] = [["/irpf", "Simulação"], ["/irpf?aba=regras", "Regras"], ["/ir", "IR da bolsa"]];

describe("activeEntry", () => {
  it("acende só um item quando dois têm o mesmo caminho", () => {
    expect(activeEntry(IR, "/irpf", "?aba=regras")).toBe("/irpf?aba=regras");
    expect(activeEntry(IR, "/irpf", "")).toBe("/irpf");
    expect(activeEntry(IR, "/irpf", "?aba=resultado")).toBe("/irpf");
  });
  it("não confunde /ir com /irpf e devolve null fora do menu", () => {
    expect(activeEntry(IR, "/ir", "")).toBe("/ir");
    expect(activeEntry(IR, "/plano", "")).toBeNull();
  });
});

describe("crumbs", () => {
  it("mostra o menu e a página, respeitando a aba", () => {
    expect(crumbs("/cripto", "")).toEqual(["Mercado", "Cripto"]);
    expect(crumbs("/habitos", "")).toEqual(["Aprender", "Dinheiro no dia a dia"]);
    expect(crumbs("/irpf", "?aba=regras")).toEqual(["IR", "Regras e fontes oficiais"]);
    expect(crumbs("/irpf", "")).toEqual(["IR", "Simplificada x completa e PGBL"]);
  });
  it("põe páginas soltas sob o Início e não mostra nada no Início nem nas Configurações", () => {
    expect(crumbs("/carteira", "")).toEqual(["Início", "Carteira"]);
    expect(crumbs("/", "")).toBeNull();
    expect(crumbs("/config", "?aba=ia")).toBeNull();
  });
});
