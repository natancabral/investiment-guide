import { useEffect, useRef, useState, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import EvaluateStocks from "./EvaluateStocks";

/** Mesmo formato que o analyzer aceita em /evaluate (planner/evaluate.py, TICKER): PETR4, VALE3, BTLG11. */
const B3 = /^[A-Z][A-Z0-9]{3}\d{1,2}$/;

/** O código da B3 no começo do texto ("BOVA11 (ETF do Ibovespa)" -> "BOVA11"), ou null se não for um. */
export function b3Ticker(text: string | null | undefined): string | null {
  const first = (text ?? "").trim().split(/[\s·(,]/)[0].toUpperCase().replace(/\.SA$/, "").replace(/F$/, "");
  return B3.test(first) ? first : null;
}

export function EvaluateIntro({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <p className="sub">Digite os códigos das ações que você está pensando em comprar. Cada uma passa por critérios fixos de lucro, dividendos e preço. Serve para estudar, não é recomendação. Para montar uma carteira inteira, use o <Link to="/plano" onClick={onNavigate}>Plano de Ação</Link>.</p>
  );
}

function EvaluateModal({ symbol, onClose }: { symbol: string; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  const close = () => ref.current?.close();
  return (
    <dialog ref={ref} className="modal" onClose={onClose} onClick={(e) => { e.stopPropagation(); if (e.target === ref.current) close(); }}>
      <div className="modal-head">
        <div><h3>Avaliar ações</h3><EvaluateIntro onNavigate={close} /></div>
        <button type="button" className="sec" onClick={close} aria-label="Fechar">✕</button>
      </div>
      <EvaluateStocks initial={symbol} />
    </dialog>
  );
}

/** Botão "avaliar" ao lado do código de um ativo: abre a avaliação da ação ali mesmo. Some se não for código da B3. */
export function EvaluateButton({ symbol }: { symbol: string | null | undefined }) {
  const [open, setOpen] = useState(false);
  const ticker = b3Ticker(symbol);
  if (!ticker) return null;
  const click = (e: MouseEvent) => { e.stopPropagation(); setOpen(true); };
  return (
    <>
      {" "}<button type="button" className="link small eval-btn" onClick={click} title={`Avaliar ${ticker} pelos critérios de lucro, dividendos e preço`}>avaliar</button>
      {open && <EvaluateModal symbol={ticker} onClose={() => setOpen(false)} />}
    </>
  );
}
