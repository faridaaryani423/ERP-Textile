import React, { useMemo, useState, useRef } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { toast } from "sonner";
import {
  ShoppingCart, Loader2, Wallet, CalendarClock, CreditCard, X, Truck, FileDown,
  ChevronDown, ChevronRight, ScanLine, PackageCheck,
} from "lucide-react";
import { fmtIDR, paymentMeta, DeadlineBadge, StatusPill } from "../lib/payment.jsx";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";
import { printSuratJalan, ShipmentStatusPill } from "./Warehouse";

function defaultDeadline(d = 14) {
  const x = new Date(); x.setDate(x.getDate() + d);
  return x.toISOString().slice(0, 10);
}

export default function Sales({ activeSection }) {
  const { salesOrders, shipments, createSalesOrder, updateSalesPayment, getRoll } = useApp();
  const dr = useDateRange(7);
  const filteredOrders = dr.filter(salesOrders, "created_at");

  const [customer, setCustomer] = useState("");
  const [deadline, setDeadline] = useState(defaultDeadline());
  const [lines, setLines] = useState([]);
  const [scan, setScan] = useState("");
  const [looking, setLooking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const scanRef = useRef(null);

  const previewTotal = useMemo(
    () => lines.reduce((a, l) => a + (parseFloat(l.kg || 0) * parseFloat(l.unit_price || 0) || 0), 0),
    [lines]
  );
  const previewKg = useMemo(() => lines.reduce((a, l) => a + (parseFloat(l.kg || 0) || 0), 0), [lines]);

  const addRoll = async (e) => {
    e?.preventDefault();
    const code = scan.trim().toUpperCase();
    if (!code) return;
    if (lines.some((l) => l.roll_code === code)) { toast.warning("Roll sudah discan"); setScan(""); return; }
    setLooking(true);
    try {
      const roll = await getRoll(code);
      if (roll.status !== "in_stock") {
        toast.error(`Roll tidak tersedia (status: ${roll.status})`);
        setScan(""); return;
      }
      const lastPrice = lines.length ? lines[lines.length - 1].unit_price : "";
      setLines((ls) => [...ls, {
        roll_code: roll.roll_code, item_code: roll.item_code,
        fabric_type: roll.fabric_type, color: roll.color,
        roll_weight_kg: roll.weight_kg, kg: String(roll.weight_kg), unit_price: lastPrice,
      }]);
      setScan("");
      toast.success(`+ ${roll.roll_code} · ${roll.weight_kg} kg`);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Roll tidak dikenal");
    } finally { setLooking(false); scanRef.current?.focus(); }
  };

  const setLine = (i, patch) => setLines((ls) => ls.map((l, idx) => idx === i ? { ...l, ...patch } : l));
  const removeLine = (i) => setLines((ls) => ls.filter((_, idx) => idx !== i));

  const onSubmit = async (e) => {
    e.preventDefault();
    if (!customer.trim()) return toast.error("Nama customer wajib diisi");
    if (!deadline) return toast.error("Batas pembayaran wajib diisi");
    if (lines.length === 0) return toast.error("Scan minimal satu roll");
    const items = [];
    for (const l of lines) {
      const kg = parseFloat(l.kg);
      const price = parseFloat(l.unit_price);
      if (!kg || kg <= 0) return toast.error(`Roll ${l.roll_code}: kg harus > 0`);
      if (kg > l.roll_weight_kg + 1e-6) return toast.error(`Roll ${l.roll_code}: kg tidak boleh melebihi ${l.roll_weight_kg} kg`);
      if (!price || price <= 0) return toast.error(`Roll ${l.roll_code}: harga per kg harus > 0`);
      items.push({ roll_code: l.roll_code, kg, unit_price: price });
    }
    setSubmitting(true);
    try {
      await createSalesOrder({ customer, payment_due_date: deadline, items });
      toast.success(`Sales order dibuat untuk ${customer}`);
      setCustomer(""); setDeadline(defaultDeadline()); setLines([]);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Gagal membuat sales order");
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
    if (Number.isNaN(amt) || amt < 0) return toast.error("Masukkan jumlah valid");
    if (amt < (payOrder.amount_paid || 0)) return toast.error("Tidak bisa mengurangi pembayaran");
    setPaySubmitting(true);
    try {
      await updateSalesPayment(payOrder.id, amt);
      toast.success(`Pembayaran diperbarui untuk ${payOrder.order_number}`);
      setPayOpen(false);
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal"); }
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
      <PageHeader title="SALES DESK" sub="Meja Penjualan · Scan Roll · Harga per Kg" />

      {(activeSection === "create-order" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="sales-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <ShoppingCart className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Create Sales Order</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Scan QR roll · jual per kg</div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 space-y-5" data-testid="sales-form">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <Field label="Customer" sub="Pelanggan">
                <Input placeholder="e.g. PT Bumi Tekstil" value={customer}
                  onChange={(e) => setCustomer(e.target.value)}
                  className="rounded-none border-border" data-testid="input-customer" />
              </Field>
              <Field label="Payment Deadline" sub="Batas Pembayaran">
                <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)}
                  className="rounded-none border-border font-mono" data-testid="input-sales-deadline" required />
              </Field>
              <div className="flex flex-col gap-1.5">
                <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                  <span>Order Total</span>
                  <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">{previewKg.toFixed(2)} kg</span>
                </Label>
                <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-semibold" data-testid="sales-preview-total">
                  {fmtIDR(previewTotal)}
                </div>
              </div>
            </div>

            {/* Scan roll */}
            <div className="flex flex-col sm:flex-row gap-3 items-end">
              <div className="flex flex-col gap-1.5 flex-1 w-full">
                <Label className="font-semibold text-sm">Scan / Ketik Kode QR Roll <span className="text-muted-foreground font-normal">(hanya stok tersedia)</span></Label>
                <div className="relative">
                  <ScanLine className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <Input ref={scanRef} value={scan} onChange={(e) => setScan(e.target.value.toUpperCase())}
                    onKeyDown={(e) => { if (e.key === "Enter") addRoll(e); }}
                    placeholder="mis. COT-IVO-202606251030-03" autoComplete="off" spellCheck={false}
                    className="rounded-none border-border h-11 pl-9 font-mono uppercase tracking-wider" data-testid="sales-scan-input" />
                </div>
              </div>
              <Button type="button" onClick={addRoll} disabled={looking || !scan.trim()}
                className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground h-11 px-6" data-testid="sales-scan-add">
                {looking ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <PackageCheck className="w-4 h-4 mr-2" />}
                Tambah Roll
              </Button>
            </div>

            <div className="border border-border">
              <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
                Rolls Terjual · {lines.length} roll
              </div>
              <div className="divide-y divide-border" data-testid="sales-form-lines">
                {lines.length === 0 && (
                  <div className="p-6 text-center text-sm text-muted-foreground">Belum ada roll. Scan QR di atas.</div>
                )}
                {lines.map((l, i) => {
                  const lineTotal = (parseFloat(l.kg || 0) * parseFloat(l.unit_price || 0)) || 0;
                  const over = parseFloat(l.kg || 0) > l.roll_weight_kg + 1e-6;
                  return (
                    <div key={l.roll_code} className="p-3 grid grid-cols-1 md:grid-cols-[1fr_1fr_120px_150px_150px_40px] gap-3 items-end" data-testid={`form-line-${i}`}>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Roll Code</Label>
                        <div className="h-9 px-2 border border-border bg-accent/40 font-mono font-bold text-xs flex items-center truncate" data-testid={`form-line-code-${i}`}>{l.roll_code}</div>
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Item</Label>
                        <div className="h-9 px-2 border border-border bg-accent/20 text-sm flex items-center">{l.color} {l.fabric_type}</div>
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Kg (max {l.roll_weight_kg})</Label>
                        <Input type="number" step="0.01" min="0" max={l.roll_weight_kg} value={l.kg}
                          onChange={(e) => setLine(i, { kg: e.target.value })}
                          className={`rounded-none h-9 font-mono ${over ? "border-primary" : "border-border"}`}
                          data-testid={`form-line-kg-${i}`} />
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Harga / Kg (IDR)</Label>
                        <Input type="number" min="0" step="1000" value={l.unit_price}
                          onChange={(e) => setLine(i, { unit_price: e.target.value })}
                          className="rounded-none border-border h-9 font-mono" data-testid={`form-line-price-${i}`} />
                      </div>
                      <div className="flex flex-col gap-1">
                        <Label className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Subtotal</Label>
                        <div className="h-9 px-2 border border-border bg-accent/30 font-mono text-sm font-semibold flex items-center" data-testid={`form-line-total-${i}`}>{fmtIDR(lineTotal)}</div>
                      </div>
                      <div className="flex items-end justify-end">
                        <Button type="button" size="icon" variant="outline" className="rounded-none border-border h-9 w-9"
                          onClick={() => removeLine(i)} data-testid={`btn-remove-line-${i}`}>
                          <X className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end">
              <Button type="submit" disabled={submitting || lines.length === 0}
                className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold" data-testid="btn-create-order">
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
            <CalendarClock className="w-3.5 h-3.5" /> Click row to expand rolls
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
            <Th></Th><Th>Order #</Th><Th>Customer</Th><Th>Rolls</Th><Th>Kg</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Pay</Th><Th>Ship</Th><Th className="text-right">Action</Th>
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
                  <Td>{isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}</Td>
                  <Td mono className="font-semibold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{o.total_rolls}</Td>
                  <Td mono>{(o.total_kg ?? 0)} kg</Td>
                  <Td mono className="font-semibold">{fmtIDR(o.total)}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{fmtIDR(o.amount_paid || 0)}</Td>
                  <Td mono className={meta.outstanding > 0 ? "text-primary font-semibold" : "text-muted-foreground"}>{fmtIDR(meta.outstanding)}</Td>
                  <Td mono className="text-xs text-muted-foreground">{o.payment_due_date || "—"}</Td>
                  <Td><StatusPill status={o.status} /></Td>
                  <Td><ShipmentStatusPill status={o.shipment_status} /></Td>
                  <Td className="text-right">
                    {meta.fullyPaid ? (
                      <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">Cleared</span>
                    ) : (
                      <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); onPay(o); }}
                        className="rounded-none border-border h-8" data-testid={`btn-update-payment-${o.order_number}`}>
                        <Wallet className="w-3.5 h-3.5 mr-1.5" /> Update Payment
                      </Button>
                    )}
                  </Td>
                </tr>
                {isOpen && (
                  <tr className="border-b border-border bg-accent/20">
                    <td colSpan={12} className="px-6 py-4">
                      <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground mb-2">Rolls · Detail Kg</div>
                      <table className="w-full text-xs" data-testid={`order-lines-${o.order_number}`}>
                        <thead>
                          <tr className="text-muted-foreground font-mono">
                            <th className="text-left py-1">Roll Code</th>
                            <th className="text-left py-1">Item</th>
                            <th className="text-right py-1">Kg</th>
                            <th className="text-right py-1">Harga/Kg</th>
                            <th className="text-right py-1">Subtotal</th>
                            <th className="text-right py-1">Shipped</th>
                          </tr>
                        </thead>
                        <tbody>
                          {o.items.map((it, i) => (
                            <tr key={i} className="border-t border-border/60">
                              <td className="py-1 font-mono font-bold">{it.roll_code || it.item_code}</td>
                              <td className="py-1">{it.color} {it.fabric_type}</td>
                              <td className="py-1 text-right font-mono">{it.kg}</td>
                              <td className="py-1 text-right font-mono">{fmtIDR(it.unit_price)}</td>
                              <td className="py-1 text-right font-mono">{fmtIDR(it.line_total ?? (it.kg * it.unit_price))}</td>
                              <td className="py-1 text-right font-mono">{it.shipped ? "✓" : "—"}</td>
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
                <Th>Order #</Th><Th>Customer</Th><Th>Rolls</Th><Th>Shipped</Th><Th>Kg</Th><Th className="text-right">Surat Jalan</Th>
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
                    <Td mono>{o.total_rolls}</Td>
                    <Td mono className="text-[hsl(var(--success))]">{o.total_shipped}</Td>
                    <Td mono>{(o.total_kg ?? 0)} kg</Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1 flex-wrap">
                        {orderShipments.length === 0 && <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">—</span>}
                        {orderShipments.map((s) => (
                          <Button key={s.id} size="sm" variant="outline" className="rounded-none border-border h-7"
                            onClick={() => printSuratJalan(s, o)} data-testid={`btn-sj-${s.surat_jalan_no}`}>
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
