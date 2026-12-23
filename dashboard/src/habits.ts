export type CashOrInstallmentsInput = { price: number; discountPct: number; installments: number; annualNetRatePct: number };

/** Compara pagar à vista com desconto contra parcelar sem juros deixando o dinheiro rendendo.
 * As parcelas vencem a cada 30 dias, a primeira daqui a um mês, e são trazidas a valor presente
 * pela taxa líquida mensal equivalente. */
export function cashOrInstallments({ price, discountPct, installments, annualNetRatePct }: CashOrInstallmentsInput) {
  const n = Math.max(1, Math.round(installments));
  const monthly = (1 + annualNetRatePct / 100) ** (1 / 12) - 1;
  const parcel = price / n;
  let installmentsToday = 0;
  for (let k = 1; k <= n; k++) installmentsToday += parcel / (1 + monthly) ** k;
  const cash = price * (1 - discountPct / 100);
  return {
    cash,
    installmentsToday,
    best: cash <= installmentsToday ? "cash" as const : "installments" as const,
    /** Desconto à vista a partir do qual vale pagar à vista. */
    breakEvenDiscountPct: price > 0 ? (1 - installmentsToday / price) * 100 : 0,
  };
}
