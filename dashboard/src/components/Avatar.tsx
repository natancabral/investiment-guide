const COLORS = ["#4c1d95", "#6d3bd1", "#0b7fa8", "#0f766e", "#b45309", "#be185d", "#1d4ed8", "#475569"];

export default function Avatar({ symbol }: { symbol: string }) {
  const hash = [...symbol].reduce((a, c) => a + c.charCodeAt(0), 0);
  return <span className="avatar" style={{ background: COLORS[hash % COLORS.length] }} aria-hidden="true">{symbol.slice(0, 2)}</span>;
}
