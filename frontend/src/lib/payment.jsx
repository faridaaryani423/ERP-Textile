// Shared helpers for payment status and "time left" formatting.
import { AlertCircle, Clock, CheckCircle2, CircleDot } from "lucide-react";
import React from "react";

export const fmtIDR = (n) =>
  new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n || 0);

export function paymentMeta({ amount_paid = 0, total = 0, payment_due_date = null }) {
  const outstanding = Math.max(0, (total || 0) - (amount_paid || 0));
  const fullyPaid = outstanding <= 0.001 && total > 0;
  let daysLeft = null;
  let lateDays = 0;
  if (payment_due_date && !fullyPaid) {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const due = new Date(payment_due_date);
    due.setHours(0, 0, 0, 0);
    daysLeft = Math.round((due.getTime() - today.getTime()) / 86400000);
    if (daysLeft < 0) lateDays = -daysLeft;
  }
  let tone = "neutral";
  if (fullyPaid) tone = "paid";
  else if (lateDays > 0) tone = "late";
  else if (daysLeft !== null && daysLeft <= 7) tone = "due-soon";
  else tone = "on-track";
  return { outstanding, fullyPaid, daysLeft, lateDays, tone };
}

const TONE_STYLE = {
  paid:      { cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]", icon: CheckCircle2 },
  late:      { cls: "border-primary text-primary",                              icon: AlertCircle },
  "due-soon":{ cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]", icon: Clock },
  "on-track":{ cls: "border-secondary text-secondary",                          icon: Clock },
  neutral:   { cls: "border-border text-muted-foreground",                      icon: CircleDot },
};

export function DeadlineBadge({ meta, testid }) {
  const { fullyPaid, daysLeft, lateDays, tone } = meta;
  const t = TONE_STYLE[tone] || TONE_STYLE.neutral;
  const Icon = t.icon;
  let text;
  if (fullyPaid) text = "PAID";
  else if (lateDays > 0) text = `Late ${lateDays}d`;
  else if (daysLeft === null) text = "No due";
  else if (daysLeft === 0) text = "Due today";
  else if (daysLeft === 1) text = "1 day left";
  else text = `${daysLeft} days left`;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 border font-mono text-[10px] tracking-[0.15em] uppercase ${t.cls}`}
      data-testid={testid}
    >
      <Icon className="w-3 h-3" />
      {text}
    </span>
  );
}

export function StatusPill({ status }) {
  const map = {
    pending: { txt: "Pending", cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]" },
    partial: { txt: "Partial", cls: "border-secondary text-secondary" },
    paid:    { txt: "Paid",    cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
  };
  const m = map[status] || { txt: status, cls: "border-border text-muted-foreground" };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 border font-mono text-[10px] tracking-[0.18em] uppercase ${m.cls}`}>
      {m.txt}
    </span>
  );
}
