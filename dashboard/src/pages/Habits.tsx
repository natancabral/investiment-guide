import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cashOrInstallments } from "../habits";

type Chapter = { title: string; body: ReactNode };

const brl = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });

/** Divide a renda no 50/30/20 e mostra a versão apertada (60/30/10) para quem está começando. */
function BudgetCalc() {
  const [income, setIncome] = useState(3000);
  const split = (a: number, b: number, c: number) => [income * a, income * b, income * c];
  const [need, want, save] = split(0.5, 0.3, 0.2);
  const [needT, wantT, saveT] = split(0.6, 0.3, 0.1);
  return (
    <div className="card">
      <b>Calculadora: para onde vai cada real</b>
      <div className="row"><label className="f">Renda líquida do mês (R$)<input type="number" min={0} step={100} value={income} onChange={(e) => setIncome(+e.target.value)} /></label></div>
      <table>
        <thead><tr><th></th><th>50/30/20</th><th>Orçamento apertado (60/30/10)</th></tr></thead>
        <tbody>
          <tr><td>Essencial (moradia, comida, contas, transporte)</td><td>{brl(need)}</td><td>{brl(needT)}</td></tr>
          <tr><td>Estilo de vida (lazer, delivery, assinaturas)</td><td>{brl(want)}</td><td>{brl(wantT)}</td></tr>
          <tr><td>Futuro (dívidas, reserva, investimentos)</td><td><b>{brl(save)}</b></td><td><b>{brl(saveT)}</b></td></tr>
        </tbody>
      </table>
      <p className="muted small">Se nem 10% sobra, comece com 5% ou com R$ 50. O hábito vale mais que o valor no começo.</p>
    </div>
  );
}

/** Tamanho da reserva e quantos meses leva para chegar nela. */
function ReserveCalc() {
  const [cost, setCost] = useState(2500);
  const [months, setMonths] = useState(6);
  const [monthly, setMonthly] = useState(300);
  const target = cost * months;
  const time = monthly > 0 ? Math.ceil(target / monthly) : Infinity;
  return (
    <div className="card">
      <b>Calculadora: reserva de emergência</b>
      <div className="row">
        <label className="f">Custo de vida mensal (R$)<input type="number" min={0} step={100} value={cost} onChange={(e) => setCost(+e.target.value)} /></label>
        <label className="f">Meses de proteção<select value={months} onChange={(e) => setMonths(+e.target.value)}>
          <option value={3}>3 meses (primeira meta)</option>
          <option value={6}>6 meses (CLT, servidor)</option>
          <option value={12}>12 meses (autônomo, MEI, renda variável)</option>
        </select></label>
        <label className="f">Quanto guarda por mês (R$)<input type="number" min={0} step={50} value={monthly} onChange={(e) => setMonthly(+e.target.value)} /></label>
      </div>
      <p>Sua reserva: <b>{brl(target)}</b>. Guardando {brl(monthly)} por mês, chega lá em <b>{Number.isFinite(time) ? `${time} meses (cerca de ${(time / 12).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} anos)` : "— defina um valor mensal"}</b>, sem contar o rendimento.</p>
      <p className="muted small">Parece muito tempo? Divida em etapas: primeiro 1 mês de custo, depois 3, depois a meta. Cada etapa já protege você.</p>
    </div>
  );
}

