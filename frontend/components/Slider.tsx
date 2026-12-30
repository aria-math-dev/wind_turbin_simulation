import { useId } from "react";

type Props = {
  label: string; value: number; max: number; step?: number; unit?: string;
  format?: (v: number) => string; change: (value: number) => void;
};

export default function Slider({ label, value, max, step = 1, unit = "", format, change }: Props) {
  const id = useId();
  const display = format ? format(value) : value + unit;
  return <div className="control">
    <div className="flex justify-between items-center gap-2">
      <label htmlFor={id}>{label}</label><output htmlFor={id}>{display}</output>
    </div>
    <input id={id} type="range" min={0} max={max} step={step} value={value}
      aria-valuetext={display} onChange={e => change(e.currentTarget.valueAsNumber)}
      style={{ "--fill": (value / max * 100) + "%" } as React.CSSProperties} />
  </div>;
}
