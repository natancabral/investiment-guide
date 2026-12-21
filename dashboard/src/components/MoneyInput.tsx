import type { InputHTMLAttributes } from "react";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number | "";
  onChange: (v: number | "") => void;
};

const fmt = (v: number | "") => (v === "" || Number.isNaN(v) ? "" : Math.round(v).toLocaleString("pt-BR"));

/** Campo de reais com separador de milhar (100.000). Guarda número inteiro; vazio vira "". */
export default function MoneyInput({ value, onChange, className, ...rest }: Props) {
  return (
    <span className={`money ${className ?? ""}`}>
      <span aria-hidden="true">R$</span>
      <input {...rest} type="text" inputMode="numeric" autoComplete="off" value={fmt(value)}
        onChange={(e) => {
          const digits = e.target.value.replace(/\D/g, "").slice(0, 13);
          onChange(digits === "" ? "" : Number(digits));
        }} />
    </span>
  );
}
