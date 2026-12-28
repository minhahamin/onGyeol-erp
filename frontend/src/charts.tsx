import { useState } from 'react'
import { won } from './api'

export type Point = { label: string; value: number }

const short = (v: number) => v >= 1e8 ? `${(v / 1e8).toFixed(1)}억` : v >= 1e4 ? `${Math.round(v / 1e4).toLocaleString()}만` : String(v)

/** 한 계열 막대 차트. 정확한 값은 마우스·키보드 포커스와 아래 표에서 볼 수 있다. */
export function BarChart({ data, label }: { data: Point[]; label: string }) {
  const [active, setActive] = useState<number | null>(null)
  const max = Math.max(1, ...data.map(d => d.value))
  return (
    <figure className="chart">
      <div className="bars" role="list" aria-label={label}>
        {data.map((d, i) => (
          <div className="bar-slot" role="listitem" key={d.label} tabIndex={0}
            aria-label={`${d.label} ${won(d.value)}`}
            onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
            <div className="bar-area">
              <span className="bar-value" style={{ bottom: `${(d.value / max) * 100}%` }}>{short(d.value)}</span>
              <div className="bar" style={{ height: `${(d.value / max) * 100}%` }} />
              {active === i && <div className="tooltip">{d.label}<b>{won(d.value)}</b></div>}
            </div>
            <span className="bar-label">{d.label}</span>
          </div>
        ))}
      </div>
    </figure>
  )
}
