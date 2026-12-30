import { useId } from "react";

type Props = {
  label: string;
  value: number;
  min?: number;
  max: number;
  step?: number;
  unit?: string;
  format?: (v: number) => string;
  change: (value: number) => void;
};

export default function Slider({
  label,
  value,
  min = 0,
  max,
  step = 1,
  unit = "",
  format,
  change,
}: Props) {
  const id = useId();
  const display = format ? format(value) : value + unit;
  const pct = max > min ? ((value - min) / (max - min)) * 100 : 0;
  return (
    <div className="control">
      <div className="flex justify-between items-center gap-2">
        <label htmlFor={id}>{label}</label>
        <output htmlFor={id}>{display}</output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={display}
        onChange={(e) => change(e.currentTarget.valueAsNumber)}
        style={{ "--fill": Math.max(0, Math.min(100, pct)) + "%" } as React.CSSProperties}
      />
    </div>
  );
}
