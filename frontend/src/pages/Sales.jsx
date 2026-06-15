import React, { useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "../components/ui/select";
import { toast } from "sonner";
import { ShoppingCart, Loader2 } from "lucide-react";

const FABRICS = ["Cotton", "Polyester", "Rayon", "Linen", "Silk", "Denim"];
const COLORS = ["Ivory White", "Navy Blue", "Emerald Green", "Charcoal", "Burgundy", "Indigo"];

const fmt = (n) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n || 0);

export default function Sales({ activeSection }) {
  const { salesOrders, createSalesOrder } = useApp();
  const [form, setForm] = useState({
    customer: "", fabric_type: "Cotton", color: "Ivory White",
    quantity_rolls: "", unit_price: "",
  });
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    const qty = parseInt(form.quantity_rolls, 10);
    const price = parseFloat(form.unit_price);
    if (!form.customer.trim()) return toast.error("Customer name required");
    if (!qty || qty <= 0) return toast.error("Quantity must be > 0");
    if (!price || price <= 0) return toast.error("Unit price must be > 0");
    setSubmitting(true);
    try {
      await createSalesOrder({ ...form, quantity_rolls: qty, unit_price: price });
      toast.success(`Sales order created for ${form.customer}`);
      setForm({ customer: "", fabric_type: "Cotton", color: "Ivory White", quantity_rolls: "", unit_price: "" });
    } catch (e) {
      toast.error("Failed to create sales order");
    } finally {
      setSubmitting(false);
    }
  };

  const previewTotal = (parseInt(form.quantity_rolls || 0, 10) * parseFloat(form.unit_price || 0)) || 0;

  return (
    <div data-testid="sales-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          SALES DESK
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Meja Penjualan · Order Intake
        </div>
      </div>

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
            <FormField label="Customer" sub="Pelanggan" className="md:col-span-2 lg:col-span-1">
              <Input
                placeholder="e.g. PT Bumi Tekstil"
                value={form.customer}
                onChange={(e) => setForm({ ...form, customer: e.target.value })}
                className="rounded-none border-border"
                data-testid="input-customer"
              />
            </FormField>
            <FormField label="Fabric Type" sub="Jenis Kain">
              <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-sales-fabric"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {FABRICS.map((f) => <SelectItem key={f} value={f} className="rounded-none">{f}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
            <FormField label="Color" sub="Warna">
              <Select value={form.color} onValueChange={(v) => setForm({ ...form, color: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-sales-color"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {COLORS.map((c) => <SelectItem key={c} value={c} className="rounded-none">{c}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
            <FormField label="Quantity (Rolls)" sub="Jumlah">
              <Input
                type="number" min="1" placeholder="e.g. 25"
                value={form.quantity_rolls}
                onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-sales-qty"
              />
            </FormField>
            <FormField label="Unit Price (IDR)" sub="Harga Satuan">
              <Input
                type="number" min="0" step="1000" placeholder="e.g. 250000"
                value={form.unit_price}
                onChange={(e) => setForm({ ...form, unit_price: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-sales-price"
              />
            </FormField>
            <div className="flex flex-col gap-1.5">
              <Label className="font-semibold text-sm flex flex-col gap-0 leading-tight">
                <span>Total</span>
                <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">Total Pesanan</span>
              </Label>
              <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-semibold" data-testid="sales-preview-total">
                {fmt(previewTotal)}
              </div>
            </div>
            <div className="md:col-span-2 lg:col-span-3 flex justify-end">
              <Button
                type="submit"
                disabled={submitting}
                className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                data-testid="btn-create-order"
              >
                {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                Submit Order
                <span className="ml-2 text-[10px] tracking-[0.2em] uppercase opacity-70">Kirim Pesanan</span>
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Card className="rounded-none border-border" data-testid="sales-orders-card">
        <div className="px-6 py-4 border-b border-border">
          <div className="font-display font-bold tracking-tight">Sales Orders</div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Daftar Pesanan · {salesOrders.length} total</div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="sales-orders-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Item</Th><Th>Qty</Th><Th>Unit</Th><Th>Total</Th><Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {salesOrders.length === 0 && (
                <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">No orders yet.</td></tr>
              )}
              {salesOrders.map((o) => (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`order-row-${o.order_number}`}>
                  <Td mono className="font-semibold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td>{o.color} {o.fabric_type}</Td>
                  <Td mono>{o.quantity_rolls}</Td>
                  <Td mono>{fmt(o.unit_price)}</Td>
                  <Td mono className="font-semibold">{fmt(o.total)}</Td>
                  <Td>
                    <span className={`inline-flex items-center px-2 py-0.5 border font-mono text-[10px] tracking-[0.18em] uppercase ${
                      o.status === "fulfilled" ? "border-[hsl(var(--success))] text-[hsl(var(--success))]" : "border-[hsl(var(--warning))] text-[hsl(var(--warning))]"
                    }`}>{o.status}</span>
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

function FormField({ label, sub, children, className = "" }) {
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
function Th({ children }) {
  return <th className="text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold">{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
