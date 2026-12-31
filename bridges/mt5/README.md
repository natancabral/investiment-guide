# Ponte MetaTrader 5

Liga o Investiment Guide ao terminal MetaTrader 5 da sua corretora, para mandar ordens de ações e FIIs da B3 a partir da tela **Planejar → Ordens**. O pacote `MetaTrader5` só existe para Windows, por isso a ponte roda à parte: num PC com Windows ou numa máquina virtual.

## Antes de começar

- Use uma corretora que libere o MetaTrader 5 para a B3. Confira no site dela, porque a lista muda.
- Comece com uma **conta demo**. A tela de Ajustes mostra se a conta logada é demo ou real.
- No terminal, ligue **Ferramentas → Opções → Expert Advisors → Permitir negociação algorítmica**.

## Instalar e abrir

```bat
cd bridges\mt5
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
set MT5_BRIDGE_TOKEN=troque-por-um-texto-longo-e-aleatorio
.venv\Scripts\python server.py
```

Por padrão a ponte escuta só em `127.0.0.1:8765`, que serve quando o app roda no mesmo Windows. Numa máquina virtual, defina `MT5_BRIDGE_HOST=0.0.0.0` e deixe o firewall liberar a porta só para a rede local. Nunca exponha a ponte na internet.

No app, em **Ajustes → Ordens → Conexões**, cadastre o endereço (por exemplo `http://192.168.0.20:8765`) e o mesmo token. Clique em conferir para ver a conta, o saldo e se ela é demo.

## Como funciona

| Rota | O que faz |
| --- | --- |
| `GET /health`, `GET /account` | terminal conectado, conta, saldo livre, demo ou real |
| `GET /quote/{ativo}` | compra/venda, lote mínimo e passo de preço |
| `POST /orders` | ordem **limitada**, válida no dia, com o id do app no comentário |
| `GET /orders/{ticket}`, `GET /orders/by-client/{id}` | estado, quantidade executada, preço médio e custos |
| `DELETE /orders/{ticket}` | cancela uma ordem pendente |

- **Lote:** ações têm lote padrão (em geral 100). Para menos que isso, use o ativo fracionário, com `F` no fim (por exemplo `PETR4F`). A ponte recusa quantidades fora do lote e diz qual seria o certo.
- **Horário:** fora do pregão a corretora pode recusar a ordem ou deixá-la para o próximo pregão.
- **Envio repetido:** se o app reenviar o mesmo id (porque perdeu a resposta), a ponte devolve a ordem que já existe em vez de criar outra.
