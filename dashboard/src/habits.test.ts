import { describe, expect, it } from "vitest";
import { cashOrInstallments } from "./habits";

describe("cashOrInstallments", () => {
  it("sem rendimento, parcelar empata com o preço cheio", () => {
    const r = cashOrInstallments({ price: 1000, discountPct: 0, installments: 10, annualNetRatePct: 0 });
    expect(r.installmentsToday).toBeCloseTo(1000);
    expect(r.breakEvenDiscountPct).toBeCloseTo(0);
  });
  it("com rendimento, parcelas valem menos hoje e um desconto pequeno não compensa", () => {
    const r = cashOrInstallments({ price: 1200, discountPct: 2, installments: 10, annualNetRatePct: 10 });
    expect(r.installmentsToday).toBeLessThan(1200);
    expect(r.breakEvenDiscountPct).toBeGreaterThan(4);
    expect(r.breakEvenDiscountPct).toBeLessThan(5);
    expect(r.best).toBe("installments");
  });
  it("desconto acima do empate faz o à vista vencer", () => {
    const r = cashOrInstallments({ price: 1200, discountPct: 8, installments: 10, annualNetRatePct: 10 });
    expect(r.best).toBe("cash");
  });
});
