import { describe, expect, it } from "vitest";
import { parseCell, toMarkdown, type Block } from "./exportPage";

describe("parseCell", () => {
  it("lê reais, porcentagens e números no formato brasileiro", () => {
    expect(parseCell("R$\u00a01.234,56")).toEqual({ v: 1234.56, style: 3 });
    expect(parseCell("-R$ 5")).toEqual({ v: -5, style: 3 });
    expect(parseCell("12,5%")).toEqual({ v: 0.125, style: 4 });
    expect(parseCell("1.000")).toEqual({ v: 1000, style: 0 });
    expect(parseCell("Tesouro IPCA+ 2035")).toBeNull();
  });
});

describe("toMarkdown", () => {
  it("monta títulos, respostas e tabelas escapando o |", () => {
    const blocks: Block[] = [
      { kind: "title", text: "Plano" },
      { kind: "fields", rows: [["Perfil?", "Moderado"]] },
      { kind: "heading", text: "Divisão" },
      { kind: "table", title: "Divisão", head: ["Onde", "%"], rows: [["A | B", "10%"]] },
      { kind: "p", text: "Atenção", muted: false, strong: true },
    ];
    const md = toMarkdown(blocks);
    expect(md).toContain("# Plano");
    expect(md).toContain("| Perfil? | Moderado |");
    expect(md).toContain("## Divisão");
    expect(md).toContain("| A \\| B | 10% |");
    expect(md).toContain("**Atenção**");
  });
});
