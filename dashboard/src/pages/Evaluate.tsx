import { Link } from "react-router-dom";
import EvaluateStocks from "../components/EvaluateStocks";

export default function Evaluate() {
  return (
    <>
      <h2>Avaliar ações</h2>
      <p className="sub">Digite os códigos das ações que você está pensando em comprar. Cada uma passa por critérios fixos de lucro, dividendos e preço. Serve para estudar, não é recomendação. Para montar uma carteira inteira, use o <Link to="/plano">Plano de Ação</Link>.</p>
      <EvaluateStocks />
    </>
  );
}
