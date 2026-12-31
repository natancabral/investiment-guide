"""Ordens de compra e venda: montadas pelo app, confirmadas pela pessoa na tela, enviadas por um adaptador.

Rotas: cripto (Binance e Mercado Bitcoin, contas da compra recorrente), mt5 (ações e FIIs pela ponte MetaTrader 5),
ibkr (exterior, Interactive Brokers) e manual (renda fixa: o app só registra o que a pessoa comprou fora).
Dinheiro sempre em unidades mínimas (centavos, int); decimal só na entrada (money.to_minor) e na saída.
"""
