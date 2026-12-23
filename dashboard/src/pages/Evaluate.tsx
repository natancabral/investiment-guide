import { EvaluateIntro } from "../components/EvaluateModal";
import EvaluateStocks from "../components/EvaluateStocks";

export default function Evaluate() {
  return (
    <>
      <h2>Avaliar ações</h2>
      <EvaluateIntro />
      <EvaluateStocks />
    </>
  );
}
