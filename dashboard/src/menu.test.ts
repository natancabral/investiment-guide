import { describe, expect, it } from "vitest";
import { activeEntry, locate, SECTIONS, type Entry } from "./menu";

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

describe("locate", () => {
  it("acha a seção e a aba, respeitando a query", () => {
    expect(locate("/cripto", "")?.section.label).toBe("Mercado");
    expect(locate("/irpf", "?aba=regras")?.tab).toBe("/irpf?aba=regras");
    expect(locate("/cripto/recorrente", "")?.section.id).toBe("planejar");
    expect(locate("/carteira/proventos", "")).toMatchObject({ section: { id: "carteira" }, tab: "/carteira/proventos" });
  });
  it("o Início só vale na raiz e as Ajustes ficam fora das seções", () => {
    expect(locate("/", "")?.section.id).toBe("inicio");
    expect(locate("/carteira", "")?.section.id).toBe("carteira");
    expect(locate("/config", "?aba=ia")).toBeNull();
  });
  it("cada página aparece em uma seção só", () => {
    const all = SECTIONS.flatMap((s) => s.tabs.map(([to]) => to));
    expect(new Set(all).size).toBe(all.length);
  });
});
