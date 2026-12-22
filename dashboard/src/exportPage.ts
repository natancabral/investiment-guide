/**
 * Exporta o conteúdo visível de uma tela (títulos, textos, formulário, tabelas e gráficos)
 * para PDF, Excel (.xlsx) ou Markdown. Lê o DOM já renderizado, então o arquivo traz
 * exatamente o que está na tela. Elementos com data-export="skip" e botões ficam de fora.
 * Um gráfico pode trazer seus dados em data-export-data (JSON de ChartData) para virar tabela no Excel e no Markdown.
 */

export interface ChartData { cols: string[]; rows: (string | number)[][] }

export type Block =
  | { kind: "title"; text: string }
  | { kind: "heading"; text: string }
  | { kind: "p"; text: string; muted: boolean; strong?: boolean }
  | { kind: "list"; items: string[] }
  | { kind: "fields"; rows: [string, string][] }
  | { kind: "table"; title: string; head: string[]; rows: string[][] }
  | { kind: "chart"; title: string; svg: SVGSVGElement | null; legend: { text: string; color: string }[]; data: ChartData | null };

const BLOCK_TAGS = new Set(["P", "UL", "OL", "TABLE", "DIV", "H1", "H2", "H3", "H4", "FORM", "SECTION", "LABEL", "DETAILS"]);
const clean = (s: string) => s.replace(/\u00a0|\u202f/g, " ").replace(/[ \t]+/g, " ").replace(/ *\n */g, "\n").replace(/\n{2,}/g, "\n").trim();
const text = (el: Element) => {
  // botões e trechos marcados para ficar de fora não entram no texto (ex.: "Conferir agora")
  if (el.querySelector("button, [data-export=skip]")) {
    const copy = el.cloneNode(true) as HTMLElement;
    copy.querySelectorAll("button, [data-export=skip]").forEach((n) => n.remove());
    return clean(copy.textContent ?? "");
  }
  return clean((el as HTMLElement).innerText ?? el.textContent ?? "");
};
const skip = (el: Element) => el.tagName === "BUTTON" || el.tagName === "SCRIPT" || el.tagName === "STYLE" || (el as HTMLElement).dataset?.export === "skip";

function fieldValue(label: Element): string {
  const sel = label.querySelector("select");
  if (sel) return sel.value === "" ? "—" : clean(sel.selectedOptions[0]?.text ?? sel.value);
  const input = label.querySelector("input");
  if (!input) return "—";
  if (input.type === "checkbox") return input.checked ? "Sim" : "Não";
  if (input.value === "") return input.placeholder && !input.closest(".money") ? `— (${input.placeholder})` : "—";
  return input.closest(".money") ? `R$ ${input.value}` : input.type === "number" && label.textContent?.includes("%") ? `${input.value}%` : input.value;
}