/** À vista com desconto ou parcelado sem juros, deixando o dinheiro rendendo. */
function InstallmentCalc() {
  const [price, setPrice] = useState(1200);
  const [discount, setDiscount] = useState(5);
  const [n, setN] = useState(10);
  const [rate, setRate] = useState(10);
  const r = cashOrInstallments({ price, discountPct: discount, installments: n, annualNetRatePct: rate });
  return (
    <div className="card">
      <b>Calculadora: à vista ou parcelado sem juros?</b>
      <div className="row">
        <label className="f">Preço cheio (R$)<input type="number" min={0} step={50} value={price} onChange={(e) => setPrice(+e.target.value)} /></label>
        <label className="f">Desconto à vista (%)<input type="number" min={0} max={90} step={0.5} value={discount} onChange={(e) => setDiscount(+e.target.value)} /></label>
        <label className="f">Parcelas sem juros<input type="number" min={1} max={24} value={n} onChange={(e) => setN(Math.max(1, Math.round(+e.target.value)))} /></label>
        <label className="f">Rendimento líquido ao ano (%)<input type="number" min={0} step={0.5} value={rate} onChange={(e) => setRate(+e.target.value)} /></label>
      </div>
      <p>À vista você paga <b>{brl(r.cash)}</b>. As {n} parcelas de {brl(price / n)}, trazidas a valor de hoje com o dinheiro rendendo, custam <b>{brl(r.installmentsToday)}</b>.</p>
      <p><b className={r.best === "cash" ? "positivo" : "neutro"}>{r.best === "cash" ? "À vista sai mais barato" : "Parcelar sai mais barato"}</b>
        {" "}(diferença de {brl(Math.abs(r.cash - r.installmentsToday))}). Desconto que empata: {r.breakEvenDiscountPct.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%.</p>
      <p className="muted small">Parcelar só ganha se o dinheiro realmente ficar aplicado até cada parcela e se você não usar a "folga" para comprar outra coisa. Na dúvida, à vista.</p>
    </div>
  );
}

type Habit = { id: string; text: string; when: string };

const HABITS: Habit[] = [
  { id: "anotar", text: "Anotar todo gasto do dia (app, planilha ou caderno)", when: "Diário" },
  { id: "24h", text: "Esperar 24 horas antes de comprar algo que não estava planejado", when: "Diário" },
  { id: "marmita", text: "Levar comida de casa ou cozinhar no lugar do delivery", when: "Diário" },
  { id: "agua", text: "Levar garrafa d'água e lanche ao sair", when: "Diário" },
  { id: "revisar-semana", text: "Revisar os gastos da semana (15 minutos, sempre no mesmo dia)", when: "Semanal" },
  { id: "lista", text: "Ir ao mercado com lista e sem fome", when: "Semanal" },
  { id: "pague-se", text: "Pagar-se primeiro: transferir para a reserva no dia do salário", when: "Mensal" },
  { id: "fatura", text: "Pagar a fatura do cartão inteira, nunca o mínimo", when: "Mensal" },
  { id: "assinaturas", text: "Conferir assinaturas e cancelar as que não usou no mês", when: "Mensal" },
  { id: "meta", text: "Atualizar a meta: quanto já tem na reserva e quanto falta", when: "Mensal" },
  { id: "contratos", text: "Pedir desconto em plano de celular, internet, seguro e academia", when: "Semestral" },
  { id: "renda", text: "Revisar a renda: pedir aumento, buscar curso ou renda extra", when: "Anual" },
];

const STORE = "habitos-feitos";

/** Lista de hábitos com marcação salva no navegador. */
function HabitList() {
  const [done, setDone] = useState<Record<string, boolean>>(() => {
    try { return JSON.parse(localStorage.getItem(STORE) ?? "{}"); } catch { return {}; }
  });
  useEffect(() => { localStorage.setItem(STORE, JSON.stringify(done)); }, [done]);
  const count = HABITS.filter((h) => done[h.id]).length;
  return (
    <div className="card">
      <b>Seus hábitos: {count} de {HABITS.length}</b>
      <p className="muted small">Marque os que você já pratica. Fica salvo neste computador. Comece por dois ou três, não por todos.</p>
      <ul className="habit-list">
        {HABITS.map((h) => (
          <li key={h.id}><label>
            <input type="checkbox" checked={!!done[h.id]} onChange={(e) => setDone({ ...done, [h.id]: e.target.checked })} />
            <span className="pill">{h.when}</span> {h.text}
          </label></li>
        ))}
      </ul>
    </div>
  );
}

/** Busca no YouTube (dentro do canal, quando o @ é conhecido): o link sempre leva a vídeos atuais do tema. */
const yt = (channel: { handle?: string; name: string }, topic: string) => channel.handle
  ? `https://www.youtube.com/@${channel.handle}/search?query=${encodeURIComponent(topic)}`
  : `https://www.youtube.com/results?search_query=${encodeURIComponent(`${channel.name} ${topic}`)}`;

const CHANNELS: { handle?: string; name: string; about: string }[] = [
  { handle: "investidorsardinha", name: "Investidor Sardinha (Raul Sena)", about: "Para quem está começando a investir pouco: reserva, renda fixa, ações e ciclo econômico." },
  { name: "Gêmeos Investem", about: "Os irmãos Matheus e Renan, com linguagem jovem: testes práticos com Tesouro, CDB, caixinhas e alertas sobre golpes." },
  { handle: "mepoupe", name: "Me Poupe! (Nathalia Arcuri)", about: "Finanças pessoais do zero: orçamento, dívidas, consumo por impulso." },
  { name: "Primo Pobre", about: "Economia do dia a dia para quem ganha pouco: cortar gastos, mercado, contas da casa." },
];

const TOPICS = ["reserva de emergência", "como sair das dívidas", "orçamento 50 30 20", "renda extra", "à vista ou parcelado", "como começar a investir"];

function Videos() {
  return (<>
    <p>Canais brasileiros com bastante conteúdo para iniciantes. Os links abrem a busca do tema no canal, então você sempre vê os vídeos mais atuais.</p>
    {CHANNELS.map((c) => (
      <div key={c.name} className="card">
        <b>{c.name}</b>
        <p className="muted small">{c.about}</p>
        <div className="row">{TOPICS.map((t) => <a key={t} className="pill" href={yt(c, t)} target="_blank" rel="noreferrer">{t}</a>)}</div>
      </div>
    ))}
    <p className="muted small">Influenciador não é consultor. Muitos vendem cursos e recebem de corretoras. Use os vídeos para aprender conceitos, não para copiar compras. Para acompanhar canais dentro do guia, adicione-os em <Link to="/config">Configurações</Link> e veja os resumos em <Link to="/videos">Vídeos transcritos</Link>.</p>
  </>);
}

const CHAPTERS: Chapter[] = [
  {
    title: "Primeiro: saiba para onde vai o dinheiro",
    body: (<>
      <p>Não dá para economizar o que você não enxerga. Antes de cortar qualquer coisa, passe <b>30 dias anotando tudo</b>: o café, o Pix para o amigo, a taxa do app. Não julgue ainda, só anote.</p>
      <h3>Como fazer</h3>
      <ul>
        <li>Use o que for mais fácil: app do banco com categorias, planilha ou bloco de notas no celular.</li>
        <li>Puxe o extrato e a fatura do cartão dos últimos 3 meses. Ali estão os gastos que você esqueceu.</li>
        <li>Separe em três grupos: <b>essencial</b> (precisa para viver), <b>estilo de vida</b> (escolha sua) e <b>futuro</b> (dívidas e reserva).</li>
      </ul>
      <h3>O que costuma aparecer</h3>
      <p>Quase todo mundo descobre um "vazamento": assinaturas esquecidas, delivery três vezes por semana, tarifas bancárias, compras pequenas que somam centenas de reais no mês. Esse é o primeiro dinheiro a recuperar, e não exige sacrifício.</p>
      <BudgetCalc />
    </>),
  },
  {
    title: "Onde o dinheiro escapa",
    body: (<>
      <p>Economizar não é viver sem prazer. É parar de gastar com o que <b>não importa para você</b> para sobrar para o que importa.</p>
      <h3>Os vilões mais comuns</h3>
      <ul>
        <li><b>Comida fora e delivery:</b> um pedido de R$ 45 três vezes por semana dá cerca de R$ 580 por mês, quase R$ 7 mil por ano. Cozinhar em quantidade no domingo e congelar marmitas resolve boa parte.</li>
        <li><b>Compras por impulso:</b> promoção relâmpago, "frete grátis acima de", vídeo de recomendação. Se não estava na lista, não é urgente.</li>
        <li><b>Assinaturas:</b> streaming, apps, clube de desconto, armazenamento na nuvem. Fique só com as que usou neste mês; dá para alternar (um streaming por vez).</li>
        <li><b>Pequenos extras sem sentido:</b> café comprado todo dia, taxa de conveniência, lanche na rua por falta de planejamento, corrida de app para distância curta.</li>
        <li><b>Tarifas e juros:</b> pacote de banco que você não usa, anuidade do cartão, juros de atraso. Quase sempre dá para zerar.</li>
        <li><b>Status:</b> celular novo todo ano, carro acima da renda, roupa para impressionar. É o gasto mais caro porque costuma vir parcelado.</li>
      </ul>
      <h3>Truques que funcionam</h3>
      <ul>
        <li><b>Regra das 24 horas</b> (ou de 30 dias para compras grandes): quer comprar? Coloque no carrinho e espere. A vontade passa na maioria das vezes.</li>
        <li><b>Converta em horas de trabalho:</b> se você ganha R$ 20 por hora, um tênis de R$ 400 custa 20 horas da sua vida. Vale?</li>
        <li><b>Tire o atrito do lado certo:</b> apague o cartão salvo dos apps de compra, desative notificações de lojas, saia de grupos de promoção.</li>
        <li><b>Defina uma verba de lazer</b> e gaste sem culpa dentro dela. Proibir tudo faz você desistir em duas semanas.</li>
      </ul>
    </>),
  },
  {
    title: "Rotinas que viram disciplina",
    body: (<>
      <p>Disciplina não é força de vontade todo dia. É <b>rotina que roda sozinha</b>. Quanto menos decisões você precisar tomar, menos chances de errar.</p>
      <h3>Automatize</h3>
      <ul>
        <li><b>Pague-se primeiro:</b> agende uma transferência para a conta da reserva no dia em que o salário cai. O que sobra é o que você pode gastar, não o contrário.</li>
        <li>Coloque contas fixas no débito automático, com vencimento logo depois do pagamento.</li>
        <li>Separe o dinheiro em "caixinhas" ou contas: contas do mês, lazer, reserva, objetivos.</li>
      </ul>
      <h3>Comece pequeno</h3>
      <p>Escolha dois ou três hábitos da lista abaixo, pratique por um mês e só depois acrescente outros. Um hábito novo leva semanas para ficar automático.</p>
      <HabitList />
    </>),
  },
  {
    title: "Reserva de emergência",
    body: (<>
      <p>É o dinheiro que separa um imprevisto de uma dívida. Celular quebrado, demissão, dentista: com reserva, vira um problema; sem reserva, vira cartão de crédito a 400% ao ano.</p>
      <h3>Quanto</h3>
      <ul>
        <li><b>6 meses</b> do seu custo de vida se você tem salário fixo (CLT, servidor).</li>
        <li><b>12 meses</b> se é autônomo, MEI, comissionado ou tem renda que varia.</li>
        <li>É custo de vida, não salário. Se você ganha R$ 4 mil e gasta R$ 2.800, a conta é sobre R$ 2.800.</li>
      </ul>
      <h3>Onde deixar</h3>
      <p>Em algo <b>seguro, que rende pelo menos o CDI e que dá para sacar no mesmo dia</b>: Tesouro Selic, CDB com liquidez diária de banco grande ou coberto pelo FGC, ou a "caixinha" do seu banco que rende 100% do CDI. Nada de ações, cripto ou poupança (rende menos). Veja ofertas em <Link to="/renda-fixa">Renda fixa: ofertas</Link>.</p>
      <h3>Regras da reserva</h3>
      <ul>
        <li>Só sai para emergência de verdade. Viagem, Black Friday e presente não são emergência.</li>
        <li>Usou? A prioridade número um passa a ser repor.</li>
        <li>Deixe numa instituição diferente da conta do dia a dia, para não ver o saldo toda hora.</li>
      </ul>
      <ReserveCalc />
    </>),
  },
  {
    title: "Dívidas e renegociação",
    body: (<>
      <p>Investir com dívida cara é encher um balde furado. Nenhum investimento seguro paga 10% ao mês, mas o rotativo do cartão cobra isso. <b>Quitar dívida cara é o melhor retorno que existe.</b></p>
      <h3>Organize</h3>
      <ol>
        <li>Liste todas as dívidas: para quem, saldo, juros ao mês, parcela.</li>
        <li>Pare de criar dívida nova. Se preciso, guarde o cartão na gaveta.</li>
        <li>Ataque primeiro as de <b>juros mais altos</b> (rotativo, cheque especial, empréstimo pessoal), pagando o mínimo nas outras.</li>
        <li>Se motivação é seu problema, comece pela menor dívida (efeito bola de neve): ver uma sumir ajuda a continuar.</li>
      </ol>
      <h3>Como renegociar</h3>
      <ul>
        <li><b>Troque dívida cara por barata:</b> consignado, portabilidade de crédito ou empréstimo com garantia costumam ter juros muito menores que cartão e cheque especial. Só faça se cortar o cartão junto, senão vira duas dívidas.</li>
        <li><b>Peça o CET</b> (Custo Efetivo Total) de qualquer proposta e compare. Desconfie de quem só fala do valor da parcela.</li>
        <li><b>Negocie à vista com desconto:</b> dívidas antigas, em atraso há meses, costumam ter descontos grandes. Junte um valor e faça a proposta.</li>
        <li>Use canais oficiais: <a href="https://www.serasa.com.br/limpa-nome-online/" target="_blank" rel="noreferrer">Serasa Limpa Nome</a>, mutirões do Procon e o <a href="https://www.consumidor.gov.br/" target="_blank" rel="noreferrer">consumidor.gov.br</a>. Consulte o que deve em seu nome no <a href="https://www.bcb.gov.br/cidadaniafinanceira/registrato" target="_blank" rel="noreferrer">Registrato do Banco Central</a>.</li>
        <li>Só aceite uma parcela que caiba no orçamento com folga. Acordo quebrado volta pior.</li>
        <li>Nunca pague "taxa" antecipada para alguém limpar seu nome. É golpe.</li>
      </ul>
    </>),
  },
  {
    title: "À vista ou parcelado?",
    body: (<>
      <p>A regra simples: <b>se não tem o dinheiro para comprar à vista, provavelmente não pode comprar</b>. Parcelar não deixa nada mais barato; só espalha o custo e compromete a renda dos próximos meses.</p>
      <h3>Quando parcelar pode fazer sentido</h3>
      <ul>
        <li>É <b>sem juros</b>, o preço parcelado é igual ao à vista e você <b>tem o dinheiro guardado</b> rendendo enquanto paga.</li>
        <li>É algo necessário (geladeira que quebrou) e a alternativa seria um empréstimo mais caro.</li>
      </ul>
      <h3>Quando não parcelar</h3>
      <ul>
        <li>Tem juros embutidos (o total parcelado é maior que o preço à vista).</li>
        <li>Há bom desconto à vista: 5% ou mais costuma vencer o rendimento das parcelas.</li>
        <li>Já tem outras parcelas correndo. Some todas: se passam de 20–30% da renda, pare.</li>
        <li>É gasto de consumo rápido: comida, viagem, roupa. Você ainda vai estar pagando quando já não lembrar da compra.</li>
      </ul>
      <InstallmentCalc />
    </>),
  },
  {
    title: "Ganhar mais: renda extra",
    body: (<>
      <p>Cortar gastos tem limite; aumentar a renda, não. Depois de arrumar a casa, o maior salto costuma vir daqui.</p>
      <h3>No seu trabalho</h3>
      <ul>
        <li>Pesquise quanto o mercado paga para a sua função e use isso para pedir aumento ou trocar de emprego.</li>
        <li>Invista em você: um curso técnico, uma certificação, inglês ou Excel podem render mais que qualquer aplicação.</li>
      </ul>
      <h3>Fora dele</h3>
      <ul>
        <li><b>Venda o que não usa:</b> roupas, eletrônicos, móveis. Dinheiro parado em casa vira reserva.</li>
        <li><b>Use uma habilidade:</b> aulas particulares, design, edição de vídeo, manutenção, fotografia, cozinhar por encomenda, cuidar de pets.</li>
        <li><b>Trabalhos por demanda:</b> entregas, freelas em plataformas, eventos nos fins de semana.</li>
        <li>Se a renda extra crescer, formalize como MEI: dá CNPJ, nota fiscal e contribuição ao INSS.</li>
      </ul>
      <h3>A regra de ouro</h3>
      <p>Renda extra <b>não é aumento de padrão de vida</b>. Mande pelo menos metade direto para dívidas, reserva ou investimentos. Senão você trabalha mais e continua no mesmo lugar.</p>
      <p className="muted">Desconfie de "renda extra fácil": apostas, pirâmides, "trabalho" de curtir vídeos e qualquer coisa que peça dinheiro para você começar.</p>
    </>),
  },
  {
    title: "Quanto investir e em que ordem",
    body: (<>
      <p>Não existe um número mágico, mas existe uma ordem que protege você.</p>
      <ol>
        <li><b>Dívidas caras zeradas.</b></li>
        <li><b>Reserva de emergência completa.</b></li>
        <li><b>Objetivos de curto prazo</b> (até 2 anos: curso, troca de carro, viagem) em renda fixa com prazo casado.</li>
        <li><b>Longo prazo</b> (aposentadoria, liberdade financeira): aí entram ações, FIIs e ETFs, aos poucos.</li>
      </ol>
      <h3>Que percentual da renda?</h3>
      <ul>
        <li><b>Começando:</b> 5 a 10%. O importante é todo mês, mesmo que pouco.</li>
        <li><b>Meta saudável:</b> 15 a 20% da renda líquida.</li>
        <li><b>Acelerando:</b> 25% ou mais, se a renda permite e você tem um objetivo claro.</li>
        <li>Toda vez que a renda subir, aumente o percentual investido antes de aumentar os gastos.</li>
      </ul>
      <p>Com o tempo, os juros compostos fazem o trabalho pesado: o que conta é <b>constância e prazo</b>, não acertar o melhor investimento. Simule em <Link to="/projecao">Projeção 2046</Link> e, quando estiver pronto para investir, siga para <Link to="/aprender">Para iniciantes</Link>.</p>
    </>),
  },
  {
    title: "Seu plano de 90 dias",
    body: (<>
      <h3>Mês 1: enxergar</h3>
      <ul>
        <li>Anotar todos os gastos.</li>
        <li>Listar dívidas com juros.</li>
        <li>Cancelar assinaturas esquecidas e tarifas desnecessárias.</li>
      </ul>
      <h3>Mês 2: organizar</h3>
      <ul>
        <li>Definir o orçamento (50/30/20 ou o possível).</li>
        <li>Agendar o "pague-se primeiro" no dia do salário.</li>
        <li>Renegociar a dívida mais cara.</li>
        <li>Começar a reserva, mesmo com R$ 50.</li>
      </ul>
      <h3>Mês 3: crescer</h3>
      <ul>
        <li>Revisar contratos (celular, internet, seguro).</li>
        <li>Vender algo parado ou testar uma renda extra.</li>
        <li>Definir um objetivo com valor e prazo.</li>
        <li>Rever o mês: o que funcionou, o que não funcionou?</li>
      </ul>
      <h3>Para o futuro</h3>
      <ul>
        <li>Revisar o orçamento a cada 6 meses ou quando a vida mudar (casamento, filho, emprego novo).</li>
        <li>Ter seguro de saúde e, se alguém depende de você, seguro de vida.</li>
        <li>Conversar sobre dinheiro em casa: metas da família são mais fáceis quando todos sabem delas.</li>
        <li>Começar a pensar na aposentadoria cedo, mesmo com pouco.</li>
      </ul>
      <p>Você vai escorregar em algum mês. Isso é normal. Quem chega lá não é quem nunca erra: é quem volta para o plano no mês seguinte.</p>
    </>),
  },
  { title: "Vídeos para aprender mais", body: <Videos /> },
];

export default function Habits() {
  const [index, setIndex] = useState(0);
  const go = (i: number) => { setIndex(i); window.scrollTo(0, 0); };
  const chapter = CHAPTERS[index];
  return (
    <>
      <h2>Dinheiro no dia a dia</h2>
      <p className="sub">Hábitos, rotinas e decisões antes de investir, em {CHAPTERS.length} capítulos. Conteúdo educativo, não é recomendação financeira.</p>
      <div className="course">
        <nav aria-label="Capítulos">
          {CHAPTERS.map((c, i) => <button key={c.title} type="button" className={i === index ? "on" : "sec"} aria-current={i === index} onClick={() => go(i)}>{i + 1}. {c.title}</button>)}
        </nav>
        <article className="card">
          <h2>{index + 1}. {chapter.title}</h2>
          {chapter.body}
          <div className="row">
            {index > 0 && <button type="button" className="sec" onClick={() => go(index - 1)}>← Anterior</button>}
            {index < CHAPTERS.length - 1 && <button type="button" onClick={() => go(index + 1)}>Próximo capítulo →</button>}
          </div>
        </article>
      </div>
    </>
  );
}
