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
import { ShoppingBag, Loader2, Wallet, HandCoins, CalendarClock, AlertCircle, Truck, Contact, ChevronDown, ChevronRight, Plus } from "lucide-react";
import { fmtIDR, paymentMeta, DeadlineBadge, StatusPill } from "../lib/payment.jsx";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

const UNITS = ["kg", "m", "roll", "ltr", "pcs"];

function defaultDeadline(days = 14) {
  const d = new Date(); d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export default function Purchasing({ activeSection }) {
  const { purchaseOrders, createPurchaseOrder, updatePurchasePayment } = useApp();
  const dr = useDateRange(7);
  const filteredPOs = dr.filter(purchaseOrders, "created_at");
  const [form, setForm] = useState({
    supplier: "", item_description: "",
    quantity: "", unit: "kg", unit_price: "",
    payment_due_date: defaultDeadline(),
  });
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    const qty = parseFloat(form.quantity);
    const price = parseFloat(form.unit_price);
    if (!form.supplier.trim()) return toast.error("Supplier name required");
    if (!form.item_description.trim()) return toast.error("Item description required");
    if (!qty || qty <= 0) return toast.error("Quantity must be > 0");
    if (!price || price <= 0) return toast.error("Unit price must be > 0");
    if (!form.payment_due_date) return toast.error("Payment deadline required");
    setSubmitting(true);
    try {
      await createPurchaseOrder({ ...form, quantity: qty, unit_price: price });
      toast.success(`PO created for ${form.supplier}`);
      setForm({ supplier: "", item_description: "", quantity: "", unit: "kg", unit_price: "", payment_due_date: defaultDeadline() });
    } catch (_e) {
      toast.error("Failed to create purchase order");
    } finally { setSubmitting(false); }
  };

  const previewTotal = (parseFloat(form.quantity || 0) * parseFloat(form.unit_price || 0)) || 0;

  const [payOpen, setPayOpen] = useState(false);
  const [payPO, setPayPO] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [paySubmitting, setPaySubmitting] = useState(false);
  const openPay = (p) => { setPayPO(p); setPayAmount(String(p.amount_paid || 0)); setPayOpen(true); };

  const onPaySubmit = async (e) => {
    e.preventDefault();
    if (!payPO) return;
    const amt = parseFloat(payAmount);
    if (Number.isNaN(amt) || amt < 0) return toast.error("Enter a valid amount");
    if (amt < (payPO.amount_paid || 0)) return toast.error("Cannot reduce a payment already recorded");
    setPaySubmitting(true);
    try {
      await updatePurchasePayment(payPO.id, amt);
      toast.success(`Payment updated for ${payPO.po_number}`);
      setPayOpen(false);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Failed to update payment");
    } finally { setPaySubmitting(false); }
  };

  const payables = useMemo(
    () => filteredPOs.filter((p) => (p.amount_paid || 0) < p.total),
    [filteredPOs]
  );

  if (activeSection === "dye-jobs") {
    return <DyeJobsSection />;
  }

  if (activeSection === "vendors") {
    return <VendorsSection />;
  }

  if (activeSection === "po-payables") {
    return (
      <div data-testid="purchasing-payables-page">
        <PageHeader title="PENDING TO SUPPLIERS" sub="Hutang ke Pemasok · Outstanding Payables" />
        <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="payables-date-filter" />
        <PayablesTable rows={payables} onPay={openPay} />
        <PayDialog open={payOpen} setOpen={setPayOpen} po={payPO} amount={payAmount} setAmount={setPayAmount} submitting={paySubmitting} onSubmit={onPaySubmit} />
      </div>
    );
  }

  return (
    <div data-testid="purchasing-page">
      <PageHeader title="PURCHASING DESK" sub="Meja Pembelian · Raw-Material Procurement" />

      {(activeSection === "create-po" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="po-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <ShoppingBag className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Create Purchase Order</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Buat Pesanan Pembelian · Vendor / Supplier</div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="po-form">
            <Field label="Supplier" sub="Pemasok" className="md:col-span-2 lg:col-span-1">
              <Input
                placeholder="e.g. PT Serat Nusantara"
                value={form.supplier}
                onChange={(e) => setForm({ ...form, supplier: e.target.value })}
                className="rounded-none border-border"
                data-testid="input-po-supplier"
              />
            </Field>
            <Field label="Item Description" sub="Deskripsi Bahan" className="md:col-span-2">
              <Input
                placeholder="e.g. Raw cotton bales"
                value={form.item_description}
                onChange={(e) => setForm({ ...form, item_description: e.target.value })}
                className="rounded-none border-border"
                data-testid="input-po-item"
              />
            </Field>
            <Field label="Quantity" sub="Jumlah">
              <Input
                type="number" step="any" min="0" placeholder="e.g. 500"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-po-qty"
              />
            </Field>
            <Field label="Unit" sub="Satuan">
              <Select value={form.unit} onValueChange={(v) => setForm({ ...form, unit: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-po-unit"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {UNITS.map((u) => <SelectItem key={u} value={u} className="rounded-none">{u}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Unit Price (IDR)" sub="Harga Satuan">
              <Input
                type="number" min="0" step="1000" placeholder="e.g. 35000"
                value={form.unit_price}
                onChange={(e) => setForm({ ...form, unit_price: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-po-price"
              />
            </Field>
            <Field label="Payment Deadline" sub="Batas Pembayaran">
              <Input
                type="date"
                value={form.payment_due_date}
                onChange={(e) => setForm({ ...form, payment_due_date: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-po-deadline"
                required
              />
            </Field>
            <div className="flex flex-col gap-1.5 md:col-span-2 lg:col-span-3">
              <div className="flex items-center justify-between">
                <Label className="font-semibold text-sm flex flex-col gap-0 leading-tight">
                  <span>PO Total</span>
                  <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pembelian</span>
                </Label>
                <Button
                  type="submit" disabled={submitting}
                  className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                  data-testid="btn-create-po"
                >
                  {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                  Raise PO
                </Button>
              </div>
              <div className="h-11 px-4 flex items-center border border-border bg-accent/40 font-mono text-base font-semibold" data-testid="po-preview-total">
                {fmtIDR(previewTotal)}
              </div>
            </div>
          </form>
        </Card>
      )}

      <Card className="rounded-none border-border" data-testid="po-list-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <Truck className="w-4 h-4 text-secondary" />
            <div>
              <div className="font-display font-bold tracking-tight">Purchase Orders</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                Daftar PO · {filteredPOs.length} of {purchaseOrders.length} in range · {payables.length} outstanding
              </div>
            </div>
          </div>
          <span className="flex items-center gap-2 font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
            <CalendarClock className="w-3.5 h-3.5" /> Record outgoing payment per PO
          </span>
        </div>
        <div className="px-6 pt-4">
          <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="po-list-date-filter" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="po-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>PO #</Th><Th>Supplier</Th><Th>Item</Th><Th>Qty</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th>Status</Th><Th className="text-right">Action</Th>
              </tr>
            </thead>
            <tbody>
              {purchaseOrders.length === 0 && (
                <tr><td colSpan={11} className="px-6 py-10 text-center text-muted-foreground">No purchase orders yet.</td></tr>
              )}
              {filteredPOs.map((p) => {
                const meta = paymentMeta(p);
                return (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`po-row-${p.po_number}`}>
                    <Td mono className="font-semibold">{p.po_number}</Td>
                    <Td>{p.supplier}</Td>
                    <Td className="text-xs">{p.item_description}</Td>
                    <Td mono>{p.quantity} {p.unit}</Td>
                    <Td mono className="font-semibold">{fmtIDR(p.total)}</Td>
                    <Td mono className="text-[hsl(var(--success))]">{fmtIDR(p.amount_paid || 0)}</Td>
                    <Td mono className={meta.outstanding > 0 ? "text-primary font-semibold" : "text-muted-foreground"}>
                      {fmtIDR(meta.outstanding)}
                    </Td>
                    <Td mono className="text-xs text-muted-foreground">{p.payment_due_date || "—"}</Td>
                    <Td><DeadlineBadge meta={meta} testid={`po-deadline-${p.po_number}`} /></Td>
                    <Td><StatusPill status={p.status} /></Td>
                    <Td className="text-right">
                      {meta.fullyPaid ? (
                        <span className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">Settled</span>
                      ) : (
                        <Button size="sm" variant="outline"
                          onClick={() => openPay(p)}
                          className="rounded-none border-border h-8"
                          data-testid={`btn-update-po-payment-${p.po_number}`}>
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

      <PayDialog open={payOpen} setOpen={setPayOpen} po={payPO} amount={payAmount} setAmount={setPayAmount} submitting={paySubmitting} onSubmit={onPaySubmit} />
    </div>
  );
}

function PayDialog({ open, setOpen, po, amount, setAmount, submitting, onSubmit }) {
  if (!po) {
    return (
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="rounded-none border-border max-w-md" />
      </Dialog>
    );
  }
  const meta = paymentMeta(po);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-md" data-testid="po-payment-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">Pay Supplier</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            Bayar Pemasok · {po.po_number} · {po.supplier}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-4" data-testid="po-payment-form">
          <Row label="Total" value={fmtIDR(po.total)} />
          <Row label="Previously paid" value={fmtIDR(po.amount_paid || 0)} mono />
          <Row label="Outstanding" value={fmtIDR(meta.outstanding)} mono className="text-primary" />
          <div className="flex flex-col gap-1.5">
            <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
              <span>New Total Paid (cumulative)</span>
              <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pembayaran (kumulatif)</span>
            </Label>
            <Input
              type="number" min={po.amount_paid || 0} max={po.total} step="1000"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="rounded-none border-border font-mono h-11"
              data-testid="po-payment-amount"
              required
            />
            <div className="flex flex-wrap gap-2 mt-1">
              <QuickAmount onClick={() => setAmount(String(po.total))} label="Settle Fully" />
              <QuickAmount onClick={() => setAmount(String(Math.round(po.total / 2)))} label="50%" />
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={submitting} className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground" data-testid="po-payment-save">
              {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
              Save Payment
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function PayablesTable({ rows, onPay }) {
  const total = rows.reduce((a, b) => a + (b.total - (b.amount_paid || 0)), 0);
  return (
    <Card className="rounded-none border-border" data-testid="payables-card">
      <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <HandCoins className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Outstanding to Suppliers</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              {rows.length} suppliers · Total {fmtIDR(total)}
            </div>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[10px] tracking-[0.22em] uppercase text-primary">
          <AlertCircle className="w-3 h-3" /> Marked as CREDIT (Hutang)
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border bg-accent/30">
              <Th>PO #</Th><Th>Supplier</Th><Th>Item</Th><Th>Total</Th><Th>Paid</Th><Th>Outstanding</Th><Th>Deadline</Th><Th>Time Left</Th><Th className="text-right">Action</Th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={9} className="px-6 py-10 text-center text-muted-foreground">All suppliers cleared.</td></tr>}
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
                  <Td className="text-right">
                    <Button size="sm" variant="outline" className="rounded-none border-border h-8" onClick={() => onPay(p)} data-testid={`btn-pay-payable-${p.po_number}`}>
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
function Row({ label, value, mono, className = "" }) {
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
function DyeJobsSection() {
  const { dyeJobs, setDyePrice, payDyeJob } = useApp();
  const [priceDraft, setPriceDraft] = useState({});
  const [payDraft, setPayDraft] = useState({});
  const [busy, setBusy] = useState(null);
  const savePrice = async (j) => {
    const p = parseFloat(priceDraft[j.id] ?? j.price_per_kg);
    if (Number.isNaN(p) || p < 0) return toast.error("Harga tidak valid");
    setBusy(j.id + "-price");
    try { await setDyePrice(j.id, p); toast.success(`Harga ${j.job_number} disimpan`); }
    catch (e) { toast.error(e?.response?.data?.detail || "Gagal"); }
    finally { setBusy(null); }
  };
  const pay = async (j) => {
    const a = parseFloat(payDraft[j.id]);
    if (Number.isNaN(a) || a < 0) return toast.error("Jumlah tidak valid");
    if (a < (j.amount_paid || 0)) return toast.error("Tidak bisa mengurangi pembayaran");
    setBusy(j.id + "-pay");
    try { await payDyeJob(j.id, a); toast.success(`Pembayaran ${j.job_number} tercatat`); }
    catch (e) { toast.error(e?.response?.data?.detail || "Gagal"); }
    finally { setBusy(null); }
  };
  return (
    <div data-testid="dye-jobs-page">
      <PageHeader title="PEKERJAAN CELUPAN" sub="Dyeing Work Orders · dari Produksi Celupan" />
      <Card className="rounded-none border-border" data-testid="dye-jobs-card">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="dye-jobs-table">
            <thead><tr className="border-b border-border bg-accent/30">
              <Th>Job</Th><Th>Vendor</Th><Th>Item · Kerja</Th><Th>Roll</Th><Th>Kg</Th>
              <Th>Harga/kg</Th><Th>Total</Th><Th>Dibayar</Th><Th>Status</Th><Th className="text-right">Bayar</Th>
            </tr></thead>
            <tbody>
              {dyeJobs.length === 0 && <tr><td colSpan={10} className="px-6 py-10 text-center text-muted-foreground">Belum ada pekerjaan celupan.</td></tr>}
              {dyeJobs.map((j) => (
                <tr key={j.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`dye-row-${j.job_number}`}>
                  <Td mono className="font-bold">{j.job_number}</Td>
                  <Td>{j.vendor}</Td>
                  <Td className="text-xs">{j.color} {j.item_code}<div className="text-muted-foreground">{j.job_type}</div></Td>
                  <Td mono>{j.quantity_rolls}</Td>
                  <Td mono>{j.total_kg} kg</Td>
                  <Td>
                    <div className="flex gap-1 items-center">
                      <Input type="number" step="100" defaultValue={j.price_per_kg || ""} placeholder="0"
                        onChange={(e) => setPriceDraft({ ...priceDraft, [j.id]: e.target.value })}
                        className="rounded-none border-border font-mono h-8 w-24" data-testid={`dye-price-${j.job_number}`} />
                      <Button size="sm" variant="outline" disabled={busy === j.id + "-price"} onClick={() => savePrice(j)}
                        className="rounded-none border-border h-8" data-testid={`dye-price-save-${j.job_number}`}>Simpan</Button>
                    </div>
                  </Td>
                  <Td mono className="font-semibold">{fmtIDR(j.total)}</Td>
                  <Td mono>{fmtIDR(j.amount_paid)}</Td>
                  <Td><StatusPill status={j.status} /></Td>
                  <Td className="text-right">
                    <div className="flex gap-1 items-center justify-end">
                      <Input type="number" step="10000" defaultValue={j.amount_paid || ""} placeholder="0"
                        onChange={(e) => setPayDraft({ ...payDraft, [j.id]: e.target.value })}
                        className="rounded-none border-border font-mono h-8 w-28" data-testid={`dye-pay-${j.job_number}`} />
                      <Button size="sm" disabled={busy === j.id + "-pay" || !j.total} onClick={() => pay(j)}
                        className="rounded-none bg-primary text-primary-foreground h-8" data-testid={`dye-pay-save-${j.job_number}`}>Bayar</Button>
                    </div>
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

function VendorsSection() {
  const { vendors, createVendor } = useApp();
  const [form, setForm] = useState({ name: "", address: "", contact_pic: "" });
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState({});
  const toggle = (n) => setExpanded((e) => ({ ...e, [n]: !e[n] }));

  const submit = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) return toast.error("Nama vendor wajib diisi");
    setBusy(true);
    try {
      await createVendor(form);
      toast.success(`Vendor ${form.name} disimpan`);
      setForm({ name: "", address: "", contact_pic: "" });
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal menyimpan vendor"); }
    finally { setBusy(false); }
  };

  return (
    <div data-testid="vendors-page">
      <PageHeader title="VENDOR DATABASE" sub="Database Vendor · Riwayat Pekerjaan & Surat Jalan" />

      <Card className="rounded-none border-border mb-8" data-testid="vendor-form-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">
          <Contact className="w-4 h-4 text-primary" />
          <div>
            <div className="font-display font-bold tracking-tight">Tambah / Perbarui Vendor</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Nama · Alamat · Kontak PIC</div>
          </div>
        </div>
        <form onSubmit={submit} className="p-6 grid grid-cols-1 md:grid-cols-3 gap-4" data-testid="vendor-form">
          <Field label="Nama Vendor" sub="Vendor Name">
            <Input placeholder="mis. PT Warna Jaya" value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="rounded-none border-border" data-testid="input-vendor-name" />
          </Field>
          <Field label="Alamat" sub="Address">
            <Input placeholder="mis. Jl. Industri No. 12, Bandung" value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              className="rounded-none border-border" data-testid="input-vendor-address" />
          </Field>
          <Field label="Kontak PIC" sub="Contact Person">
            <Input placeholder="mis. Bpk. Hendra · 0812-xxxx" value={form.contact_pic}
              onChange={(e) => setForm({ ...form, contact_pic: e.target.value })}
              className="rounded-none border-border" data-testid="input-vendor-contact" />
          </Field>
          <div className="md:col-span-3 flex justify-end">
            <Button type="submit" disabled={busy}
              className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold" data-testid="btn-save-vendor">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Plus className="w-4 h-4 mr-2" />} Simpan Vendor
            </Button>
          </div>
        </form>
      </Card>

      <Card className="rounded-none border-border" data-testid="vendor-db-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">
          <Contact className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Vendors</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{vendors.length} vendor · klik untuk riwayat & surat jalan</div>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="vendor-db-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th></Th><Th>Vendor</Th><Th>Kontak PIC</Th><Th>Order</Th><Th>Total</Th><Th>Dibayar</Th><Th>Outstanding</Th><Th>Kirim (SJ)</Th>
              </tr>
            </thead>
            <tbody>
              {vendors.length === 0 && (
                <tr><td colSpan={8} className="px-6 py-10 text-center text-muted-foreground">Belum ada vendor.</td></tr>
              )}
              {vendors.map((v) => {
                const isOpen = !!expanded[v.name];
                return (
                  <React.Fragment key={v.name}>
                    <tr className="border-b border-border hover:bg-accent/40 cursor-pointer" onClick={() => toggle(v.name)} data-testid={`vendor-row-${v.name}`}>
                      <Td>{isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}</Td>
                      <Td className="font-semibold">{v.name}</Td>
                      <Td className="text-xs text-muted-foreground">{v.contact_pic || "—"}</Td>
                      <Td mono>{v.orders_count}</Td>
                      <Td mono>{fmtIDR(v.total_value)}</Td>
                      <Td mono className="text-[hsl(var(--success))]">{fmtIDR(v.total_paid)}</Td>
                      <Td mono className={v.outstanding > 0 ? "text-primary font-semibold" : "text-muted-foreground"}>
                        {v.outstanding > 0 ? fmtIDR(v.outstanding) : "LUNAS"}
                      </Td>
                      <Td mono>{v.shipment_count}</Td>
                    </tr>
                    {isOpen && (
                      <tr className="border-b border-border bg-accent/20">
                        <td colSpan={8} className="px-6 py-4 space-y-4">
                          <div className="text-xs text-muted-foreground"><b className="text-foreground">Alamat:</b> {v.address || "—"} · <b className="text-foreground">PIC:</b> {v.contact_pic || "—"}</div>

                          <div>
                            <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground mb-2">Riwayat Pekerjaan Celupan</div>
                            <table className="w-full text-xs" data-testid={`vendor-jobs-${v.name}`}>
                              <thead>
                                <tr className="text-muted-foreground font-mono">
                                  <th className="text-left py-1">Job #</th><th className="text-left py-1">Item · Kerja</th>
                                  <th className="text-right py-1">Kg</th><th className="text-right py-1">Total</th>
                                  <th className="text-right py-1">Outstanding</th><th className="text-center py-1">Status</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(v.jobs || []).length === 0 && <tr><td colSpan={6} className="py-2 text-center text-muted-foreground">Belum ada pekerjaan.</td></tr>}
                                {(v.jobs || []).map((j) => (
                                  <tr key={j.job_number} className="border-t border-border/60">
                                    <td className="py-1 font-mono font-bold">{j.job_number}</td>
                                    <td className="py-1">{j.color} {j.item_code} · {j.job_type}</td>
                                    <td className="py-1 text-right font-mono">{j.total_kg} kg</td>
                                    <td className="py-1 text-right font-mono">{fmtIDR(j.total)}</td>
                                    <td className={`py-1 text-right font-mono ${j.outstanding > 0 ? "text-primary font-semibold" : "text-[hsl(var(--success))]"}`}>{j.outstanding > 0 ? fmtIDR(j.outstanding) : "Lunas"}</td>
                                    <td className="py-1 text-center"><StatusPill status={j.status} /></td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>

                          <div>
                            <div className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground mb-2">Record Surat Jalan (kirim kain ke vendor)</div>
                            <table className="w-full text-xs" data-testid={`vendor-shipments-${v.name}`}>
                              <thead>
                                <tr className="text-muted-foreground font-mono">
                                  <th className="text-left py-1">Surat Jalan</th><th className="text-left py-1">Ref</th>
                                  <th className="text-right py-1">Roll</th><th className="text-right py-1">Kg</th><th className="text-left py-1">Tanggal</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(v.shipments || []).length === 0 && <tr><td colSpan={5} className="py-2 text-center text-muted-foreground">Belum ada pengiriman.</td></tr>}
                                {(v.shipments || []).map((s) => (
                                  <tr key={s.surat_jalan_no} className="border-t border-border/60">
                                    <td className="py-1 font-mono font-bold">{s.surat_jalan_no}</td>
                                    <td className="py-1 font-mono">{s.ref}</td>
                                    <td className="py-1 text-right font-mono">{s.roll_count}</td>
                                    <td className="py-1 text-right font-mono">{s.total_kg} kg</td>
                                    <td className="py-1 font-mono text-muted-foreground">{s.created_at ? new Date(s.created_at).toLocaleDateString("id-ID") : "—"}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function PageHeader({ title, sub }) {
  return (
    <div className="mb-8">
      <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">{title}</h1>
      <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">{sub}</div>
    </div>
  );
}
