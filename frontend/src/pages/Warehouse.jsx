import React, { useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { ScrollArea } from "../components/ui/scroll-area";
import { toast } from "sonner";
import {
  Warehouse as WarehouseIcon, PackageCheck, Loader2, Boxes, ScanLine, Truck,
  ArrowRight, CheckCircle2, AlertCircle, X, Plus, FileDown, History,
} from "lucide-react";
import { decodeItemCode, ITEM_CODE_PATTERN } from "../lib/itemCode";
import { fmtIDR } from "../lib/payment.jsx";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

/* =================================================================
   WAREHOUSE
   - Inbound (scan-in): per pending stock item, dialog requires item-code
     scan + actual received qty
   - In-Stock listing
   - Outbound (scan-out): pick a sales order → scan barcodes from its line
     items → save → batch shipment + surat jalan
================================================================= */
export default function Warehouse({ activeSection }) {
  const { stock, approveStock, salesOrders, shipments, createShipment } = useApp();

  const pending = stock.filter((s) => s.status === "pending");
  const inStock = stock.filter((s) => s.status === "in_stock");

  // --- Inbound scan dialog ---
  const [inDlg, setInDlg] = useState(false);
  const [inStockItem, setInStockItem] = useState(null);

  const openInbound = (item) => { setInStockItem(item); setInDlg(true); };

  if (activeSection === "outbound-shipments") {
    return (
      <OutboundView
        salesOrders={salesOrders}
        shipments={shipments}
        createShipment={createShipment}
      />
    );
  }

  return (
    <div data-testid="warehouse-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">WAREHOUSE</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Gudang · Scan-In · Scan-Out · Stok
        </div>
      </div>

      {(activeSection === "inbound-pending" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="pending-card">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <ScanLine className="w-4 h-4 text-[hsl(var(--warning))]" />
              <div>
                <div className="font-display font-bold tracking-tight">Inbound · Scan In</div>
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                  Penerimaan · Scan kode barang & isi qty
                </div>
              </div>
            </div>
            <span className="font-mono text-[10px] tracking-[0.22em] uppercase border border-border px-2 py-1">{pending.length} pending</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="pending-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Code</Th><Th>Item</Th><Th>Expected Qty</Th><Th>Arrived</Th><Th className="text-right">Action</Th>
                </tr>
              </thead>
              <tbody>
                {pending.length === 0 && (
                  <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">No items waiting.</td></tr>
                )}
                {pending.map((s) => (
                  <tr key={s.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`pending-row-${s.id}`}>
                    <Td mono className="font-bold tracking-wider">{s.item_code}</Td>
                    <Td>{s.color} {s.fabric_type}</Td>
                    <Td mono className="text-base font-semibold">{s.quantity_rolls}</Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {new Date(s.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}
                    </Td>
                    <Td className="text-right">
                      <Button size="sm" onClick={() => openInbound(s)}
                        className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground h-9"
                        data-testid={`btn-scan-${s.id}`}>
                        <ScanLine className="w-3.5 h-3.5 mr-2" /> Scan & Receive
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {activeSection === "in-stock" && (
        <Card className="rounded-none border-border" data-testid="instock-card">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <WarehouseIcon className="w-4 h-4 text-[hsl(var(--success))]" />
              <div>
                <div className="font-display font-bold tracking-tight">In Stock</div>
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                  Stok Tersedia · Total {inStock.reduce((a, b) => a + (b.received_qty || b.quantity_rolls), 0)} rolls
                </div>
              </div>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="instock-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Code</Th><Th>Item</Th><Th>Rolls</Th><Th>Approved</Th>
                </tr>
              </thead>
              <tbody>
                {inStock.length === 0 && (
                  <tr><td colSpan={4} className="px-6 py-10 text-center text-muted-foreground">Nothing in stock yet.</td></tr>
                )}
                {inStock.map((s) => (
                  <tr key={s.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                    <Td mono className="font-bold">{s.item_code}</Td>
                    <Td>{s.color} {s.fabric_type}</Td>
                    <Td mono className="text-base font-semibold">{s.received_qty || s.quantity_rolls}</Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {s.approved_at ? new Date(s.approved_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" }) : "—"}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <InboundScanDialog
        open={inDlg} setOpen={setInDlg}
        item={inStockItem}
        onConfirm={async ({ item_code, received_qty }) => {
          try {
            await approveStock(inStockItem.id, { item_code, received_qty });
            toast.success(`Received ${received_qty} of ${item_code}`);
            setInDlg(false);
          } catch (err) {
            toast.error(err?.response?.data?.detail || "Failed to receive");
          }
        }}
      />
    </div>
  );
}

/* ===================== Inbound Scan Dialog ===================== */
function InboundScanDialog({ open, setOpen, item, onConfirm }) {
  const [scan, setScan] = useState("");
  const [qty, setQty] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    if (open) {
      setScan(""); setQty(item?.quantity_rolls?.toString() || "");
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open, item]);

  const decoded = useMemo(() => decodeItemCode(scan), [scan]);
  const expected = item?.item_code || "";
  // Match if scan equals the expected stock code (works for both built-in catalog
  // codes AND custom codes like SYN-PUT registered by the production team).
  const isValidFormat = /^[A-Z0-9]{2,5}-[A-Z0-9]{2,5}$/.test(scan);
  const codeMatch = !!scan && isValidFormat && scan === expected;

  // Auto-confirm visual when full code typed
  const onScanChange = (e) => {
    const v = e.target.value.toUpperCase().trim();
    setScan(v);
  };

  const submit = async (e) => {
    e?.preventDefault();
    if (!codeMatch) { toast.error(`Scanned code must match ${expected}`); return; }
    const n = parseInt(qty, 10);
    if (!n || n <= 0) { toast.error("Quantity must be greater than 0"); return; }
    setBusy(true);
    await onConfirm({ item_code: scan, received_qty: n });
    setBusy(false);
  };

  if (!item) return null;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-md" data-testid="inbound-scan-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">Scan Incoming Item</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            Scan Barang Masuk · Expected {expected}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <ScanRow scan={scan} onChange={onScanChange} inputRef={inputRef} decoded={decoded} expected={expected} />

          {codeMatch && (
            <div className="border border-[hsl(var(--success))] bg-[hsl(var(--success))]/10 p-3 font-mono text-xs" data-testid="scan-match-info">
              <div className="flex items-center gap-2 text-[hsl(var(--success))] font-bold mb-1">
                <CheckCircle2 className="w-3.5 h-3.5" /> ITEM MATCHED · Auto-Filled
              </div>
              <div>Fabric: <b>{item.fabric_type}</b></div>
              <div>Color: <b>{item.color}</b></div>
              <div>Item code: <b>{expected}</b></div>
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
              <span>Quantity Received (Rolls)</span>
              <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">
                Jumlah Diterima · max {Math.max(0, (item.quantity_rolls || 0) - (item.received_qty || 0))} rolls
              </span>
            </Label>
            <Input type="number" min="1"
              max={Math.max(1, (item.quantity_rolls || 0) - (item.received_qty || 0))}
              value={qty} onChange={(e) => setQty(e.target.value)}
              className="rounded-none border-border font-mono h-11 text-lg"
              data-testid="inbound-qty" required />
            <div className="text-[10px] font-mono tracking-[0.18em] uppercase text-muted-foreground">
              Production done so far: {item.quantity_rolls} · already received: {item.received_qty || 0}
            </div>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={!codeMatch || busy}
              className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
              data-testid="inbound-confirm">
              {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
              <PackageCheck className="w-4 h-4 mr-2" /> Add to Stock
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/* ===================== ScanRow (re-used) ===================== */
function ScanRow({ scan, onChange, inputRef, decoded, expected, label = "Scan Barcode / Type Item Code", sub = "Scan kode barang" }) {
  const status = !scan
    ? "idle"
    : decoded
      ? (expected ? (decoded.item_code === expected ? "match" : "mismatch") : "valid")
      : "invalid";
  const colors = {
    idle:     "border-border",
    valid:    "border-[hsl(var(--success))]",
    match:    "border-[hsl(var(--success))]",
    mismatch: "border-primary",
    invalid:  "border-[hsl(var(--warning))]",
  };
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
        <span>{label}</span>
        <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">{sub}</span>
      </Label>
      <div className="relative">
        <ScanLine className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input
          ref={inputRef}
          value={scan}
          onChange={onChange}
          placeholder="e.g. COT-IVO"
          autoComplete="off"
          spellCheck={false}
          className={`rounded-none ${colors[status]} h-11 pl-9 font-mono uppercase tracking-wider text-lg`}
          data-testid="scan-input"
        />
      </div>
      {status === "invalid" && <p className="text-xs text-[hsl(var(--warning))] font-mono">Invalid item code. Format: FFF-CCC (e.g. COT-IVO)</p>}
      {status === "mismatch" && <p className="text-xs text-primary font-mono">Code mismatch — expected {expected}</p>}
    </div>
  );
}

/* ===================== OUTBOUND VIEW ===================== */
function OutboundView({ salesOrders, shipments, createShipment }) {
  const dr = useDateRange(7);
  const filteredOrders = dr.filter(salesOrders, "created_at");
  const orders = filteredOrders.filter((o) => o.shipment_status !== "complete");
  const completedOrders = filteredOrders.filter((o) => o.shipment_status === "complete");

  const [pickOpen, setPickOpen] = useState(false);
  const [picked, setPicked] = useState(null);

  const open = (o) => { setPicked(o); setPickOpen(true); };

  return (
    <div data-testid="outbound-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">OUTBOUND</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Pengiriman · Scan-Out berbasis PO Penjualan
        </div>
      </div>

      <Card className="rounded-none border-border mb-8" data-testid="outbound-pending-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">
          <Truck className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Sales Orders to Ship</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Daftar PO · {orders.length} need shipment · {completedOrders.length} completed (in range)
            </div>
          </div>
        </div>
        <div className="px-6 pt-4">
          <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="outbound-date-filter" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="outbound-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Lines</Th><Th>Total Rolls</Th><Th>Shipped</Th><Th>Status</Th><Th className="text-right">Action</Th>
              </tr>
            </thead>
            <tbody>
              {orders.length === 0 && (
                <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">All orders fully shipped.</td></tr>
              )}
              {orders.map((o) => (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`outbound-row-${o.order_number}`}>
                  <Td mono className="font-bold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{o.items.length}</Td>
                  <Td mono>{o.total_rolls}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{o.total_shipped}</Td>
                  <Td><ShipmentStatusPill status={o.shipment_status} /></Td>
                  <Td className="text-right">
                    <Button size="sm" onClick={() => open(o)} className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground h-9"
                      data-testid={`btn-ship-${o.order_number}`}>
                      <ScanLine className="w-3.5 h-3.5 mr-2" /> Scan & Ship
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {completedOrders.length > 0 && (
        <Card className="rounded-none border-border" data-testid="outbound-completed-card">
          <div className="px-6 py-4 border-b border-border">
            <div className="font-display font-bold tracking-tight">Completed Shipments · Surat Jalan Archive</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Arsip Surat Jalan
            </div>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Status</Th><Th className="text-right">Surat Jalan</Th>
              </tr>
            </thead>
            <tbody>
              {completedOrders.map((o) => (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                  <Td mono className="font-bold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td><ShipmentStatusPill status={o.shipment_status} /></Td>
                  <Td className="text-right">
                    <Button size="sm" variant="outline" className="rounded-none border-border h-8"
                      onClick={() => open(o)}
                      data-testid={`btn-view-shipments-${o.order_number}`}>
                      <History className="w-3.5 h-3.5 mr-1.5" /> View / Print
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <OutboundDialog
        open={pickOpen} setOpen={setPickOpen} order={picked} shipments={shipments}
        onShip={async (lines) => {
          if (!picked) return;
          try {
            await createShipment({ order_id: picked.id, items: lines });
            toast.success(`Shipment recorded for ${picked.order_number}`);
            setPickOpen(false);
          } catch (err) {
            toast.error(err?.response?.data?.detail || "Failed to create shipment");
          }
        }}
      />
    </div>
  );
}

/* ===================== OUTBOUND DIALOG ===================== */
function OutboundDialog({ open, setOpen, order, shipments, onShip }) {
  // batch shipment state: { [item_code]: scanned_qty }
  const [batch, setBatch] = useState({});
  const [scan, setScan] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    if (open && order) {
      setBatch({}); setScan("");
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open, order]);

  const orderShipments = useMemo(
    () => shipments.filter((s) => s.order_id === order?.id).sort((a, b) => a.batch_number - b.batch_number),
    [shipments, order]
  );

  if (!order) return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-3xl" />
    </Dialog>
  );

  const remainingMap = Object.fromEntries(
    order.items.map((it) => [it.item_code, Math.max(0, it.quantity_rolls - (it.shipped_rolls || 0))])
  );

  const onScanChange = (e) => {
    const v = e.target.value.toUpperCase().trim();
    setScan(v);
    if (ITEM_CODE_PATTERN.test(v)) {
      const target = order.items.find((it) => it.item_code === v);
      if (!target) {
        toast.error(`${v} is not part of ${order.order_number}`);
        setScan("");
        return;
      }
      const already = batch[v] || 0;
      const max = remainingMap[v];
      if (already >= max) {
        toast.warning(`${v} already at max (${max}) on this batch`);
        setScan("");
        return;
      }
      setBatch((b) => ({ ...b, [v]: (b[v] || 0) + 1 }));
      setScan("");
    }
  };

  const setQty = (code, qty) => {
    const q = Math.max(0, Math.min(parseInt(qty || 0, 10), remainingMap[code] || 0));
    setBatch((b) => ({ ...b, [code]: q }));
  };
  const removeLine = (code) => setBatch((b) => { const n = { ...b }; delete n[code]; return n; });

  const lines = Object.entries(batch).filter(([, q]) => q > 0).map(([item_code, quantity_rolls]) => ({ item_code, quantity_rolls }));
  const totalScanned = lines.reduce((a, l) => a + l.quantity_rolls, 0);

  const submit = async () => {
    if (lines.length === 0) { toast.error("Scan at least one item"); return; }
    setBusy(true);
    await onShip(lines);
    setBusy(false);
  };

  const willBeComplete = order.items.every((it) => (it.shipped_rolls || 0) + (batch[it.item_code] || 0) >= it.quantity_rolls);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-4xl" data-testid="outbound-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">
            Scan & Ship · {order.order_number}
          </DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            {order.customer} · {order.items.length} line(s) · Batch #{orderShipments.length + 1}
          </DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* LEFT: scan + lines */}
          <div className="flex flex-col gap-4">
            <ScanRow
              scan={scan} onChange={onScanChange} inputRef={inputRef}
              decoded={decodeItemCode(scan)} expected={null}
              label="Scan items from this PO"
              sub="Hanya barang yang ada di PO ini"
            />
            <div className="border border-border" data-testid="po-lines-list">
              <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
                PO Lines · Max per Line
              </div>
              <ul className="divide-y divide-border">
                {order.items.map((it) => {
                  const inBatch = batch[it.item_code] || 0;
                  const max = remainingMap[it.item_code];
                  const filled = inBatch >= max && max > 0;
                  return (
                    <li key={it.item_code} className="p-3 flex items-center gap-3" data-testid={`po-line-${it.item_code}`}>
                      <div className="w-20 font-mono font-bold tracking-wider text-sm">{it.item_code}</div>
                      <div className="flex-1 min-w-0">
                        <div className="text-sm">{it.color} {it.fabric_type}</div>
                        <div className="text-[10px] font-mono text-muted-foreground tracking-[0.18em] uppercase">
                          {it.shipped_rolls || 0}/{it.quantity_rolls} shipped · {max} remaining
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        <Button type="button" size="icon" variant="outline" className="h-7 w-7 rounded-none"
                          onClick={() => setQty(it.item_code, Math.max(0, inBatch - 1))} disabled={inBatch === 0}>
                          <X className="w-3 h-3" />
                        </Button>
                        <Input type="number" min="0" max={max}
                          value={inBatch} onChange={(e) => setQty(it.item_code, e.target.value)}
                          className="rounded-none border-border w-14 h-7 text-center font-mono"
                          data-testid={`qty-${it.item_code}`} />
                        <Button type="button" size="icon" variant="outline" className="h-7 w-7 rounded-none"
                          onClick={() => setQty(it.item_code, Math.min(max, inBatch + 1))} disabled={inBatch >= max}>
                          <Plus className="w-3 h-3" />
                        </Button>
                      </div>
                      {filled && <CheckCircle2 className="w-4 h-4 text-[hsl(var(--success))]" />}
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>

          {/* RIGHT: batch summary + existing shipments */}
          <div className="flex flex-col gap-4">
            <Card className="rounded-none border-border" data-testid="batch-summary">
              <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
                Current Batch · Will Print Surat Jalan #{orderShipments.length + 1}
              </div>
              {lines.length === 0 ? (
                <div className="px-3 py-6 text-center text-muted-foreground text-sm">Nothing scanned yet.</div>
              ) : (
                <ul className="divide-y divide-border">
                  {lines.map((l) => (
                    <li key={l.item_code} className="px-3 py-2 flex items-center justify-between gap-2 text-sm">
                      <span className="font-mono font-bold">{l.item_code}</span>
                      <span className="font-mono">{l.quantity_rolls} rolls</span>
                      <button type="button" onClick={() => removeLine(l.item_code)} className="text-primary"><X className="w-3.5 h-3.5" /></button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="px-3 py-2 border-t border-border flex items-center justify-between text-sm">
                <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Total Rolls</span>
                <span className="font-mono font-bold text-base">{totalScanned}</span>
              </div>
              {willBeComplete && totalScanned > 0 && (
                <div className="px-3 py-2 border-t border-border bg-[hsl(var(--success))]/10 text-[hsl(var(--success))] text-xs font-mono flex items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5" /> This batch will COMPLETE the PO
                </div>
              )}
            </Card>

            <ShipmentHistory shipments={orderShipments} order={order} />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Close</Button>
          <Button
            onClick={submit}
            disabled={lines.length === 0 || busy}
            className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
            data-testid="btn-save-shipment"
          >
            {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
            <Truck className="w-4 h-4 mr-2" /> Save Shipment Batch
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ===================== Shipment History (with Surat Jalan print) ===================== */
function ShipmentHistory({ shipments, order }) {
  if (!shipments.length) {
    return (
      <Card className="rounded-none border-border p-4 text-sm text-muted-foreground" data-testid="no-shipments">
        No shipments yet for this PO.
      </Card>
    );
  }
  return (
    <Card className="rounded-none border-border" data-testid="shipment-history">
      <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
        Previous Batches · Surat Jalan
      </div>
      <ScrollArea className="max-h-[180px]">
        <ul className="divide-y divide-border">
          {shipments.map((s) => (
            <li key={s.id} className="px-3 py-2 flex items-center justify-between gap-2 text-sm">
              <div className="flex flex-col leading-tight">
                <span className="font-mono font-bold">{s.surat_jalan_no}</span>
                <span className="font-mono text-[10px] text-muted-foreground tracking-[0.18em] uppercase">
                  Batch #{s.batch_number} · {s.items.reduce((a, b) => a + b.quantity_rolls, 0)} rolls · {new Date(s.created_at).toLocaleDateString("en-GB")}
                </span>
              </div>
              <Button size="sm" variant="outline" className="rounded-none border-border h-7"
                onClick={() => printSuratJalan(s, order)}
                data-testid={`btn-print-sj-${s.surat_jalan_no}`}>
                <FileDown className="w-3.5 h-3.5 mr-1.5" /> Export
              </Button>
            </li>
          ))}
        </ul>
      </ScrollArea>
    </Card>
  );
}

function ShipmentStatusPill({ status }) {
  const map = {
    pending:      { txt: "Pending",       cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]" },
    partial_send: { txt: "Partial Send",  cls: "border-secondary text-secondary" },
    complete:     { txt: "Complete",      cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
  };
  const m = map[status] || { txt: status, cls: "border-border text-muted-foreground" };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 border ${m.cls} font-mono text-[10px] tracking-[0.18em] uppercase`}>{m.txt}</span>
  );
}

/* Print Surat Jalan in a new window — print-ready HTML. */
function printSuratJalan(shipment, order) {
  const w = window.open("", "_blank", "width=900,height=1000");
  if (!w) return;
  const rows = shipment.items.map((it, i) => `
    <tr>
      <td>${i + 1}</td>
      <td class="mono"><b>${it.item_code}</b></td>
      <td>${it.color} ${it.fabric_type}</td>
      <td class="num">${it.quantity_rolls}</td>
      <td>rolls</td>
    </tr>`).join("");
  const total = shipment.items.reduce((a, b) => a + b.quantity_rolls, 0);
  w.document.write(`<!DOCTYPE html><html><head><title>${shipment.surat_jalan_no}</title>
    <style>
      body { font-family: 'Helvetica Neue', Arial, sans-serif; padding: 28px; color: #111; }
      .header { display:flex; justify-content:space-between; align-items:start; border-bottom:2px solid #111; padding-bottom:12px; }
      .brand { font-weight:900; letter-spacing:-0.04em; font-size:28px; }
      .meta { font-family:'Courier New',monospace; font-size:11px; text-transform:uppercase; letter-spacing:0.18em; color:#444; text-align:right; }
      h2 { font-weight:900; letter-spacing:-0.03em; font-size:32px; margin: 18px 0 6px; }
      .sub { font-family:'Courier New',monospace; font-size:11px; text-transform:uppercase; letter-spacing:0.22em; color:#666; }
      .info { display:grid; grid-template-columns:1fr 1fr; gap:18px; margin-top:18px; border-top:1px solid #ddd; border-bottom:1px solid #ddd; padding:12px 0; }
      .info b { display:block; font-size:10px; letter-spacing:0.22em; text-transform:uppercase; color:#666; margin-bottom:4px; }
      table { width:100%; border-collapse:collapse; margin-top:18px; }
      th, td { padding:10px 8px; border-bottom:1px solid #ddd; text-align:left; }
      th { background:#f5f5f5; font-size:10px; letter-spacing:0.2em; text-transform:uppercase; color:#444; }
      .mono { font-family:'Courier New', monospace; }
      .num { font-family:'Courier New', monospace; text-align:right; font-weight:bold; }
      .total { display:flex; justify-content:flex-end; gap:24px; margin-top:6px; font-family:'Courier New',monospace; }
      .sigs { display:grid; grid-template-columns:repeat(3,1fr); gap:24px; margin-top:60px; text-align:center; font-size:11px; letter-spacing:0.2em; text-transform:uppercase; color:#444; }
      .sigline { border-top:1px solid #111; padding-top:6px; margin-top:60px; }
      @media print { .noprint { display:none; } }
    </style></head><body>
    <div class="header">
      <div>
        <div class="brand">TEXTILA</div>
        <div class="sub">PT TEXTILA INDONESIA</div>
      </div>
      <div class="meta">${new Date().toLocaleString("en-GB")}<br/>${shipment.surat_jalan_no}</div>
    </div>
    <h2>SURAT JALAN</h2>
    <div class="sub">Delivery Note · Batch #${shipment.batch_number}</div>
    <div class="info">
      <div><b>Customer · Pelanggan</b>${shipment.customer}</div>
      <div><b>Sales Order · No. PO</b>${shipment.order_number}</div>
      <div><b>Surat Jalan No.</b>${shipment.surat_jalan_no}</div>
      <div><b>Date · Tanggal</b>${new Date(shipment.created_at).toLocaleDateString("en-GB", { dateStyle: "long" })}</div>
    </div>
    <table>
      <thead><tr><th>#</th><th>Item Code</th><th>Description</th><th>Qty</th><th>Unit</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="total"><span>TOTAL</span> <span><b>${total}</b> rolls</span></div>
    <div class="sigs">
      <div class="sigline">Issued By · Warehouse</div>
      <div class="sigline">Driver · Sopir</div>
      <div class="sigline">Received By · Penerima</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin-top:30px; padding:10px 20px; font-weight:700;">Print Surat Jalan</button>
    <script>setTimeout(() => window.print(), 400);</script>
    </body></html>`);
  w.document.close();
}

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}

// keep linter happy
export { ShipmentStatusPill, printSuratJalan, fmtIDR, AlertCircle, ArrowRight };
