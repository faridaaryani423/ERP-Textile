import React, { useMemo, useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "../components/ui/select";
import {
  Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { toast } from "sonner";
import { ShoppingCart, Loader2, Wallet, AlertCircle, CreditCard, CalendarClock } from "lucide-react";
import { fmtIDR, paymentMeta, DeadlineBadge, StatusPill } from "../lib/payment.jsx";

const FABRICS = ["Cotton", "Polyester", "Rayon", "Linen", "Silk", "Denim"];
const COLORS = ["Ivory White", "Navy Blue", "Emerald Green", "Charcoal", "Burgundy", "Indigo"];

function defaultDeadline(daysFromNow = 14) {
  const d = new Date();
  d.setDate(d.getDate() + daysFromNow);
  return d.toISOString().slice(0, 10);
}

export default function Sales({ activeSection }) {
  const { salesOrders, createSalesOrder, updateSalesPayment } = useApp();

  const [form, setForm] = useState({
    customer: "", fabric_type: "Cotton", color: "Ivory White",
    quantity_rolls: "", unit_price: "", payment_due_date: defaultDeadline(),
  });
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    const qty = parseInt(form.quantity_rolls, 10);
    const price = parseFloat(form.unit_price);
    if (!form.customer.trim()) return toast.error("Customer name required");
    if (!qty || qty <= 0) return toast.error("Quantity must be > 0");
    if (!price || price <= 0) return toast.error("Unit price must be > 0");
    if (!form.payment_due_date) return toast.error("Payment deadline required");
    setSubmitting(true);
    try {
      await createSalesOrder({ ...form, quantity_rolls: qty, unit_price: price });
      toast.success(`Sales order created for ${form.customer}`);
      setForm({ customer: "", fabric_type: "Cotton", color: "Ivory White", quantity_rolls: "", unit_price: "", payment_due_date: defaultDeadline() });
    } catch (_e) {
      toast.error("Failed to create sales order");
    } finally { setSubmitting(false); }
  };

  const previewTotal = (parseInt(form.quantity_rolls || 0, 10) * parseFloat(form.unit_price || 0)) || 0;

  // --- Payment dialog state
  const [payOpen, setPayOpen] = useState(false);
  const [payOrder, setPayOrder] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [paySubmitting, setPaySubmitting] = useState(false);

  const openPay = (o) => {
    setPayOrder(o);
    setPayAmount(String(o.amount_paid || 0));
    setPayOpen(true);
  };

  const onPaySubmit = async (e) => {
    e.preventDefault();
    if (!payOrder) return;
    const amt = parseFloat(payAmount);
    if (Number.isNaN(amt) || amt < 0) return toast.error("Enter a valid amount");
    if (amt < (payOrder.amount_paid || 0)) {
      return toast.error("Cannot reduce a payment that's already recorded");
    }
    setPaySubmitting(true);
    try {
      await updateSalesPayment(payOrder.id, amt);
      toast.success(`Payment updated for ${payOrder.order_number}`);
      setPayOpen(false);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Failed to update payment");
    } finally { setPaySubmitting(false); }
  };

  // --- Receivables (Pending from Clients) view
  const receivables = useMemo(
    () => salesOrders.filter((o) => (o.amount_paid || 0) < o.total),
    [salesOrders]
  );

  if (activeSection === "sales-receivables") {
    return (
      <div data-testid="sales-receivables-page">
        <PageHeader title="PENDING FROM CLIENTS" sub="Piutang Pelanggan · Outstanding Receivables" />
        <ReceivablesTable rows={receivables} onPay={openPay} />
        <PayDialog open={payOpen} setOpen={setPayOpen} order={payOrder} amount={payAmount} setAmount={setPayAmount} submitting={paySubmitting} onSubmit={onPaySubmit} />
      </div>
    );
  }

  return (
    <div data-testid="sales-page">
      <PageHeader title="SALES DESK" sub="Meja Penjualan · Order Intake & Payments" />

      {(activeSection === "create-order" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="sales-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <ShoppingCart className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Create Sales Order</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Buat Pesanan Penjualan</div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="sales-form">
            <Field label="Customer" sub="Pelanggan" className="md:col-span-2 lg:col-span-1">
              <Input
                placeholder="e.g. PT Bumi Tekstil"
                value={form.customer}
                onChange={(e) => setForm({ ...form, customer: e.target.value })}
                className="rounded-none border-border"
                data-testid="input-customer"
              />
            </Field>
            <Field label="Fabric Type" sub="Jenis Kain">
              <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-sales-fabric"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {FABRICS.map((f) => <SelectItem key={f} value={f} className="rounded-none">{f}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Color" sub="Warna">
              <Select value={form.color} onValueChange={(v) => setForm({ ...form, color: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-sales-color"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {COLORS.map((c) => <SelectItem key={c} value={c} className="rounded-none">{c}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Quantity (Rolls)" sub="Jumlah">
              <Input
                type="number" min="1" placeholder="e.g. 25"
                value={form.quantity_rolls}
                onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-sales-qty"
              />
            </Field>
            <Field label="Unit Price (IDR)" sub="Harga Satuan">
              <Input
                type="number" min="0" step="1000" placeholder="e.g. 250000"
                value={form.unit_price}
                onChange={(e) => setForm({ ...form, unit_price: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-sales-price"
              />
            </Field>
            <Field label="Payment Deadline" sub="Batas Pembayaran">
              <Input
                type="date"
                value={form.payment_due_date}
                onChange={(e) => setForm({ ...form, payment_due_date: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-sales-deadline"
                required
              />
            </Field>
            <div className="flex flex-col gap-1.5 md:col-span-2 lg:col-span-3">
              <div className="flex items-center justify-between">
                <Label className="font-semibold text-sm flex flex-col gap-0 leading-tight">
                  <span>Order Total</span>
                  <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pesanan</span>
                </Label>
                <Button
                  type="submit"
                  disabled={submitting}
                  className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                  data-testid="btn-create-order"
                >
                  {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                  Submit Order
                </Button>
              </div>
              <div className="h-11 px-4 flex items-center border border-border bg-accent/40 font-mono text-base font-semibold" data-testid="sales-preview-total">
                {fmtIDR(previewTotal)}
              </div>
            </div>
          </form>
        </Card>
      )}

      <Card className="rounded-none border-border" data-testid="sales-orders-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div>
            <div className="font-display font-bold tracking-tight">Sales Orders</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Daftar Pesanan · {salesOrders.length} total · {receivables.length} with outstanding balance
            </div>
          </div>
          <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
            <CalendarClock className="w-3.5 h-3.5" /> Click &quot;Update Payment&quot; to record incoming cash
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="sales-orders-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Item</Th><Th>Qty</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th>Status</Th><Th className="text-right">Action</Th>
              </tr>
            </thead>
            <tbody>
              {salesOrders.length === 0 && (
                <tr><td colSpan={11} className="px-6 py-10 text-center text-muted-foreground">No orders yet.</td></tr>
              )}
              {salesOrders.map((o) => {
                const meta = paymentMeta(o);
                return (
                  <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`order-row-${o.order_number}`}>
                    <Td mono className="font-semibold">{o.order_number}</Td>
                    <Td>{o.customer}</Td>
                    <Td className="text-xs">{o.color} {o.fabric_type}</Td>
                    <Td mono>{o.quantity_rolls}</Td>
                    <Td mono className="font-semibold">{fmtIDR(o.total)}</Td>
                    <Td mono className="text-[hsl(var(--success))]">{fmtIDR(o.amount_paid || 0)}</Td>
                    <Td mono className={meta.outstanding > 0 ? "text-primary font-semibold" : "text-muted-foreground"}>
                      {fmtIDR(meta.outstanding)}
                    </Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {o.payment_due_date || "—"}
                    </Td>
                    <Td>
                      <DeadlineBadge meta={meta} testid={`deadline-${o.order_number}`} />
                    </Td>
                    <Td><StatusPill status={o.status} /></Td>
                    <Td className="text-right">
                      {meta.fullyPaid ? (
                        <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">Cleared</span>
                      ) : (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => openPay(o)}
                          className="rounded-none border-border h-8"
                          data-testid={`btn-update-payment-${o.order_number}`}
                        >
                          <Wallet className="w-3.5 h-3.5 mr-1.5" />
                          Update Payment
                        </Button>
                      )}
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <PayDialog
        open={payOpen} setOpen={setPayOpen}
        order={payOrder} amount={payAmount} setAmount={setPayAmount}
        submitting={paySubmitting} onSubmit={onPaySubmit}
      />
    </div>
  );
}

function PayDialog({ open, setOpen, order, amount, setAmount, submitting, onSubmit }) {
  if (!order) {
    return (
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="rounded-none border-border max-w-md" />
      </Dialog>
    );
  }
  const meta = paymentMeta(order);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-md" data-testid="payment-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">
            Update Payment
          </DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            Perbarui Pembayaran · {order.order_number} · {order.customer || order.supplier}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" data-testid="payment-form">
          <SummaryRow label="Total" value={fmtIDR(order.total)} />
          <SummaryRow label="Previously paid" value={fmtIDR(order.amount_paid || 0)} mono />
          <SummaryRow label="Outstanding" value={fmtIDR(meta.outstanding)} mono className="text-primary" />
          <div className="flex flex-col gap-1.5">
            <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
              <span>New Total Paid (cumulative)</span>
              <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pembayaran (kumulatif)</span>
            </Label>
            <Input
              type="number" min={order.amount_paid || 0} max={order.total} step="1000"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="rounded-none border-border font-mono h-11"
              data-testid="payment-amount"
              required
            />
            <div className="flex flex-wrap gap-2 mt-1">
              <QuickAmount onClick={() => setAmount(String(order.total))} label="Mark Paid" />
              <QuickAmount onClick={() => setAmount(String(Math.round(order.total / 2)))} label="50%" />
              <QuickAmount onClick={() => setAmount(String((order.amount_paid || 0) + Math.round(order.total / 4)))} label="+ 25%" />
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={submitting} className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground" data-testid="payment-save">
              {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
              Save Payment
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ReceivablesTable({ rows, onPay }) {
  const total = rows.reduce((a, b) => a + (b.total - (b.amount_paid || 0)), 0);
  return (
    <Card className="rounded-none border-border" data-testid="receivables-card">
      <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <CreditCard className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Outstanding Receivables</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              {rows.length} clients · Total {fmtIDR(total)}
            </div>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[10px] tracking-[0.22em] uppercase text-primary">
          <AlertCircle className="w-3 h-3" /> Marked as DEBT (Piutang)
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border bg-accent/30">
              <Th>Order #</Th><Th>Customer</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th className="text-right">Action</Th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={8} className="px-6 py-10 text-center text-muted-foreground">All clients are square. Nothing outstanding.</td></tr>}
            {rows.map((o) => {
              const meta = paymentMeta(o);
              return (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                  <Td mono className="font-semibold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{fmtIDR(o.total)}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{fmtIDR(o.amount_paid || 0)}</Td>
                  <Td mono className="text-primary font-semibold">{fmtIDR(meta.outstanding)}</Td>
                  <Td mono className="text-xs text-muted-foreground">{o.payment_due_date || "—"}</Td>
                  <Td><DeadlineBadge meta={meta} /></Td>
                  <Td className="text-right">
                    <Button size="sm" variant="outline" className="rounded-none border-border h-8" onClick={() => onPay(o)} data-testid={`btn-pay-receivable-${o.order_number}`}>
                      <Wallet className="w-3.5 h-3.5 mr-1.5" /> Record Payment
                    </Button>
                  </Td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function QuickAmount({ onClick, label }) {
  return (
    <button type="button" onClick={onClick} className="border border-border px-2 py-1 font-mono text-[10px] tracking-[0.18em] uppercase hover:bg-accent">
      {label}
    </button>
  );
}
function SummaryRow({ label, value, mono, className = "" }) {
  return (
    <div className="flex items-center justify-between border-b border-border pb-2 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className={`${mono ? "font-mono" : ""} font-semibold ${className}`}>{value}</span>
    </div>
  );
}
function Field({ label, sub, children, className = "" }) {
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
        <span>{label}</span>
        <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">{sub}</span>
      </Label>
      {children}
    </div>
  );
}
function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}

function PageHeader({ title, sub }) {
  return (
    <div className="mb-8">
      <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">{title}</h1>
      <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">{sub}</div>
    </div>
  );
}
