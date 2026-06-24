import React from "react";
import { CalendarRange, X } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

const ISO_DATE = (d) => d.toISOString().slice(0, 10);

function todayISO() { return ISO_DATE(new Date()); }
function daysAgoISO(days) { const d = new Date(); d.setDate(d.getDate() - days); return ISO_DATE(d); }

/**
 * useDateRange — default range = last 7 days (H-7 → today).
 * Returns { range, setRange, setPreset, clear, filter }
 *   range.from / range.to are YYYY-MM-DD strings (or "" when cleared on either side)
 *   filter(rows, field='created_at') returns rows whose ISO date falls inside (or has no date).
 */
export function useDateRange(defaultDays = 7) {
  const [range, setRange] = React.useState(() => ({ from: daysAgoISO(defaultDays), to: todayISO() }));
  const setPreset = (days) => setRange({ from: daysAgoISO(days), to: todayISO() });
  const clear = () => setRange({ from: "", to: "" });
  const filter = (rows, field = "created_at") => {
    if (!range.from && !range.to) return rows;
    return rows.filter((r) => {
      const raw = r?.[field];
      if (!raw) return true;
      const d = String(raw).slice(0, 10);
      if (range.from && d < range.from) return false;
      if (range.to && d > range.to) return false;
      return true;
    });
  };
  return { range, setRange, setPreset, clear, filter };
}

export function DateRangeFilter({ range, setRange, setPreset, clear, testid = "date-filter", label = "Date Filter", sub = "Filter Tanggal · default H-7" }) {
  return (
    <div className="flex flex-wrap items-end gap-3 mb-4" data-testid={testid}>
      <div className="flex flex-col gap-1">
        <label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">{label}</label>
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1.5 border border-border bg-card pl-2 h-9">
            <CalendarRange className="w-3.5 h-3.5 text-muted-foreground" />
            <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-muted-foreground">From</span>
            <Input
              type="date"
              value={range.from || ""}
              onChange={(e) => setRange({ ...range, from: e.target.value })}
              className="rounded-none border-0 h-9 font-mono w-[140px] focus-visible:ring-0"
              data-testid={`${testid}-from`}
            />
          </div>
          <div className="flex items-center gap-1.5 border border-border bg-card pl-2 h-9">
            <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-muted-foreground">To</span>
            <Input
              type="date"
              value={range.to || ""}
              onChange={(e) => setRange({ ...range, to: e.target.value })}
              className="rounded-none border-0 h-9 font-mono w-[140px] focus-visible:ring-0"
              data-testid={`${testid}-to`}
            />
          </div>
          <div className="flex items-center gap-1">
            {[7, 30, 90].map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setPreset(d)}
                className={`border border-border h-9 px-2.5 font-mono text-[10px] tracking-[0.18em] uppercase hover:bg-accent ${
                  range.from === daysAgoISO(d) && range.to === todayISO() ? "bg-accent text-foreground" : ""
                }`}
                data-testid={`${testid}-preset-${d}`}
              >
                H-{d}
              </button>
            ))}
            <Button
              type="button" variant="outline" size="sm" onClick={clear}
              className="rounded-none border-border h-9"
              data-testid={`${testid}-clear`}
            >
              <X className="w-3 h-3 mr-1" /> All
            </Button>
          </div>
        </div>
        <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono mt-0.5">{sub}</span>
      </div>
    </div>
  );
}

export default DateRangeFilter;
