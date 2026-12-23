import { useState } from "react";
import { brl, CLASS_NAMES, num, pct, type Signal } from "../api";
import Avatar from "./Avatar";
import SignalDetail from "./SignalDetail";
import Zone from "./Zone";
import { EvaluateButton } from "./EvaluateModal";

export default function SignalRow({ s, onSelect }: { s: Signal; onSelect?: (symbol: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr onClick={() => { setOpen(!open); onSelect?.(s.symbol); }} style={{ cursor: "pointer" }}>
        <td><div className="asset"><Avatar symbol={s.symbol} /><div><b>{s.symbol}</b><EvaluateButton symbol={s.symbol} /><div className="muted">{CLASS_NAMES[s.asset_class] ?? s.asset_class}</div></div></div></td>
        <td>{s.indicators.close != null ? brl(s.indicators.close, 2) : "—"}</td>
        <td><Zone zone={s.zone} score={s.score} /></td>
        <td>{s.indicators.rsi_value != null ? num(s.indicators.rsi_value, 0) : "—"}</td>
        <td>{s.indicators.dev != null ? pct(s.indicators.dev) : "—"}</td>
        <td>{s.indicators.drawdown_value != null ? pct(s.indicators.drawdown_value) : "—"}</td>
      </tr>
      {open && (
        <tr><td colSpan={6}><SignalDetail s={s} /></td></tr>
      )}
    </>
  );
}
