import { Link } from "react-router-dom";
import Institutions from "../components/Institutions";

export default function Banks() {
  return (
    <>
      <h2>Bancos, corretoras e gestoras</h2>
      <p className="sub">Taxas de corretagem, custódia e administração que cada instituição publica, com o porte no Banco Central. Use para escolher onde abrir conta; o <Link to="/plano">Plano de Ação</Link> cruza esta tabela com os produtos do seu plano.</p>
      <Institutions />
    </>
  );
}
