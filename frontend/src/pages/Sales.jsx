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
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { toast } from "sonner";
import {
  ShoppingCart, Loader2, Wallet, CalendarClock, CreditCard, Plus, X, Truck, FileDown, History, ChevronDown, ChevronRight,
} from "lucide-react";
import { fmtIDR, paymentMeta, DeadlineBadge, StatusPill } from "../lib/payment.jsx";
import { FABRICS, COLORS, makeItemCode } from "../lib/itemCode";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

function defaultDeadline(d = 14) {
  const x = new Date(); x.setDate(x.getDate() + d);
  return x.toISOString().slice(0, 10);
}

const blankLine = () => ({ fabric_type: "Cotton", color: "Ivory White", quantity_rolls: "", unit_price: "" });

export default function Sales({ activeSection }) {
  const { salesOrders, shipments, createSalesOrder, updateSalesPayment } = useApp();
  const dr = useDateRange(7);
  const filteredOrders = dr.filter(salesOrders, "created_at");
  const [form, setForm] = useState({ customer: "", payment_due_date: defaultDeadline(), items: [blankLine()] });
  const [submitting, setSubmitting] = useState(false);

  const previewTotal = useMemo(
    () => form.items.reduce((a, l) => a + (parseFloat(l.unit_price || 0) * parseInt(l.quantity_rolls || 0, 10) || 0), 0),
    [form.items]
  );

  const addLine = () => setForm((f) => ({ ...f, items: [...f.items, blankLine()] }));
  const removeLine = (i) => setForm((f) => ({ ...f, items: f.items.filter((_, idx) => idx !== i) }));
  const setLine = (i, patch) => setForm((f) => ({ ...f, items: f.items.map((l, idx) => idx === i ? { ...l, ...patch } : l) }));

  const onSubmit = async (e) => {
    e.preventDefault();
    if (!form.customer.trim()) return toast.error("Customer name required");
    if (!form.payment_due_date) return toast.error("Payment deadline required");
    const items = [];
    for (const l of form.items) {
      const qty = parseInt(l.quantity_rolls, 10);
      const price = parseFloat(l.unit_price);
      if (!qty || qty <= 0) return toast.error("Each line needs a quantity > 0");
      if (!price || price <= 0) return toast.error("Each line needs a unit price > 0");
      items.push({
        item_code: makeItemCode(l.fabric_type, l.color),
        fabric_type: l.fabric_type, color: l.color,
        quantity_rolls: qty, unit_price: price,
      });
    }
    setSubmitting(true);
    try {
      await createSalesOrder({ customer: form.customer, payment_due_date: form.payment_due_date, items });
      toast.success(`Sales order created for ${form.customer}`);
      setForm({ customer: "", payment_due_date: defaultDeadline(), items: [blankLine()] });
    } catch (_e) {
      toast.error("Failed to create sales order");
    } finally { setSubmitting(false); }
  };

  // Payment dialog
  const [payOpen, setPayOpen] = useState(false);
  const [payOrder, setPayOrder] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [paySubmitting, setPaySubmitting] = useState(false);
  const openPay = (o) => { setPayOrder(o); setPayAmount(String(o.amount_paid || 0)); setPayOpen(true); };
  const onPaySubmit = async (e) => {
    e.preventDefault();
    if (!payOrder) return;
    const amt = parseFloat(payAmount);
    if (Number.isNaN(amt) || amt < 0) return toast.error("Enter a valid amount");
    if (amt < (payOrder.amount_paid || 0)) return toast.error("Cannot reduce a payment");
    setPaySubmitting(true);
    try {
      await updateSalesPayment(payOrder.id, amt);
      toast.success(`Payment updated for ${payOrder.order_number}`);
      setPayOpen(false);
    } catch (err) { toast.error(err?.response?.data?.detail || "Failed"); }
    finally { setPaySubmitting(false); }
  };

  const receivables = useMemo(
    () => filteredOrders.filter((o) => (o.amount_paid || 0) < o.total),
    [filteredOrders]
  );

  if (activeSection === "sales-receivables") {
    return (
      <div data-testid="sales-receivables-page">
        <PageHeader title="PENDING FROM CLIENTS" sub="Piutang Pelanggan · Outstanding Receivables" />
        <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="receivables-date-filter" />
        <ReceivablesTable rows={receivables} onPay={openPay} />
        <PayDialog open={payOpen} setOpen={setPayOpen} order={payOrder} amount={payAmount} setAmount={setPayAmount} submitting={paySubmitting} onSubmit={onPaySubmit} />
      </div>
    );
  }

  if (activeSection === "shipment-status") {
    return (
      <div data-testid="shipment-status-page">
        <PageHeader title="SHIPMENT STATUS" sub="Status Pengiriman · Pending · Partial · Complete" />
        <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="shipment-date-filter" />
        <ShipmentStatusView orders={filteredOrders} shipments={shipments} />
      </div>
    );
  }

  return (
    <div data-testid="sales-page">
      <PageHeader title="SALES DESK" sub="Meja Penjualan · Multi-Line Orders · Payments" />

      {(activeSection === "create-order" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="sales-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <ShoppingCart className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Create Sales Order</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Buat Pesanan · Bisa banyak baris barang</div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 space-y-5" data-testid="sales-form">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <Field label="Customer" sub="Pelanggan">
                <Input placeholder="e.g. PT Bumi Tekstil" value={form.customer}
                  onChange={(e) => setForm({ ...form, customer: e.target.value })}
                  className="rounded-none border-border" data-testid="input-customer" />
              </Field>
              <Field label="Payment Deadline" sub="Batas Pembayaran">
                <Input type="date" value={form.payment_due_date}
                  onChange={(e) => setForm({ ...form, payment_due_date: e.target.value })}
                  className="rounded-none border-border font-mono"
                  data-testid="input-sales-deadline" required />
              </Field>
              <div className="flex flex-col gap-1.5">
                <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                  <span>Order Total</span>
                  <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pesanan</span>
                </Label>
                <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-semibold" data-testid="sales-preview-total">
                  {fmtIDR(previewTotal)}
                </div>
              </div>
            </div>

            <div className="border border-border">
              <div className="px-3 py-2 border-b border-border bg-accent/30 flex items-center justify-between gap-2">
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
                  Line Items · {form.items.length} line(s)
                </div>
                <Button type="button" size="sm" variant="outline" className="rounded-none border-border h-7"
                  onClick={addLine} data-testid="btn-add-line">
                  <Plus className="w-3.5 h-3.5 mr-1" /> Add Line
                </Button>
              </div>
              <div className="divide-y divide-border" data-testid="sales-form-lines">
                {form.items.map((l, i) => {
                  const code = makeItemCode(l.fabric_type, l.color);
                  const lineTotal = (parseFloat(l.unit_price || 0) * parseInt(l.quantity_rolls || 0, 10)) || 0;
                  return (
                    <div key={i} className="p-3 grid grid-cols-1 md:grid-cols-[100px_1fr_1fr_120px_140px_140px_40px] gap-3 items-end" data-testid={`form-line-${i}`}>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Code</Label>
                        <div className="h-9 px-2 border border-border bg-accent/40 font-mono font-bold text-sm flex items-center" data-testid={`form-line-code-${i}`}>{code}</div>
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Fabric</Label>
                        <Select value={l.fabric_type} onValueChange={(v) => setLine(i, { fabric_type: v })}>
                          <SelectTrigger className="rounded-none border-border h-9" data-testid={`form-line-fabric-${i}`}><SelectValue /></SelectTrigger>
                          <SelectContent className="rounded-none">
                            {FABRICS.map((f) => <SelectItem key={f} value={f} className="rounded-none">{f}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Color</Label>
                        <Select value={l.color} onValueChange={(v) => setLine(i, { color: v })}>
                          <SelectTrigger className="rounded-none border-border h-9" data-testid={`form-line-color-${i}`}><SelectValue /></SelectTrigger>
                          <SelectContent className="rounded-none">
                            {COLORS.map((c) => <SelectItem key={c} value={c} className="rounded-none">{c}</SelectItem>)}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Qty (rolls)</Label>
                        <Input type="number" min="1" value={l.quantity_rolls}
                          onChange={(e) => setLine(i, { quantity_rolls: e.target.value })}
                          className="rounded-none border-border h-9 font-mono"
                          data-testid={`form-line-qty-${i}`} />
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Unit Price (IDR)</Label>
                        <Input type="number" min="0" step="1000" value={l.unit_price}
                          onChange={(e) => setLine(i, { unit_price: e.target.value })}
                          className="rounded-none border-border h-9 font-mono"
                          data-testid={`form-line-price-${i}`} />
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Line Total</Label>
                        <div className="h-9 px-2 border border-border bg-accent/30 font-mono text-sm font-semibold flex items-center" data-testid={`form-line-total-${i}`}>
                          {fmtIDR(lineTotal)}
                        </div>
                      </div>
                      <div className="flex items-end justify-end">
                        <Button type="button" size="icon" variant="outline" className="rounded-none border-border h-9 w-9"
                          onClick={() => removeLine(i)} disabled={form.items.length === 1}
                          data-testid={`btn-remove-line-${i}`}>
                          <X className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end">
              <Button type="submit" disabled={submitting}
                className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                data-testid="btn-create-order">
                {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                Submit Order
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Card className="rounded-none border-border" data-testid="sales-orders-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div>
            <div className="font-display font-bold tracking-tight">Sales Orders</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Daftar Pesanan · {filteredOrders.length} of {salesOrders.length} in range · {receivables.length} with outstanding
            </div>
          </div>
          <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground flex items-center gap-2">
            <CalendarClock className="w-3.5 h-3.5" /> Click row to expand line items
          </span>
        </div>
        <div className="px-6 pt-4">
          <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="sales-orders-date-filter" />
        </div>
        <SalesOrderList orders={filteredOrders} onPay={openPay} />
      </Card>

      <PayDialog open={payOpen} setOpen={setPayOpen} order={payOrder} amount={payAmount} setAmount={setPayAmount} submitting={paySubmitting} onSubmit={onPaySubmit} />
    </div>
  );
}

function SalesOrderList({ orders, onPay }) {
  const [expanded, setExpanded] = useState({});
  const toggle = (id) => setExpanded((e) => ({ ...e, [id]: !e[id] }));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="sales-orders-table">
        <thead>
          <tr className="border-b border-border bg-accent/30">
            <Th></Th><Th>Order #</Th><Th>Customer</Th><Th>Lines</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th>Pay</Th><Th>Ship</Th><Th className="text-right">Action</Th>
          </tr>
        </thead>
        <tbody>
          {orders.length === 0 && (
            <tr><td colSpan={12} className="px-6 py-10 text-center text-muted-foreground">No orders yet.</td></tr>
          )}
          {orders.map((o) => {
            const meta = paymentMeta(o);
            const isOpen = !!expanded[o.id];
            return (
              <React.Fragment key={o.id}>
                <tr className="border-b border-border hover:bg-accent/40 cursor-pointer" onClick={() => toggle(o.id)} data-testid={`order-row-${o.order_number}`}>
                  <Td>
                    {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                  </Td>
                  <Td mono className="font-semibold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{o.items.length}</Td>
                  <Td mono className="font-semibold">{fmtIDR(o.total)}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{fmtIDR(o.amount_paid || 0)}</Td>
                  <Td mono className={meta.outstanding > 0 ? "text-primary font-semibold" : "text-muted-foreground"}>{fmtIDR(meta.outstanding)}</Td>
                  <Td mono className="text-xs text-muted-foreground">{o.payment_due_date || "—"}</Td>
                  <Td><DeadlineBadge meta={meta} /></Td>
                  <Td><StatusPill status={o.status} /></Td>
                  <Td><ShipmentStatusPill status={o.shipment_status} /></Td>
                  <Td className="text-right">
                    {meta.fullyPaid ? (
                      <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">Cleared</span>
                    ) : (
                      <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); onPay(o); }}
                        className="rounded-none border-border h-8"
                        data-testid={`btn-update-payment-${o.order_number}`}>
                        <Wallet className="w-3.5 h-3.5 mr-1.5" /> Update Payment
                      </Button>
                    )}
                  </Td>
                </tr>
                {isOpen && (
                  <tr className="border-b border-border bg-accent/20">
                    <td colSpan={12} className="px-6 py-4">
                      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground mb-2">Line Items</div>
                      <table className="w-full text-xs" data-testid={`order-lines-${o.order_number}`}>
                        <thead>
                          <tr className="text-muted-foreground font-mono">
                            <th className="text-left py-1">Code</th>
                            <th className="text-left py-1">Item</th>
                            <th className="text-right py-1">Qty</th>
                            <th className="text-right py-1">Shipped</th>
                            <th className="text-right py-1">Unit Price</th>
                            <th className="text-right py-1">Subtotal</th>
                          </tr>
                        </thead>
                        <tbody>
                          {o.items.map((it, i) => (
                            <tr key={i} className="border-t border-border/60">
                              <td className="py-1 font-mono font-bold">{it.item_code}</td>
                              <td className="py-1">{it.color} {it.fabric_type}</td>
                              <td className="py-1 text-right font-mono">{it.quantity_rolls}</td>
                              <td className="py-1 text-right font-mono">{it.shipped_rolls || 0}</td>
                              <td className="py-1 text-right font-mono">{fmtIDR(it.unit_price)}</td>
                              <td className="py-1 text-right font-mono">{fmtIDR(it.unit_price * it.quantity_rolls)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ShipmentStatusView({ orders, shipments }) {
  const groups = { pending: [], partial_send: [], complete: [] };
  for (const o of orders) groups[o.shipment_status]?.push(o);
  const sections = [
    { key: "pending",      title: "Pending Shipment",  sub: "Belum Dikirim" },
    { key: "partial_send", title: "Partial Send",      sub: "Sebagian Dikirim" },
    { key: "complete",     title: "Complete",          sub: "Sudah Dikirim Penuh" },
  ];
  return (
    <div className="space-y-6">
      {sections.map((sec) => (
        <Card key={sec.key} className="rounded-none border-border" data-testid={`ship-section-${sec.key}`}>
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <Truck className="w-4 h-4 text-secondary" />
              <div>
                <div className="font-display font-bold tracking-tight">{sec.title}</div>
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{sec.sub} · {groups[sec.key].length} order(s)</div>
              </div>
            </div>
            <ShipmentStatusPill status={sec.key} />
          </div>
          <table className="w-full text-sm" data-testid={`ship-table-${sec.key}`}>
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Lines</Th><Th>Total Rolls</Th><Th>Shipped</Th><Th className="text-right">Surat Jalan</Th>
              </tr>
            </thead>
            <tbody>
              {groups[sec.key].length === 0 && (
                <tr><td colSpan={6} className="px-6 py-6 text-center text-muted-foreground text-sm">No orders in this status.</td></tr>
              )}
              {groups[sec.key].map((o) => {
                const orderShipments = shipments.filter((s) => s.order_id === o.id);
                return (
                  <tr key={o.id} className="border-b border-border last:border-0">
                    <Td mono className="font-bold">{o.order_number}</Td>
                    <Td>{o.customer}</Td>
                    <Td mono>{o.items.length}</Td>
                    <Td mono>{o.total_rolls}</Td>
                    <Td mono className="text-[hsl(var(--success))]">{o.total_shipped}</Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1 flex-wrap">
                        {orderShipments.length === 0 && <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">—</span>}
                        {orderShipments.map((s) => (
                          <Button key={s.id} size="sm" variant="outline" className="rounded-none border-border h-7"
                            onClick={() => printSuratJalan(s, o)}
                            data-testid={`btn-sj-${s.surat_jalan_no}`}>
                            <FileDown className="w-3 h-3 mr-1" /> {s.surat_jalan_no}
                          </Button>
                        ))}
                      </div>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  );
}

function ShipmentStatusPill({ status }) {
  const map = {
    pending:      { txt: "Pending",       cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]" },
    partial_send: { txt: "Partial Send",  cls: "border-secondary text-secondary" },
    complete:     { txt: "Complete",      cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
  };
  const m = map[status] || { txt: status || "—", cls: "border-border text-muted-foreground" };
  return <span className={`inline-flex items-center px-2 py-0.5 border ${m.cls} font-mono text-[10px] tracking-[0.18em] uppercase`}>{m.txt}</span>;
}

function printSuratJalan(s, o) {
  const w = window.open("", "_blank", "width=900,height=1000");
  if (!w) return;
  const rows = s.items.map((it, i) => `
    <tr><td>${i + 1}</td><td class="mono"><b>${it.item_code}</b></td><td>${it.color} ${it.fabric_type}</td>
    <td class="num">${it.quantity_rolls}</td><td>rolls</td></tr>`).join("");
  const total = s.items.reduce((a, b) => a + b.quantity_rolls, 0);
  w.document.write(`<!DOCTYPE html><html><head><title>${s.surat_jalan_no}</title>
    <style>body{font-family:'Helvetica Neue',Arial,sans-serif;padding:28px;color:#111}.header{display:flex;justify-content:space-between;border-bottom:2px solid #111;padding-bottom:12px}.brand{font-weight:900;letter-spacing:-0.04em;font-size:28px}.meta{font-family:'Courier New',monospace;font-size:11px;text-transform:uppercase;letter-spacing:0.18em;color:#444;text-align:right}h2{font-weight:900;font-size:32px;margin:18px 0 6px}.sub{font-family:'Courier New',monospace;font-size:11px;text-transform:uppercase;letter-spacing:0.22em;color:#666}.info{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px;border-top:1px solid #ddd;border-bottom:1px solid #ddd;padding:12px 0}.info b{display:block;font-size:10px;letter-spacing:0.22em;text-transform:uppercase;color:#666;margin-bottom:4px}table{width:100%;border-collapse:collapse;margin-top:18px}th,td{padding:10px 8px;border-bottom:1px solid #ddd;text-align:left}th{background:#f5f5f5;font-size:10px;letter-spacing:0.2em;text-transform:uppercase;color:#444}.mono{font-family:'Courier New',monospace}.num{font-family:'Courier New',monospace;text-align:right;font-weight:bold}.total{display:flex;justify-content:flex-end;gap:24px;margin-top:6px;font-family:'Courier New',monospace}.sigs{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:60px;text-align:center;font-size:11px;letter-spacing:0.2em;text-transform:uppercase;color:#444}.sigline{border-top:1px solid #111;padding-top:6px;margin-top:60px}@media print{.noprint{display:none}}</style></head><body>
    <div class="header"><div><div class="brand">TEXTILA</div><div class="sub">PT TEXTILA INDONESIA</div></div><div class="meta">${new Date().toLocaleString("en-GB")}<br/>${s.surat_jalan_no}</div></div>
    <h2>SURAT JALAN</h2><div class="sub">Delivery Note · Batch #${s.batch_number}</div>
    <div class="info"><div><b>Customer</b>${s.customer}</div><div><b>Sales Order</b>${s.order_number}</div><div><b>Surat Jalan</b>${s.surat_jalan_no}</div><div><b>Date</b>${new Date(s.created_at).toLocaleDateString("en-GB", { dateStyle: "long" })}</div></div>
    <table><thead><tr><th>#</th><th>Item Code</th><th>Description</th><th>Qty</th><th>Unit</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="total"><span>TOTAL</span> <span><b>${total}</b> rolls</span></div>
    <div class="sigs"><div class="sigline">Issued By · Warehouse</div><div class="sigline">Driver</div><div class="sigline">Received By</div></div>
    <button class="noprint" onclick="window.print()" style="margin-top:30px;padding:10px 20px;font-weight:700;">Print Surat Jalan</button>
    <script>setTimeout(()=>window.print(),400);</script></body></html>`);
  w.document.close();
}

function PayDialog({ open, setOpen, order, amount, setAmount, submitting, onSubmit }) {
  if (!order) return <Dialog open={open} onOpenChange={setOpen}><DialogContent className="rounded-none border-border max-w-md" /></Dialog>;
  const meta = paymentMeta(order);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-md" data-testid="payment-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">Update Payment</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            Perbarui Pembayaran · {order.order_number} · {order.customer}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" data-testid="payment-form">
          <Row label="Total" value={fmtIDR(order.total)} />
          <Row label="Previously paid" value={fmtIDR(order.amount_paid || 0)} mono />
          <Row label="Outstanding" value={fmtIDR(meta.outstanding)} mono className="text-primary" />
          <div className="flex flex-col gap-1.5">
            <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
              <span>New Total Paid (cumulative)</span>
              <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pembayaran (kumulatif)</span>
            </Label>
            <Input type="number" min={order.amount_paid || 0} max={order.total} step="1000"
              value={amount} onChange={(e) => setAmount(e.target.value)}
              className="rounded-none border-border font-mono h-11" data-testid="payment-amount" required />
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
      <div className="px-6 py-4 border-b border-border flex items-center gap-3">
        <CreditCard className="w-4 h-4 text-secondary" />
        <div>
          <div className="font-display font-bold tracking-tight">Outstanding Receivables</div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{rows.length} clients · Total {fmtIDR(total)}</div>
        </div>
      </div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border bg-accent/30">
            <Th>Order #</Th><Th>Customer</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th className="text-right">Action</Th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={8} className="px-6 py-10 text-center text-muted-foreground">All clear.</td></tr>}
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
    </Card>
  );
}

function Row({ label, value, mono, className = "" }) {
  return (
    <div className="flex items-center justify-between border-b border-border pb-2 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className={`${mono ? "font-mono" : ""} font-semibold ${className}`}>{value}</span>
    </div>
  );
}
function Field({ label, sub, children }) {
  return (
    <div className="flex flex-col gap-1.5">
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

export { History };
