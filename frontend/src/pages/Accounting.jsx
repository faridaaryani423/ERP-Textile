import React, { useMemo } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { ArrowUpRight, ArrowDownRight, Receipt, BookOpenCheck, CreditCard, HandCoins, AlertCircle } from "lucide-react";
import { fmtIDR, paymentMeta, DeadlineBadge } from "../lib/payment.jsx";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

export default function Accounting({ activeSection }) {
  const { transactions, receivables, payables } = useApp();
  const dr = useDateRange(7);
  const filteredTx = dr.filter(transactions, "created_at");
  const filteredReceivableItems = dr.filter(receivables.items || [], "created_at");
  const filteredPayableItems = dr.filter(payables.items || [], "created_at");

  const summary = useMemo(() => {
    let rev = 0, exp = 0;
    for (const t of filteredTx) {
      if (t.type === "revenue") rev += t.amount;
      else if (t.type === "expense") exp += t.amount;
    }
    return { revenue: rev, expense: exp, net: rev - exp };
  }, [filteredTx]);

  return (
    <div data-testid="accounting-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          ACCOUNTING
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Akuntansi · Cashflow · Receivables (Debt) · Payables (Credit)
        </div>
      </div>

      {/* Top summary always visible */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6" data-testid="accounting-summary">
        <SummaryCard label="Total Revenue" sub="Total Pendapatan" value={fmtIDR(summary.revenue)} positive testid="sum-revenue" />
        <SummaryCard label="Total Expense" sub="Total Beban" value={fmtIDR(summary.expense)} negative testid="sum-expense" />
        <SummaryCard
          label="Receivables (Debt)" sub="Piutang · From Clients"
          value={fmtIDR(receivables.total_outstanding)} count={receivables.count}
          tone="secondary" testid="sum-receivables"
        />
        <SummaryCard
          label="Payables (Credit)" sub="Hutang · To Suppliers"
          value={fmtIDR(payables.total_outstanding)} count={payables.count}
          tone="primary" testid="sum-payables"
        />
      </div>

      {activeSection === "receivables" && (
        <>
          <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="acc-receivables-date-filter" />
          <ReceivablesSection rows={filteredReceivableItems} total={filteredReceivableItems.reduce((a, b) => a + (b.total - (b.amount_paid || 0)), 0)} />
        </>
      )}
      {activeSection === "payables" && (
        <>
          <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="acc-payables-date-filter" />
          <PayablesSection rows={filteredPayableItems} total={filteredPayableItems.reduce((a, b) => a + (b.total - (b.amount_paid || 0)), 0)} />
        </>
      )}
      {(activeSection === "transactions" || activeSection === "ledger" || !activeSection) && (
        <Card className="rounded-none border-border" data-testid="ledger-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            {activeSection === "ledger" ? <BookOpenCheck className="w-4 h-4 text-secondary" /> : <Receipt className="w-4 h-4 text-secondary" />}
            <div>
              <div className="font-display font-bold tracking-tight">
                {activeSection === "ledger" ? "General Ledger" : "Recent Transactions"}
              </div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                {activeSection === "ledger" ? "Buku Besar" : "Transaksi Terbaru"} · {filteredTx.length} of {transactions.length} in range
              </div>
            </div>
          </div>
          <div className="px-6 pt-4">
            <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="acc-txn-date-filter" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="transactions-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Date</Th><Th>Ref</Th><Th>Description</Th><Th>Type</Th><Th className="text-right">Amount</Th>
                </tr>
              </thead>
              <tbody>
                {filteredTx.length === 0 && (
                  <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">No transactions in this range.</td></tr>
                )}
                {filteredTx.map((t) => (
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
                      {t.type === "revenue" ? "+" : "−"} {fmtIDR(t.amount)}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

function ReceivablesSection({ rows, total }) {
  return (
    <Card className="rounded-none border-border" data-testid="accounting-receivables-card">
      <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <CreditCard className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Receivables · Pending from Clients</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Piutang · Marked as DEBT · {rows.length} orders · {fmtIDR(total)}
            </div>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[10px] tracking-[0.22em] uppercase text-secondary">
          <AlertCircle className="w-3 h-3" /> DEBT
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="accounting-receivables-table">
          <thead>
            <tr className="border-b border-border bg-accent/30">
              <Th>Order #</Th><Th>Client</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">No outstanding receivables. All clear.</td></tr>}
            {rows.map((o) => {
              const meta = paymentMeta(o);
              return (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                  <Td mono className="font-semibold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{fmtIDR(o.total)}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{fmtIDR(o.amount_paid || 0)}</Td>
                  <Td mono className="text-secondary font-semibold">{fmtIDR(meta.outstanding)}</Td>
                  <Td mono className="text-xs text-muted-foreground">{o.payment_due_date || "—"}</Td>
                  <Td><DeadlineBadge meta={meta} /></Td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function PayablesSection({ rows, total }) {
  return (
    <Card className="rounded-none border-border" data-testid="accounting-payables-card">
      <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <HandCoins className="w-4 h-4 text-primary" />
          <div>
            <div className="font-display font-bold tracking-tight">Payables · Pending to Suppliers</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Hutang · Marked as CREDIT · {rows.length} POs · {fmtIDR(total)}
            </div>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[10px] tracking-[0.22em] uppercase text-primary">
          <AlertCircle className="w-3 h-3" /> CREDIT
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="accounting-payables-table">
          <thead>
            <tr className="border-b border-border bg-accent/30">
              <Th>PO #</Th><Th>Supplier</Th><Th>Item</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={8} className="px-6 py-10 text-center text-muted-foreground">No outstanding payables.</td></tr>}
            {rows.map((p) => {
              const meta = paymentMeta(p);
              return (
                <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                  <Td mono className="font-semibold">{p.po_number}</Td>
                  <Td>{p.supplier}</Td>
                  <Td className="text-xs">{p.item_description}</Td>
                  <Td mono>{fmtIDR(p.total)}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{fmtIDR(p.amount_paid || 0)}</Td>
                  <Td mono className="text-primary font-semibold">{fmtIDR(meta.outstanding)}</Td>
                  <Td mono className="text-xs text-muted-foreground">{p.payment_due_date || "—"}</Td>
                  <Td><DeadlineBadge meta={meta} /></Td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function SummaryCard({ label, sub, value, positive, negative, tone, count, testid }) {
  let color = "";
  if (positive) color = "text-[hsl(var(--success))]";
  else if (negative) color = "text-primary";
  else if (tone === "secondary") color = "text-secondary";
  else if (tone === "primary") color = "text-primary";
  const Icon = positive ? ArrowUpRight : (negative ? ArrowDownRight : AlertCircle);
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
      {typeof count === "number" && (
        <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground mt-2">
          {count} open
        </div>
      )}
    </Card>
  );
}

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
