export default function Zone({ zone, score }: { zone: string; score?: number }) {
  return <span className={`pill ${zone}`}>{zone}{score != null ? ` ${score > 0 ? "+" : ""}${Math.round(score)}` : ""}</span>;
}
