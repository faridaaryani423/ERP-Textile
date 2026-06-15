import React, { useMemo } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { ArrowUpRight, ArrowDownRight, Receipt, BookOpenCheck } from "lucide-react";

const fmt = (n) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n || 0);

export default function Accounting({ activeSection }) {
  const { transactions } = useApp();

  const summary = useMemo(() => {
    let rev = 0, exp = 0;
    for (const t of transactions) {
      if (t.type === "revenue") rev += t.amount;
      else if (t.type === "expense") exp += t.amount;
    }
    return { revenue: rev, expense: exp, net: rev - exp };
  }, [transactions]);

  return (
    <div data-testid="accounting-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          ACCOUNTING
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Akuntansi · Ledger & Transactions
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6" data-testid="accounting-summary">
        <SummaryCard label="Total Revenue" sub="Total Pendapatan" value={fmt(summary.revenue)} positive testid="sum-revenue" />
        <SummaryCard label="Total Expense" sub="Total Beban" value={fmt(summary.expense)} negative testid="sum-expense" />
        <SummaryCard label="Net Position" sub="Posisi Bersih" value={fmt(summary.net)} positive={summary.net >= 0} negative={summary.net < 0} testid="sum-net" />
      </div>

      <Card className="rounded-none border-border" data-testid="ledger-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">
          {activeSection === "ledger" ? <BookOpenCheck className="w-4 h-4 text-secondary" /> : <Receipt className="w-4 h-4 text-secondary" />}
          <div>
            <div className="font-display font-bold tracking-tight">
              {activeSection === "ledger" ? "General Ledger" : "Recent Transactions"}
            </div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              {activeSection === "ledger" ? "Buku Besar" : "Transaksi Terbaru"} · {transactions.length} entries
            </div>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="transactions-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Date</Th><Th>Ref</Th><Th>Description</Th><Th>Type</Th><Th className="text-right">Amount</Th>
              </tr>
            </thead>
            <tbody>
              {transactions.length === 0 && (
                <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">No transactions yet.</td></tr>
              )}
              {transactions.map((t) => (
                <tr key={t.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`txn-row-${t.ref}`}>
                  <Td mono className="text-xs text-muted-foreground">
                    {new Date(t.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}
                  </Td>
                  <Td mono className="font-semibold">{t.ref}</Td>
                  <Td>{t.description}</Td>
                  <Td>
                    <span className={`inline-flex items-center px-2 py-0.5 border font-mono text-[10px] tracking-[0.18em] uppercase ${
                      t.type === "revenue" ? "border-[hsl(var(--success))] text-[hsl(var(--success))]" : "border-primary text-primary"
                    }`}>{t.type}</span>
                  </Td>
                  <Td mono className={`text-right font-semibold ${t.type === "revenue" ? "text-[hsl(var(--success))]" : "text-primary"}`}>
                    {t.type === "revenue" ? "+" : "−"} {fmt(t.amount)}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function SummaryCard({ label, sub, value, positive, negative, testid }) {
  const color = positive ? "text-[hsl(var(--success))]" : negative ? "text-primary" : "";
  const Icon = positive ? ArrowUpRight : ArrowDownRight;
  return (
    <Card className="rounded-none border-border p-6" data-testid={testid}>
      <div className="flex items-center justify-between mb-4">
        <div>
          <div className="text-sm font-bold tracking-tight">{label}</div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground mt-0.5">{sub}</div>
        </div>
        <Icon className={`w-4 h-4 ${color}`} strokeWidth={1.75} />
      </div>
      <div className={`font-mono text-2xl md:text-3xl font-bold tracking-tight ${color}`}>{value}</div>
    </Card>
  );
}

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
