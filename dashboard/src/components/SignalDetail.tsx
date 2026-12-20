import { brl, num, pct, type Signal } from "../api";

const signed = (v: number) => `${v > 0 ? "+" : ""}${pct(v)}`;

function Item({ k, v }: { k: string; v: string }) {
  return <div className="kv"><span>{k}</span><b>{v}</b></div>;
}

export default function SignalDetail({ s }: { s: Signal }) {
  const i = s.indicators;
  const f = i.fundamentos ?? {};
  const bt = s.backtest;
  const range: number | null = i.pct_value != null ? i.pct_value * 100 : null;
  return (
    <div className="detail">
      <section>
        <h5>Preço e tendência</h5>
        {i.close != null && <Item k="Último fechamento" v={brl(i.close, 2)} />}
        {i.mm200_value != null && <Item k="Média de 200 dias" v={brl(i.mm200_value, 2)} />}
        {i.dev != null && <Item k="Distância da média" v={signed(i.dev)} />}
        {i.drawdown_value != null && <Item k="Desde a máxima de 12 meses" v={signed(i.drawdown_value)} />}
        {i.rsi_value != null && (
          <Item k="RSI(14)" v={`${num(i.rsi_value, 0)} · ${i.rsi_value < 30 ? "sobrevendido" : i.rsi_value > 70 ? "sobrecomprado" : "neutro"}`} />
        )}
        {range != null && (
          <>
            <Item k="Posição na faixa de 5 anos" v={`${num(range, 0)}%`} />
            <div className="bar"><div style={{ width: `${range}%` }} /></div>
            <div className="ends"><span>mínima</span><span>máxima</span></div>
          </>
        )}
      </section>
      {(f.pl || f.pvp || f.dy_12m) && (
        <section>
          <h5>Fundamentos</h5>
          {f.pl && <Item k="P/L" v={num(f.pl, 1)} />}
          {f.pvp && <Item k="P/VP" v={num(f.pvp)} />}
          {f.dy_12m && <Item k="Dividend yield (12 meses)" v={pct(f.dy_12m)} />}
        </section>
      )}
      {bt && (
        <section>
          <h5>Backtest · {bt.meses} meses</h5>
          <Item k="Custo médio, DCA por zona" v={brl(bt.dca_por_zona.custo_medio, 2)} />
          <Item k="Custo médio, DCA fixo" v={brl(bt.dca_fixo.custo_medio, 2)} />
          <Item k="Valor final ÷ investido, por zona" v={`${num(bt.dca_por_zona.multiplo)}×`} />
          <Item k="Valor final ÷ investido, fixo" v={`${num(bt.dca_fixo.multiplo)}×`} />
          <p>
            O custo médio por zona <b className={bt.melhora_custo_medio >= 0 ? "ok" : "error"}>
              {bt.melhora_custo_medio >= 0 ? "melhorou" : "piorou"} {pct(Math.abs(bt.melhora_custo_medio))}
            </b> frente ao DCA fixo. Passado não garante futuro.
          </p>
        </section>
      )}
      {s.dca_hint && <div className="hint"><b>Regra de DCA:</b> {s.dca_hint.replace("Regra de DCA da plataforma: ", "").replace(/(\d)\.(\d)/, "$1,$2")}</div>}
    </div>
  );
}