/** Percorre o contêiner e devolve os blocos na ordem da tela. */
export function collect(root: HTMLElement): Block[] {
  const out: Block[] = [];
  let heading = "";
  const walk = (el: Element) => {
    if (skip(el)) return;
    const tag = el.tagName;
    if (tag === "H1" || tag === "H2") { out.push({ kind: "title", text: text(el) }); heading = text(el); return; }
    if (tag === "H3" || tag === "H4") { out.push({ kind: "heading", text: text(el) }); heading = text(el); return; }
    if (tag === "FORM") {
      const rows = [...el.querySelectorAll("label")].map((l) => [clean(l.querySelector("span")?.textContent ?? ""), fieldValue(l)] as [string, string]).filter(([q]) => q);
      if (rows.length) out.push({ kind: "fields", rows });
      return;
    }
    if (tag === "TABLE") {
      const head = [...el.querySelectorAll("thead th")].map(text);
      const rows = [...el.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map(text));
      if (rows.length) out.push({ kind: "table", title: heading, head, rows });
      return;
    }
    if (el.classList.contains("chartbox")) {
      const raw = (el as HTMLElement).dataset.exportData;
      out.push({
        kind: "chart", title: heading, svg: [...el.querySelectorAll<SVGSVGElement>("svg.recharts-surface")].find((s) => !s.closest(".recharts-legend-wrapper")) ?? null,
        legend: [...el.querySelectorAll(".recharts-legend-item")].map((li) => {
          const t = li.querySelector(".recharts-legend-item-text") as HTMLElement | null;
          return { text: clean(t?.textContent ?? ""), color: t ? getComputedStyle(t).color : "#666" };
        }),
        data: raw ? JSON.parse(raw) as ChartData : null,
      });
      return;
    }
    if (tag === "UL" || tag === "OL") {
      const items = [...el.children].filter((c) => c.tagName === "LI").map(text).filter(Boolean);
      if (items.length) out.push({ kind: "list", items });
      return;
    }
    const muted = el.classList.contains("muted") || el.classList.contains("sub");
    const hasBlocks = [...el.children].some((c) => BLOCK_TAGS.has(c.tagName) && !skip(c));
    if (!hasBlocks) {
      const t = text(el);
      if (t) out.push({ kind: "p", text: t, muted });
      return;
    }
    // mistura de texto solto e blocos (ex.: card com <b>, texto e <ul>): agrupa o texto entre os blocos
    let buf = "";
    let onlyBold = true; // o trecho é só um <b> (título do card)
    const flush = () => { const t = clean(buf); if (t) out.push({ kind: "p", text: t, muted, strong: onlyBold || undefined }); buf = ""; onlyBold = true; };
    for (const n of el.childNodes) {
      if (n.nodeType === Node.TEXT_NODE) { buf += n.textContent ?? ""; if (n.textContent?.trim()) onlyBold = false; }
      else if (n instanceof Element && !skip(n)) {
        if (BLOCK_TAGS.has(n.tagName) || n.classList.contains("chartbox")) { flush(); walk(n); }
        else { buf += (n as HTMLElement).innerText ?? n.textContent ?? ""; if (n.tagName !== "B" && n.tagName !== "STRONG") onlyBold = false; }
      }
    }
    flush();
  };
  for (const c of root.children) walk(c);
  return out;
}

const stamp = () => new Date().toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const fileDate = () => new Date().toISOString().slice(0, 10);

function save(blob: Blob, name: string) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}

/* ---------------- Markdown ---------------- */

const mdCell = (s: string | number) => String(s).replace(/\|/g, "\\|").replace(/\n/g, "<br>");
const mdTable = (head: string[], rows: (string | number)[][]) => {
  const width = Math.max(head.length, ...rows.map((r) => r.length));
  const h = Array.from({ length: width }, (_, i) => head[i] ?? "");
  return [`| ${h.map(mdCell).join(" | ")} |`, `|${h.map(() => " --- ").join("|")}|`, ...rows.map((r) => `| ${h.map((_, i) => mdCell(r[i] ?? "")).join(" | ")} |`)].join("\n");
};

export function toMarkdown(blocks: Block[]): string {
  const parts: string[] = [];
  for (const b of blocks) {
    if (b.kind === "title") parts.push(`# ${b.text}`, `_Exportado em ${stamp()}_`);
    else if (b.kind === "heading") parts.push(`## ${b.text}`);
    else if (b.kind === "p") parts.push(b.strong ? `**${b.text}**` : b.muted ? `> ${b.text.replace(/\n/g, "\n> ")}` : b.text);
    else if (b.kind === "list") parts.push(b.items.map((i) => `- ${i.replace(/\n/g, " ")}`).join("\n"));
    else if (b.kind === "fields") parts.push("### Suas respostas", mdTable(["Pergunta", "Resposta"], b.rows));
    else if (b.kind === "table") parts.push(mdTable(b.head, b.rows));
    else if (b.kind === "chart" && b.data) parts.push(`**Dados do gráfico** (${b.legend.map((l) => l.text).join(", ") || b.title})`, mdTable(b.data.cols, b.data.rows));
  }
  return parts.join("\n\n") + "\n";
}

export function exportMarkdown(root: HTMLElement, name: string) {
  save(new Blob([toMarkdown(collect(root))], { type: "text/markdown;charset=utf-8" }), `${name}-${fileDate()}.md`);
}

/* ---------------- Excel (.xlsx sem dependências) ---------------- */

const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
const crc32 = (d: Uint8Array) => { let c = 0xffffffff; for (const b of d) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };

