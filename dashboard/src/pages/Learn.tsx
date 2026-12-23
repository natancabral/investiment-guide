import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { INCOME_TABLE } from "../income";

type Chapter = { title: string; body: ReactNode };

const IR_BRACKETS = [
  { label: "até 180 dias", rate: 0.225 },
  { label: "181 a 360 dias", rate: 0.2 },
  { label: "361 a 720 dias", rate: 0.175 },
  { label: "acima de 720 dias", rate: 0.15 },
];

/** IR na fonte de LCI/LCA emitidas a partir de 2027 (Lei 15.588/2026, art. 36). */
const LCI_LCA_RATE_2027 = 0.05;

/** Converte a taxa de uma LCI/LCA (% do CDI) no CDB equivalente para a faixa de IR escolhida. */
function GrossUpCalc() {
  const [exempt, setExempt] = useState(87);
  const [bracket, setBracket] = useState(3);
  const [from2027, setFrom2027] = useState(false);
  const rate = IR_BRACKETS[bracket].rate;
  const net = from2027 ? exempt * (1 - LCI_LCA_RATE_2027) : exempt;
  const equivalent = net / (1 - rate);
  return (
    <div className="card">
      <b>Calculadora: LCI/LCA → CDB equivalente</b>
      <div className="row">
        <label className="f">LCI/LCA (% do CDI)<input type="number" min={0} step={0.25} value={exempt} onChange={(e) => setExempt(+e.target.value)} /></label>
        <label className="f">Prazo até o resgate<select value={bracket} onChange={(e) => setBracket(+e.target.value)}>
          {IR_BRACKETS.map((b, i) => <option key={b.label} value={i}>{b.label} (IR {String(b.rate * 100).replace(".", ",")}%)</option>)}
        </select></label>
        <label className="f">Emissão da LCI/LCA<select value={from2027 ? "2027" : "2026"} onChange={(e) => setFrom2027(e.target.value === "2027")}>
          <option value="2026">até 31/12/2026 (isenta)</option>
          <option value="2027">a partir de 2027 (IR de 5%)</option>
        </select></label>
      </div>
      <p>Um CDB precisaria pagar <b>{equivalent.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}% do CDI</b> para render o mesmo que essa LCI/LCA.</p>
    </div>
  );
}

const CHAPTERS: Chapter[] = [
  {
    title: "Antes de investir um real",
    body: (<>
      <p>A primeira decisão não é qual ação comprar. É saber se você já pode correr risco. Investimento em bolsa serve para o dinheiro que <b>sobra</b> e que você não vai precisar por anos. Aluguel, comida, escola e remédio não vão para a bolsa.</p>
      <h3>A ordem que protege você</h3>
      <ol>
        <li><b>Saia das dívidas caras.</b> Rotativo do cartão e cheque especial cobram juros que nenhum investimento honesto paga de volta. Quitar essa dívida é o melhor retorno que existe.</li>
        <li><b>Monte a reserva de emergência.</b> Um valor que cubra de 6 a 12 meses do seu custo de vida, em algo seguro e que dá para sacar rápido, como Tesouro Selic ou CDB com liquidez diária de banco coberto pelo FGC. Autônomos e quem tem renda instável precisam do topo da faixa ou mais.</li>
        <li><b>Proteja o que não pode perder.</b> Plano de saúde e, se alguém depende da sua renda, um seguro de vida.</li>
        <li><b>Só então pense em risco</b>, e aos poucos.</li>
      </ol>
      <h3>Se não pode se arriscar, não se arrisque</h3>
      <p>Isso não é covardia. É matemática. Quem precisa do dinheiro em 8 meses e investe em ações pode ser obrigado a vender justamente no pior momento, e aí a queda deixa de ser temporária e vira perda de verdade. Pergunte antes: <i>se esse valor cair 40% e ficar assim por três anos, minha vida muda?</i> Se a resposta for sim, o valor é alto demais.</p>
      <p>Ainda organizando o orçamento, as dívidas ou a reserva? Comece por <Link to="/habitos">Dinheiro no dia a dia</Link>.</p>
      <p>Também não existe obrigação de investir em bolsa. Uma vida financeira organizada só com renda fixa é melhor que uma carteira de ações que tira o seu sono.</p>
    </>),
  },
  {
    title: "Como funciona a bolsa",
    body: (<>
      <p>A bolsa é um mercado organizado onde se compram e vendem pedaços de empresas e de fundos. No Brasil ela se chama <b>B3</b>. Você não negocia direto com ela: abre conta em uma corretora ou banco, envia a ordem, e a B3 registra que o ativo é seu, no seu CPF.</p>
      <h3>De onde vem o preço</h3>
      <p>De um encontro entre quem quer comprar e quem quer vender. Se muita gente quer comprar e poucos querem vender, o preço sobe. O preço de hoje reflete o que o conjunto das pessoas <b>espera</b> para o futuro: lucros, juros, câmbio, política, medo e euforia. Por isso uma empresa pode divulgar lucro recorde e cair, porque o mercado esperava ainda mais.</p>
      <h3>Duas formas de ganhar</h3>
      <ul>
        <li><b>Proventos:</b> a empresa ou o fundo distribui parte do resultado (dividendos, juros sobre capital próprio, rendimentos).</li>
        <li><b>Valorização:</b> você vende por mais do que pagou. Só existe de fato quando vende.</li>
      </ul>
      <h3>Ibovespa</h3>
      <p>É um índice com as ações mais negociadas da bolsa brasileira, um termômetro do mercado. "A bolsa caiu 2%" quer dizer que o índice caiu, não que todas as ações caíram.</p>
      <h3>Curto prazo é ruído</h3>
      <p>Em um dia, o preço pode se mover por qualquer motivo. Em dez anos, o que mais pesa é se a empresa cresceu e deu lucro, e quanto você pagou por ela.</p>
    </>),
  },
  {
    title: "Ações: ser sócio de uma empresa",
    body: (<>
      <p>Uma ação é uma fração de uma empresa. Comprou, virou sócio: participa dos lucros e também dos problemas. Não há garantia, nem FGC, nem data para o dinheiro voltar.</p>
      <h3>Lendo o código</h3>
      <p>Em PETR4, as letras identificam a empresa e o número o tipo. Em geral, <b>3</b> é ação ordinária (dá voto) e <b>4</b> é preferencial (prioridade nos proventos). <b>11</b> aparece em units, fundos imobiliários e ETFs, então olhe o que é antes de comprar.</p>
      <h3>O que olhar antes</h3>
      <ul>
        <li><b>O negócio:</b> você consegue explicar em duas frases como a empresa ganha dinheiro?</li>
        <li><b>Lucro ao longo dos anos</b>, e não só o do último trimestre.</li>
        <li><b>Dívida:</b> com juros altos, empresa muito endividada sofre.</li>
        <li><b>P/L</b> (preço sobre lucro) e <b>P/VP</b> (preço sobre patrimônio): ajudam a comparar, mas número baixo pode ser desconto ou sinal de problema.</li>
        <li><b>Dividend yield:</b> proventos dos últimos 12 meses sobre o preço. Um valor altíssimo pode vir de um ganho que não se repete ou de um preço que despencou.</li>
      </ul>
      <h3>O pior caso existe</h3>
      <p>Empresas grandes e famosas já quebraram ou perderam quase todo o valor. Em 2023, uma grande varejista brasileira revelou um rombo contábil e a ação caiu mais de 70% em um único dia. Conhecer a marca não é conhecer a empresa. Por isso, não concentre.</p>
    </>),
  },
  {
    title: "Fundos imobiliários (FIIs)",
    body: (<>
      <p>Um FII junta o dinheiro de muitas pessoas para investir em imóveis ou em dívidas do setor imobiliário. Você compra cotas na bolsa e recebe rendimentos, em geral todo mês.</p>
      <h3>Os principais tipos</h3>
      <ul>
        <li><b>Tijolo:</b> donos de imóveis (galpões, lajes, shoppings). Vivem de aluguel.</li>
        <li><b>Papel:</b> investem em títulos como CRI. Vivem de juros e inflação, e carregam risco de calote.</li>
        <li><b>Híbridos e fundos de fundos:</b> misturam as duas coisas ou compram cotas de outros FIIs.</li>
      </ul>
      <h3>O que olhar</h3>
      <ul>
        <li><b>Vacância:</b> imóvel vazio não paga aluguel.</li>
        <li><b>Concentração:</b> um prédio só ou um inquilino só é frágil.</li>
        <li><b>P/VP:</b> preço da cota comparado ao valor patrimonial.</li>
        <li><b>Liquidez:</b> dá para vender sem derrubar o preço?</li>
        <li><b>Gestão e taxas.</b></li>
      </ul>
      <h3>Rendimento mensal não é renda fixa</h3>
      <p>O valor do rendimento muda, e a cota sobe e desce. Quando os juros sobem, é comum FIIs caírem, porque a renda fixa passa a competir pagando mais com menos risco. Se o rendimento parece bom demais, descubra de onde ele vem.</p>
      <p className="muted">Há uma nota comparativa na tela <Link to="/fiis">Nota de FIIs</Link>. Ela organiza dados, não decide por você.</p>
    </>),
  },
  {
    title: "Renda fixa e ETFs",
    body: (<>
      <h3>Renda fixa: você empresta dinheiro</h3>
      <ul>
        <li><b>Tesouro Selic:</b> empréstimo ao governo que acompanha a taxa básica. Oscila pouco; é o usual para reserva.</li>
        <li><b>Tesouro IPCA+:</b> paga inflação mais uma taxa. Protege o poder de compra <b>se levado até o vencimento</b>. Antes disso o preço pode cair bastante.</li>
        <li><b>Prefixado:</b> a taxa é travada na compra. Ótimo se os juros caem, ruim se a inflação dispara.</li>
        <li><b>CDB, LCI, LCA:</b> empréstimos a bancos. O FGC cobre até R$ 250 mil por CPF e por instituição, com teto de R$ 1 milhão a cada 4 anos. Taxa muito acima do mercado costuma significar banco mais arriscado.</li>
      </ul>
      <h3>ETFs: uma cesta em uma compra</h3>
      <p>Um ETF é um fundo negociado em bolsa que segue um índice. Com uma cota você tem dezenas ou centenas de empresas, no Brasil ou fora, pagando uma taxa anual. Para quem está começando e não quer estudar empresa por empresa, é uma forma simples de diversificar. Ele também cai quando o mercado cai.</p>
    </>),
  },
  {
    title: "Lendo uma oferta de renda fixa",
    body: (<>
      <p>Nos apps de banco e corretora, cada título aparece como uma linha curta: <i>"CDB · 102,25% do CDI · 27/12/2029 · mínimo R$ 500"</i>. Este capítulo ensina a ler cada pedaço dessa linha e a comparar ofertas diferentes na mesma régua.</p>
      <h3>1. Como o título rende: pós, pré ou inflação</h3>
      <ul>
        <li><b>Pós-fixado</b> ("% do CDI" ou "CDI + x%"): você só sabe quanto ganhou no fim, porque o rendimento acompanha o CDI, que anda quase colado na Selic. 100% do CDI rende o CDI inteiro; 103% rende um pouco mais. "CDI + 0,55%" soma 0,55 ponto ao ano por cima do CDI. Se os juros sobem, você ganha mais; se caem, ganha menos.</li>
        <li><b>Prefixado</b> ("13,6% a.a."): a taxa fica travada no dia da compra. Você sabe hoje quanto terá no vencimento. Ganha do pós-fixado se o CDI médio do período ficar <b>abaixo</b> da taxa travada e perde se ficar acima.</li>
        <li><b>Híbrido ou inflação</b> ("IPCA + 7,95%"): paga a inflação do período mais uma taxa fixa. Protege o poder de compra: o ganho real (acima da inflação) já fica garantido na compra.</li>
      </ul>
      <p>"Pós-fixado" às vezes aparece só como "fixado" ou "flutuante" nas conversas, mas o termo correto é pós-fixado.</p>
      <h3>2. Imposto: tributado ou isento de IR</h3>
      <p><b>CDB, LF, Tesouro e debêntures comuns</b> pagam IR sobre o rendimento, descontado no resgate. A alíquota cai com o tempo que o dinheiro fica aplicado:</p>
      <table><thead><tr><th>Tempo aplicado</th><th>IR sobre o rendimento</th></tr></thead>
        <tbody><tr><td>até 180 dias</td><td>22,5%</td></tr><tr><td>181 a 360 dias</td><td>20%</td></tr><tr><td>361 a 720 dias</td><td>17,5%</td></tr><tr><td>acima de 720 dias</td><td>15%</td></tr></tbody></table>
      <p><b>LCI e LCA</b> (letras de crédito imobiliário e do agronegócio), CRI e CRA emitidos e integralizados <b>até 31/12/2026</b> são <b>isentos de IR</b> para pessoa física até o vencimento, inclusive se comprados depois de outra pessoa: o que aparece na tela é o que você leva. Por isso elas oferecem taxas "menores", como 87% do CDI, e mesmo assim podem render mais que um CDB de 100%.</p>
      <p><b>A partir de 2027 isso muda</b> (Lei 15.588/2026): LCI, LCA, CRI, CRA e LIG emitidos desde 01/01/2027 pagam <b>5% de IR</b> sobre o rendimento, retidos na fonte, em qualquer prazo. Ainda é bem menos que os 15% a 22,5% do CDB, então a vantagem diminui, mas não some. Debêntures incentivadas, LCD e poupança continuam isentas.</p>
      <p>Atenção à "renovação" no vencimento: se o banco aplicar seu dinheiro numa LCI/LCA nova em 2027, ela já é uma emissão nova e paga os 5%.</p>
      <h3>3. Comparando isento com tributado</h3>
      <p>Para pôr os dois na mesma régua, transforme a taxa isenta no CDB equivalente:</p>
      <p><b>taxa equivalente em CDB = taxa líquida ÷ (1 − alíquota de IR do CDB no prazo)</b></p>
      <p>A taxa líquida é a própria taxa, se a LCI/LCA for isenta (emitida até 2026), ou a taxa × 0,95, se for emitida a partir de 2027.</p>
      <ul>
        <li>LCA de 89% do CDI por mais de 2 anos (IR do CDB seria 15%): 89 ÷ 0,85 ≈ <b>104,7% do CDI</b>.</li>
        <li>LCA de 86% do CDI por 9 meses (IR do CDB seria 20%): 86 ÷ 0,80 ≈ <b>107,5% do CDI</b>.</li>
        <li>O caminho inverso também vale: um CDB de 105,5% do CDI por mais de 2 anos deixa líquido 105,5 × 0,85 ≈ <b>89,7% do CDI</b>, mais que uma LCA de 87%.</li>
        <li>A mesma LCA de 89% por mais de 2 anos, emitida em 2027: 89 × 0,95 ÷ 0,85 ≈ <b>99,5% do CDI</b>. Os 5% derrubam cerca de 5 pontos do equivalente.</li>
      </ul>
      <p className="muted">Os apps costumam mostrar o "equivalente em CDB" já calculado, às vezes com outro método (curva de juros projetada, prazo contado de outro jeito), então os números podem diferir um pouco desta conta simples.</p>
      <GrossUpCalc />
      <h3>4. Prefixado contra pós-fixado: a taxa de empate</h3>
      <p>Divida a taxa prefixada pelo percentual do CDI da alternativa. Um prefixado de 14,4% a.a. contra um CDB de 105,5% do CDI empata quando o CDI médio do período for 14,4 ÷ 1,055 ≈ <b>13,65% ao ano</b>. Se você acha que o CDI vai ficar em média abaixo disso até o vencimento, o prefixado ganha; acima, perde. Ninguém sabe ao certo, e é por isso que prefixado é uma aposta sobre os juros.</p>
      <h3>5. Liquidez, carência e vencimento</h3>
      <ul>
        <li><b>Liquidez diária:</b> pode resgatar em qualquer dia útil, recebendo o que rendeu até ali. É o tipo de título que serve para reserva de emergência.</li>
        <li><b>"Após 30 / 60 / 120 dias"</b> (carência): a liquidez diária só começa depois desse prazo. Antes disso o dinheiro fica preso.</li>
        <li><b>Sem liquidez diária:</b> o dinheiro só volta no vencimento. Em troca, a taxa costuma ser maior. Se precisar antes, talvez não consiga vender, ou venda com desconto.</li>
        <li><b>LCI e LCA</b> têm prazo mínimo obrigatório de alguns meses antes de qualquer resgate.</li>
        <li>Prefixados e IPCA+ vendidos antes do vencimento passam pela <b>marcação a mercado</b>: se os juros subiram desde a compra, o preço de venda cai e você pode resgatar menos do que aplicou.</li>
      </ul>
      <h3>6. Quem garante: FGC</h3>
      <ul>
        <li><b>CDB, LCI e LCA</b> têm cobertura do FGC: até R$ 250 mil por CPF e por instituição emissora, com teto de R$ 1 milhão a cada 4 anos. O que conta é o banco <b>que emitiu</b> o título, não a corretora onde você comprou.</li>
        <li><b>LF (Letra Financeira), CRI, CRA e debêntures não têm FGC.</b> Se o emissor quebrar, você entra na fila de credores. Por isso a LF paga mais e exige mínimo alto (em geral R$ 50 mil) e prazo de anos.</li>
        <li>Banco menor costuma pagar taxa maior porque precisa atrair dinheiro e tem mais risco. Dentro do limite do FGC isso é aceitável para muita gente; acima dele, o risco é seu.</li>
      </ul>
      <h3>Checklist antes de escolher</h3>
      <ol>
        <li>Quando vou precisar desse dinheiro? Escolha um vencimento que não passe dessa data, ou use liquidez diária.</li>
        <li>Coloque tudo na mesma régua: converta isentos para equivalente em CDB (ou o contrário) com a alíquota do <b>seu</b> prazo.</li>
        <li>Prefixado ou IPCA+? Calcule a taxa de empate e pense se aceita esse risco.</li>
        <li>Somando o que já tem no mesmo emissor, continua dentro do limite do FGC?</li>
        <li>Não existe "o melhor título". Existe o que encaixa no seu prazo, na sua necessidade de liquidez e no risco que você aceita.</li>
      </ol>
      <p className="muted">Regras para pessoa física, conferidas em 21/12/2026. Mudam com frequência: confirme antes de investir. Veja também <Link to="/impostos">Impostos</Link>.</p>
    </>),
  },
  {
    title: "Rendimentos: receber e reinvestir",
    body: (<>
      <p>Alguns investimentos pagam rendimentos em dinheiro, que cai na conta da corretora. Outros guardam o rendimento dentro do próprio ativo e só entregam no resgate. Os dois crescem com juros compostos. A diferença é quem reinveste: <b>você</b> ou o <b>próprio ativo</b>.</p>
      <table><thead><tr><th>Investimento</th><th>Paga?</th><th>Quando</th><th>Imposto sobre o rendimento</th></tr></thead>
        <tbody>{INCOME_TABLE.map((r) => (
          <tr key={r.what}><td><b>{r.what}</b><div className="muted">{r.example}</div></td>
            <td><span className={`pill ${r.pays ? "positivo" : "neutro"}`}>{r.pays ? "paga" : "reinveste sozinho"}</span></td>
            <td>{r.frequency}</td><td className="muted">{r.tax}</td></tr>
        ))}</tbody></table>
      <h3>Reinvestir é com você</h3>
      <p>O rendimento não volta sozinho para o investimento. Se ficar parado na conta, deixa de render. Some o que recebeu ao aporte do mês e siga a divisão da sua carteira: muitas vezes faz mais sentido colocar o dinheiro na classe que ficou abaixo do alvo do que comprar mais do mesmo ativo.</p>
      <h3>Pagar todo mês não é melhor por si só</h3>
      <ul>
        <li>Quando o rendimento tem IR (JCP, Tesouro com juros semestrais, debêntures comuns), o imposto sai a cada pagamento e menos dinheiro continua rendendo.</li>
        <li>Se você ainda não precisa da renda, um título que reinveste sozinho (Tesouro IPCA+ sem cupom, Tesouro Selic) só paga IR no resgate. Por isso o <Link to="/plano">Plano de Ação</Link> sugere títulos sem juros semestrais.</li>
        <li>Rendimento alto pode vir junto com queda no preço da cota ou da ação. Olhe o retorno total, não só o que cai na conta.</li>
      </ul>
      <p className="muted">Regras para pessoa física, conferidas em 21/12/2026. Elas mudam: confirme antes de investir. Na tela Plano de Ação, a coluna "Rendimento" mostra se cada sugestão de compra paga ou reinveste sozinha.</p>
    </>),
  },
  {
    title: "Risco: o que pode dar errado",
    body: (<>
      <p>Risco não é só oscilação. É a chance de não ter o dinheiro quando você precisa dele.</p>
      <ul>
        <li><b>De mercado:</b> tudo cai junto.</li>
        <li><b>De empresa ou crédito:</b> aquele negócio específico vai mal ou não paga.</li>
        <li><b>De liquidez:</b> não há comprador na hora, ou só com desconto.</li>
        <li><b>De inflação:</b> o dinheiro parado perde poder de compra. Com 5% ao ano, R$ 100 mil valem em dez anos o que hoje valem cerca de R$ 61 mil.</li>
        <li><b>De comportamento:</b> você mesmo, vendendo no pânico e comprando na euforia.</li>
      </ul>
      <h3>A conta que abre os olhos</h3>
      <table><thead><tr><th>Se cair</th><th>Precisa subir para empatar</th></tr></thead>
        <tbody><tr><td>10%</td><td>11%</td></tr><tr><td>20%</td><td>25%</td></tr><tr><td>50%</td><td>100%</td></tr><tr><td>80%</td><td>400%</td></tr></tbody></table>
      <p>Perder muito é muito mais difícil de consertar do que deixar de ganhar um pouco.</p>
      <h3>Alavancagem, opções e day trade</h3>
      <p>Operar com dinheiro emprestado, vender opções ou fazer day trade pode gerar perda maior que o valor investido. Estudos brasileiros com quem persistiu no day trade mostraram que a grande maioria perdeu dinheiro. Se você está começando, fique fora.</p>
    </>),
  },
  {
    title: "Cabeça fria: controle emocional",
    body: (<>
      <p>Em uma queda forte, o corpo reage como se fosse perigo físico. A vontade de "fazer alguma coisa" é enorme, e quase sempre a coisa errada.</p>
      <h3>Armadilhas comuns</h3>
      <ul>
        <li><b>Pânico:</b> vender no fundo para "parar de perder".</li>
        <li><b>FOMO</b> (medo de ficar de fora): comprar porque todo mundo está ganhando.</li>
        <li><b>Ancoragem:</b> "só vendo quando voltar ao preço que paguei". O mercado não sabe quanto você pagou. Pergunte: eu compraria isso hoje?</li>
        <li><b>Excesso de confiança:</b> confundir um ano de alta com talento.</li>
        <li><b>Efeito manada:</b> decidir pelo vídeo, grupo ou influenciador.</li>
      </ul>
      <h3>Como não ficar nervoso</h3>
      <ul>
        <li>Escreva suas regras com a cabeça calma: quanto vai em cada classe, quando vai rebalancear, o que faria você vender.</li>
        <li>Olhe a carteira com menos frequência. Conferir todo dia só aumenta a ansiedade.</li>
        <li>Antes de vender em uma queda, espere 48 horas e releia o motivo pelo qual comprou.</li>
        <li>Se não consegue dormir, o problema é o tamanho da aposta. Ajuste o risco, não a coragem.</li>
      </ul>
    </>),
  },
  {
    title: "A carteira: como funciona",
    body: (<>
      <p>Carteira é o conjunto de tudo que você tem investido. O que mais define o resultado e o susto não é a ação da moda, é a <b>divisão entre classes</b>: quanto em segurança, quanto em renda fixa longa, ações, FIIs, exterior e outros.</p>
      <h3>Diversificar</h3>
      <p>Ter coisas que não sofrem todas ao mesmo tempo. Dez bancos não é diversificação. E quarenta ativos que você não acompanha também não ajuda.</p>
      <h3>Exemplo de raciocínio (não é recomendação)</h3>
      <ul>
        <li>Quem vai usar o dinheiro em 1 a 2 anos: praticamente tudo em renda fixa segura.</li>
        <li>Quem tem 5 a 10 anos e tolera alguma oscilação: a maior parte em renda fixa e uma fatia em renda variável.</li>
        <li>Quem tem 20 anos, reserva pronta e sangue-frio: pode ter uma fatia maior em renda variável.</li>
      </ul>
      <h3>Rebalancear</h3>
      <p>Se você definiu 20% em ações e uma alta levou para 30%, o risco aumentou sem você decidir. Rebalancear é voltar ao plano, de preferência direcionando os novos aportes para o que ficou para trás, o que evita vendas e impostos.</p>
      <p className="muted">Na tela <Link to="/carteira">Carteira</Link> você importa sua posição e compara com o alvo. O alvo que vem no app é só um exemplo: troque pelo seu.</p>
    </>),
  },
  {
    title: "Longo prazo e juros compostos",
    body: (<>
      <p>Rendimento que gera rendimento. No começo parece que nada acontece; o efeito grande vem no fim.</p>
      <h3>R$ 500 por mês, com 5% ao ano acima da inflação</h3>
      <table><thead><tr><th>Tempo</th><th>Você colocou</th><th>Teria aproximadamente</th></tr></thead>
        <tbody><tr><td>10 anos</td><td>R$ 60 mil</td><td>R$ 77 mil</td></tr><tr><td>20 anos</td><td>R$ 120 mil</td><td>R$ 203 mil</td></tr><tr><td>30 anos</td><td>R$ 180 mil</td><td>R$ 408 mil</td></tr></tbody></table>
      <p>É uma conta ilustrativa, sem impostos nem taxas. Nenhum investimento garante 5% acima da inflação todo ano, e o caminho real tem quedas.</p>
      <h3>O que isso ensina</h3>
      <ul>
        <li>Começar cedo vale mais que começar grande.</li>
        <li>Constância vence a tentativa de acertar o melhor dia.</li>
        <li>Longo prazo não conserta um ativo ruim. Uma empresa que só piora não melhora porque você esperou.</li>
        <li>Perto de usar o dinheiro, reduza o risco aos poucos.</li>
      </ul>
      <p className="muted">Simule os seus números em <Link to="/projecao">Projeção</Link>.</p>
    </>),
  },
  {
    title: "Cenários: o que pode acontecer",
    body: (<>
      <h3>Juros altos</h3>
      <p>A renda fixa fica atraente, a bolsa e os FIIs costumam sofrer, empresas endividadas pagam caro. Visão A: "não preciso de risco agora". Visão B: "é quando os ativos ficam baratos". As duas têm razão em parte; a resposta depende do seu prazo.</p>
      <h3>Juros caindo</h3>
      <p>Ações, FIIs e títulos longos tendem a se valorizar. O perigo é chegar atrasado e pagar caro por empolgação.</p>
      <h3>Crise repentina</h3>
      <p>Em 2008 o Ibovespa caiu cerca de 40% no ano. Em março de 2020 caiu perto de 30% no mês. Quem tinha reserva pôde esperar; quem precisava do dinheiro vendeu na baixa. Recuperações já aconteceram, mas não têm data marcada.</p>
      <h3>Anos andando de lado</h3>
      <p>O menos comentado e o mais cansativo: a bolsa pode passar anos sem ganhar da renda fixa. Sua estratégia precisa sobreviver a isso.</p>
      <h3>Euforia</h3>
      <p>Todo mundo vira especialista, surgem promessas de enriquecimento rápido. É a hora de ter mais cuidado, não menos.</p>
    </>),
  },
  {
    title: "Pontos de vista para amadurecer",
    body: (<>
      <p>Investidores sérios discordam. Entender os dois lados protege você de seguir alguém cegamente.</p>
      <h3>Dividendos ou crescimento?</h3>
      <p>Proventos dão sensação de renda e disciplina. Mas dividendo não é dinheiro de graça: no dia do pagamento o preço é ajustado para baixo. Empresa que reinveste bem pode gerar mais riqueza sem distribuir quase nada.</p>
      <h3>Escolher ações ou comprar o índice?</h3>
      <p>Escolher permite bater o mercado e exige estudo e tempo. Muitos gestores profissionais não batem o índice em prazos longos. O índice é simples e barato, e nunca vai além da média.</p>
      <h3>Aportar aos poucos ou tudo de uma vez?</h3>
      <p>Estatisticamente, entrar de uma vez costuma ganhar em mercados que sobem. Aos poucos reduz o arrependimento e é como a maioria recebe o salário.</p>
      <h3>Só Brasil ou também exterior?</h3>
      <p>Quem fica só no Brasil conhece melhor o terreno. Uma parte fora reduz a dependência de um país e de uma moeda, ao custo de oscilar com o câmbio.</p>
      <h3>"Desta vez é diferente"</h3>
      <p>Às vezes o mundo muda de verdade. Muito mais vezes, essa frase antecede uma bolha.</p>
    </>),
  },
  {
    title: "Faça, evite e desconfie",
    body: (<>
      <h3>Faça</h3>
      <ul>
        <li>Tenha objetivo e prazo para cada dinheiro.</li>
        <li>Comece pequeno e aprenda com valores que não doem.</li>
        <li>Aporte com regularidade e anote o motivo de cada compra.</li>
        <li>Confira taxas e custos: 1% ao ano a mais pesa muito em 20 anos.</li>
      </ul>
      <h3>Evite</h3>
      <ul>
        <li>Investir a reserva de emergência em renda variável.</li>
        <li>Pegar empréstimo para investir.</li>
        <li>Colocar tudo em um só ativo.</li>
        <li>Comprar o que não entende.</li>
        <li>Tratar a bolsa como aposta.</li>
      </ul>
      <h3>Desconfie de golpes</h3>
      <ul>
        <li>Promessa de retorno fixo alto ("3% ao mês garantido") é o sinal mais claro.</li>
        <li>Pressa: "só até hoje".</li>
        <li>Pedido de Pix para pessoa física ou de acesso à sua conta.</li>
        <li>Perfil falso de gente conhecida e grupo de "sinais".</li>
        <li>Confira se a empresa e o profissional têm registro na CVM.</li>
      </ul>
    </>),
  },
  {
    title: "Impostos, em resumo",
    body: (<>
      <ul>
        <li><b>Ações (operação comum):</b> 15% sobre o ganho, isento no mês em que suas vendas de ações somam até R$ 20 mil. Day trade paga 20% e não tem isenção.</li>
        <li><b>ETFs de ações:</b> 15%, sem a isenção dos R$ 20 mil.</li>
        <li><b>FIIs:</b> 20% sobre o ganho na venda. Os rendimentos mensais costumam ser isentos para pessoa física, dentro das condições da lei.</li>
        <li><b>JCP:</b> 15% retidos na fonte. Veja quem paga rendimentos no capítulo "Rendimentos: receber e reinvestir".</li>
        <li><b>Tesouro e CDB:</b> de 22,5% (até 180 dias) a 15% (acima de 720 dias) sobre o rendimento.</li>
        <li><b>Dividendos:</b> desde 2026 há retenção de 10% quando passam de R$ 50 mil no mês, pagos por uma mesma empresa a uma pessoa.</li>
      </ul>
      <p>O imposto da venda em bolsa é calculado e pago por você (DARF). As regras mudam: confirme as atuais e veja as telas <Link to="/impostos">Impostos</Link> e <Link to="/ir">IR da bolsa</Link>. Na dúvida, procure um contador.</p>
    </>),
  },
  {
    title: "Seus primeiros passos",
    body: (<>
      <ol>
        <li>Anote quanto entra e quanto sai por mês.</li>
        <li>Liste as dívidas e ataque as de juros mais altos.</li>
        <li>Monte a reserva de emergência.</li>
        <li>Defina objetivos com prazo.</li>
        <li>Decida a divisão da carteira antes de escolher ativos.</li>
        <li>Comece com um valor pequeno e acompanhe por alguns meses, sem pressa.</li>
        <li>Revise o plano uma ou duas vezes por ano, ou quando a vida mudar.</li>
      </ol>
      <p>Ninguém precisa acertar tudo. Precisa evitar os erros grandes e continuar.</p>
      <p>Se a sua situação é complexa ou o valor é alto, procure um profissional registrado, de preferência um consultor que cobra de você e não ganha comissão pelo produto que indica.</p>
    </>),
  },
];

export default function Learn() {
  const [index, setIndex] = useState(0);
  const go = (i: number) => { setIndex(i); window.scrollTo(0, 0); };
  const chapter = CHAPTERS[index];
  return (
    <>
      <h2>Para iniciantes</h2>
      <p className="sub">Uma aula em {CHAPTERS.length} capítulos. Conteúdo educativo: não é recomendação de compra ou venda.</p>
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