/** Zip sem compressão (método "store"): suficiente para o Excel abrir. */
function zip(files: [string, string][]): Blob {
  const enc = new TextEncoder();
  const chunks: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  const d = new Date();
  const time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
  const date = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
  for (const [path, content] of files) {
    const name = enc.encode(path);
    const data = enc.encode(content);
    const crc = crc32(data);
    const local = new DataView(new ArrayBuffer(30));
    [[0, 0x04034b50, 4], [4, 20, 2], [6, 0x0800, 2], [8, 0, 2], [10, time, 2], [12, date, 2], [14, crc, 4], [18, data.length, 4], [22, data.length, 4], [26, name.length, 2], [28, 0, 2]]
      .forEach(([o, v, s]) => (s === 4 ? local.setUint32(o, v, true) : local.setUint16(o, v, true)));
    const cd = new DataView(new ArrayBuffer(46));
    [[0, 0x02014b50, 4], [4, 20, 2], [6, 20, 2], [8, 0x0800, 2], [10, 0, 2], [12, time, 2], [14, date, 2], [16, crc, 4], [20, data.length, 4], [24, data.length, 4], [28, name.length, 2], [30, 0, 2], [32, 0, 2], [34, 0, 2], [36, 0, 2], [38, 0, 4], [42, offset, 4]]
      .forEach(([o, v, s]) => (s === 4 ? cd.setUint32(o, v, true) : cd.setUint16(o, v, true)));
    chunks.push(new Uint8Array(local.buffer), name, data);
    central.push(new Uint8Array(cd.buffer), name);
    offset += 30 + name.length + data.length;
  }
  const size = central.reduce((s, c) => s + c.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  [[0, 0x06054b50, 4], [4, 0, 2], [6, 0, 2], [8, files.length, 2], [10, files.length, 2], [12, size, 4], [16, offset, 4], [20, 0, 2]]
    .forEach(([o, v, s]) => (s === 4 ? end.setUint32(o, v, true) : end.setUint16(o, v, true)));
  return new Blob([...chunks, ...central, new Uint8Array(end.buffer)] as BlobPart[], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

// estilos (índices de cellXfs em STYLES)
const S = { text: 0, head: 1, wrap: 2, money: 3, percent: 4, title: 5, muted: 6, section: 7, bold: 8 };
const STYLES = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2"><numFmt numFmtId="164" formatCode="&quot;R$&quot; #,##0.00;-&quot;R$&quot; #,##0.00"/><numFmt numFmtId="165" formatCode="0.0%"/></numFmts>
<fonts count="5"><font><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="14"/><name val="Calibri"/></font><font><i/><sz val="9"/><color rgb="FF646C77"/><name val="Calibri"/></font><font><b/><sz val="12"/><color rgb="FF5B2BBD"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFEEF0F4"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="9">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
</cellXfs></styleSheet>`;

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
  // remove caracteres de controle que o XML não aceita
  // eslint-disable-next-line no-control-regex
  .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");

/** "R$ 1.234,56" → número em reais; "12,3%" → 0,123; "1.234" → 1234. Outros textos ficam texto. */
export function parseCell(raw: string | number): { v: number; style: number } | null {
  if (typeof raw === "number") return { v: raw, style: S.text };
  const s = raw.replace(/\u00a0|\u202f/g, " ").trim();
  let m = s.match(/^(-)?\s?R\$\s?(-)?([\d.]+(?:,\d+)?)$/);
  if (m) return { v: (m[1] || m[2] ? -1 : 1) * Number(m[3].replace(/\./g, "").replace(",", ".")), style: S.money };
  m = s.match(/^(-?[\d.]+(?:,\d+)?)\s?%$/);
  if (m) return { v: Number(m[1].replace(/\./g, "").replace(",", ".")) / 100, style: S.percent };
  if (/^-?\d{1,3}(\.\d{3})*(,\d+)?$/.test(s) || /^-?\d+(,\d+)?$/.test(s)) return { v: Number(s.replace(/\./g, "").replace(",", ".")), style: S.text };
  return null;
}

type Row = { cells: { v: string | number; style?: number }[]; height?: number };
const colName = (i: number) => { let s = ""; for (i++; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + ((i - 1) % 26)) + s; return s; };

function sheetXml(rows: Row[], widths: number[]): string {
  const body = rows.map((r, y) => `<row r="${y + 1}"${r.height ? ` ht="${r.height}" customHeight="1"` : ""}>${r.cells.map((c, x) => {
    const ref = `${colName(x)}${y + 1}`;
    if (c.v === "" ) return "";
    const n = c.style === S.head || c.style === S.title || c.style === S.section || c.style === S.muted || c.style === S.bold ? null : parseCell(c.v);
    if (n) return `<c r="${ref}" s="${n.style}"><v>${n.v}</v></c>`;
    const t = String(c.v);
    return `<c r="${ref}" t="inlineStr" s="${c.style ?? (t.length > 40 || t.includes("\n") ? S.wrap : S.text)}"><is><t xml:space="preserve">${esc(t)}</t></is></c>`;
  }).join("")}</row>`).join("");
  const cols = widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"/></sheetViews>${cols ? `<cols>${cols}</cols>` : ""}<sheetData>${body}</sheetData></worksheet>`;
}

const widthsFor = (rows: (string | number)[][], max = 60) => {
  const w: number[] = [];
  rows.forEach((r) => r.forEach((c, i) => { const len = Math.max(...String(c).split("\n").map((l) => l.length)); w[i] = Math.min(max, Math.max(w[i] ?? 8, len + 2)); }));
  return w;
};

export function toXlsx(blocks: Block[]): Blob {
  const sheets: { name: string; xml: string }[] = [];
  const used = new Set<string>();
  const sheetName = (base: string) => {
    let n = (base || "Tabela").replace(/[\\/?*[\]:]/g, "").slice(0, 28).trim() || "Tabela";
    for (let i = 2; used.has(n.toLowerCase()); i++) n = `${n.slice(0, 26)} ${i}`;
    used.add(n.toLowerCase());
    return n;
  };

  // aba 1: tudo, na ordem da tela
  const all: Row[] = [];
  const wide: (string | number)[][] = [];
  const add = (cells: Row["cells"], height?: number) => { all.push({ cells, height }); wide.push(cells.map((c) => (c.style === S.wrap || c.style === S.muted ? "" : c.v))); };
  for (const b of blocks) {
    if (b.kind === "title") { add([{ v: b.text, style: S.title }], 22); add([{ v: `Exportado em ${stamp()}`, style: S.muted }]); }
    else if (b.kind === "heading") { add([]); add([{ v: b.text, style: S.section }], 18); }
    else if (b.kind === "p") add([{ v: b.text, style: b.strong ? S.bold : b.muted ? S.muted : S.wrap }]);
    else if (b.kind === "list") b.items.forEach((i) => add([{ v: `• ${i}`, style: S.wrap }]));
    else if (b.kind === "fields") { add([{ v: "Suas respostas", style: S.section }], 18); add([{ v: "Pergunta", style: S.head }, { v: "Resposta", style: S.head }]); b.rows.forEach(([q, a]) => add([{ v: q, style: S.bold }, { v: a }])); }
    else if (b.kind === "table") { add([...b.head.map((h) => ({ v: h, style: S.head }))]); b.rows.forEach((r) => add(r.map((v) => ({ v })))); add([]); }
    else if (b.kind === "chart" && b.data) { add([{ v: `Dados do gráfico: ${b.title}`, style: S.bold }]); add(b.data.cols.map((h) => ({ v: h, style: S.head }))); b.data.rows.forEach((r) => add(r.map((v) => ({ v })))); add([]); }
  }
  const w = widthsFor(wide, 45);
  w[0] = Math.max(w[0] ?? 0, 40);
  sheets.push({ name: sheetName(blocks.find((b) => b.kind === "title")?.text ?? "Plano"), xml: sheetXml(all, w) });

  // uma aba por tabela, para filtrar e somar
  for (const b of blocks) {
    if (b.kind === "fields") sheets.push({ name: sheetName("Respostas"), xml: sheetXml([{ cells: [{ v: "Pergunta", style: S.head }, { v: "Resposta", style: S.head }] }, ...b.rows.map(([q, a]) => ({ cells: [{ v: q }, { v: a }] }))], widthsFor(b.rows)) });
    if (b.kind === "table") sheets.push({ name: sheetName(b.title), xml: sheetXml([{ cells: b.head.map((v) => ({ v, style: S.head })) }, ...b.rows.map((r) => ({ cells: r.map((v) => ({ v })) }))], widthsFor([b.head, ...b.rows])) });
    if (b.kind === "chart" && b.data) sheets.push({ name: sheetName(`Gráfico ${b.title}`), xml: sheetXml([{ cells: b.data.cols.map((v) => ({ v, style: S.head })) }, ...b.data.rows.map((r) => ({ cells: r.map((v) => ({ v })) }))], widthsFor([b.data.cols, ...b.data.rows])) });
  }

  const files: [string, string][] = [
    ["[Content_Types].xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("")}</Types>`],
    ["_rels/.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ["xl/workbook.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${sheets.map((s, i) => `<sheet name="${esc(s.name)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`],
    ["xl/_rels/workbook.xml.rels", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${sheets.map((_, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("")}<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
    ["xl/styles.xml", STYLES],
    ...sheets.map((s, i) => [`xl/worksheets/sheet${i + 1}.xml`, s.xml] as [string, string]),
  ];
  return zip(files);
}

export function exportXlsx(root: HTMLElement, name: string) {
  save(toXlsx(collect(root)), `${name}-${fileDate()}.xlsx`);
}

/* ---------------- PDF ---------------- */

// As fontes padrão do PDF só têm o alfabeto latino: troca o resto por equivalentes.
const pdfText = (s: string) => s
  .replace(/[\u2192\u27f6]/g, "->").replace(/\u2190/g, "<-").replace(/\u2248/g, "~").replace(/\u2265/g, ">=").replace(/\u2264/g, "<=")
  .replace(/\u2212/g, "-").replace(/[\u2009\u200a\u202f\u00a0]/g, " ")
  .replace(/[^\u0000-\u00ff\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026\u20ac]/g, "");

/** Converte o SVG do Recharts em imagem (JPEG, para o PDF ficar leve), com os estilos calculados embutidos e fundo branco. */
async function svgToPng(svg: SVGSVGElement): Promise<{ data: string; w: number; h: number } | null> {
  const box = svg.getBoundingClientRect();
  if (!box.width || !box.height) return null;
  const clone = svg.cloneNode(true) as SVGSVGElement;
  const src = [svg, ...svg.querySelectorAll("*")];
  const dst = [clone, ...clone.querySelectorAll("*")];
  src.forEach((el, i) => {
    const cs = getComputedStyle(el);
    const t = dst[i] as SVGElement;
    for (const p of ["fill", "stroke", "stroke-width", "stroke-dasharray", "opacity", "fill-opacity", "stroke-opacity", "font-size", "font-family", "font-weight", "text-anchor", "dominant-baseline"]) {
      const v = cs.getPropertyValue(p);
      if (v) t.style.setProperty(p, v);
    }
    if (el.tagName === "text" || el.tagName === "tspan") t.style.setProperty("fill", "#374151");
  });
  clone.setAttribute("width", String(box.width));
  clone.setAttribute("height", String(box.height));
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml;charset=utf-8" }));
  try {
    const img = new Image();
    await new Promise((ok, fail) => { img.onload = ok; img.onerror = fail; img.src = url; });
    const scale = 2.5;
    const canvas = Object.assign(document.createElement("canvas"), { width: box.width * scale, height: box.height * scale });
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, box.width, box.height);
    return { data: canvas.toDataURL("image/jpeg", 0.9), w: box.width, h: box.height };
  } catch {
    return null;
  } finally {
    URL.revokeObjectURL(url);
  }
}

const rgb = (css: string): [number, number, number] => {
  const m = css.match(/\d+(\.\d+)?/g);
  return m && m.length >= 3 ? [+m[0], +m[1], +m[2]] : [100, 100, 100];
};

export async function exportPdf(root: HTMLElement, name: string) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([import("jspdf"), import("jspdf-autotable")]);
  const blocks = collect(root);
  const doc = new jsPDF({ unit: "mm", format: "a4" });
  const W = doc.internal.pageSize.getWidth();
  const H = doc.internal.pageSize.getHeight();
  const M = 12;
  const CW = W - 2 * M;
  const BODY = 7.5; // tamanho único do texto corrido
  const LINE = BODY * 0.3528 * 1.35;
  const INK: [number, number, number] = [36, 41, 47];
  const MUTE: [number, number, number] = [100, 108, 119];
  const ACCENT: [number, number, number] = [91, 43, 189];
  const docTitle = pdfText(blocks.find((b) => b.kind === "title")?.text ?? "Exportação");
  let y = M;
  const need = (h: number) => { if (y + h > H - M - 6) { doc.addPage(); y = M + 4; } };
  const lastY = () => (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY;
  const table = { theme: "grid" as const, margin: { left: M, right: M, top: M + 4, bottom: M + 6 },
    styles: { font: "helvetica", fontSize: 6.5, cellPadding: 1.2, textColor: INK, lineColor: [220, 223, 230] as [number, number, number], lineWidth: 0.15, overflow: "linebreak" as const, valign: "top" as const },
    headStyles: { fillColor: [238, 240, 244] as [number, number, number], textColor: INK, fontStyle: "bold" as const },
  };

  for (const b of blocks) {
    if (b.kind === "title") {
      doc.setFont("helvetica", "bold").setFontSize(16).setTextColor(...ACCENT);
      doc.text(pdfText(b.text), M, y + 5);
      doc.setFont("helvetica", "normal").setFontSize(BODY).setTextColor(...MUTE);
      doc.text(`Exportado em ${stamp()}`, M, y + 10);
      y += 15;
    } else if (b.kind === "heading") {
      need(14);
      y += 3;
      doc.setFillColor(...ACCENT).rect(M, y - 0.5, 0.9, 4.6, "F");
      doc.setFont("helvetica", "bold").setFontSize(10.5).setTextColor(...INK);
      doc.text(pdfText(b.text), M + 2.5, y + 3.2);
      y += 7;
    } else if (b.kind === "p" || b.kind === "list") {
      const items = b.kind === "p" ? [b.text] : b.items.map((i) => `•  ${i}`);
      doc.setFont("helvetica", b.kind === "p" && b.strong ? "bold" : "normal").setFontSize(BODY).setTextColor(...(b.kind === "p" && b.muted ? MUTE : INK));
      for (const it of items) {
        const lines = doc.splitTextToSize(pdfText(it), b.kind === "list" ? CW - 3 : CW) as string[];
        for (const l of lines) { need(LINE); doc.text(l, b.kind === "list" ? M + 3 : M, y + LINE * 0.75); y += LINE; }
        y += 0.6;
      }
      y += 1.2;
    } else if (b.kind === "fields") {
      need(12);
      doc.setFont("helvetica", "bold").setFontSize(10.5).setTextColor(...INK);
      doc.text("Suas respostas", M, y + 3.2);
      autoTable(doc, { ...table, startY: y + 5, head: [["Pergunta", "Resposta"]], body: b.rows.map(([q, a]) => [pdfText(q), pdfText(a)]), columnStyles: { 0: { cellWidth: CW * 0.55, fontStyle: "bold" } } });
      y = lastY() + 4;
    } else if (b.kind === "table") {
      autoTable(doc, { ...table, startY: y, head: [b.head.map(pdfText)], body: b.rows.map((r) => r.map(pdfText)) });
      y = lastY() + 4;
    } else if (b.kind === "chart" && b.svg) {
      const png = await svgToPng(b.svg);
      if (!png) continue;
      // 1 px da tela = 0,2 mm: a letra dos eixos fica perto de 7 pt, como o resto do texto
      const w = Math.min(CW, png.w * 0.2);
      const h = w * (png.h / png.w);
      need(h + 8);
      doc.addImage(png.data, "JPEG", M, y, w, h);
      y += h + 1.5;
      let x = M;
      doc.setFontSize(BODY);
      for (const l of b.legend) {
        const label = pdfText(l.text);
        const lw = doc.getTextWidth(label) + 9;
        if (x + lw > W - M) { x = M; y += LINE + 0.5; }
        doc.setFillColor(...rgb(l.color)).rect(x, y + 0.6, 4, 1.6, "F");
        doc.setTextColor(...INK).text(label, x + 5.5, y + 2.4);
        x += lw;
      }
      y += 6;
    }
  }

  // cabeçalho e rodapé em todas as páginas
  const pages = doc.getNumberOfPages();
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i);
    doc.setFont("helvetica", "normal").setFontSize(6.5).setTextColor(...MUTE);
    if (i > 1) doc.text(docTitle, M, M - 2);
    doc.text("Simulador educacional: não é recomendação de investimento.", M, H - M + 4);
    doc.text(`${i} / ${pages}`, W - M, H - M + 4, { align: "right" });
  }
  doc.save(`${name}-${fileDate()}.pdf`);
}
