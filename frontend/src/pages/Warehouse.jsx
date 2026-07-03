import React, { useEffect, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { ShipmentStatusPill, printSuratJalan, RollDetailDialog } from "../components/rollLabels";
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
  Warehouse as WarehouseIcon, Loader2, ScanLine, Truck, CheckCircle2,
  FileDown, PackageCheck, Boxes,
} from "lucide-react";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

export default function Warehouse({ activeSection }) {
  const { stock, inbound, salesOrders, shipments, createShipment, scanInRoll } = useApp();

  if (activeSection === "outbound-shipments") {
    return <OutboundView salesOrders={salesOrders} shipments={shipments} createShipment={createShipment} />;
  }

  return (
    <div data-testid="warehouse-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">WAREHOUSE</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Gudang · Scan QR per Roll · Detail Kiloan
        </div>
      </div>

      {(activeSection === "inbound-pending" || !activeSection) && (
        <InboundView inbound={inbound} scanInRoll={scanInRoll} />
      )}
      {activeSection === "in-stock" && <InStockView stock={stock} />}
    </div>
  );
}

/* ===================== INBOUND · scan roll one-by-one ===================== */
function InboundView({ inbound, scanInRoll }) {
  const [scan, setScan] = useState("");
  const [busy, setBusy] = useState(false);
  const [recent, setRecent] = useState([]); // session scans
  const inputRef = useRef(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  const totalPending = inbound.reduce((a, g) => a + g.roll_count, 0);
  const totalPendingKg = inbound.reduce((a, g) => a + g.total_kg, 0);

  const submitScan = async (e) => {
    e?.preventDefault();
    const code = scan.trim().toUpperCase();
    if (!code) return;
    setBusy(true);
    try {
      const roll = await scanInRoll(code);
      toast.success(`Diterima: ${roll.roll_code} · ${roll.weight_kg} kg`);
      setRecent((r) => [{ ...roll, _ts: Date.now() }, ...r].slice(0, 12));
      setScan("");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Roll tidak dikenal / sudah diterima");
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  };

  return (
    <>
      <Card className="rounded-none border-border mb-8" data-testid="pending-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <ScanLine className="w-4 h-4 text-[hsl(var(--warning))]" />
            <div>
              <div className="font-display font-bold tracking-tight">Inbound · Scan QR Roll</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                Scan tiap roll satu per satu untuk masuk gudang
              </div>
            </div>
          </div>
          <span className="font-mono text-[10px] tracking-[0.22em] uppercase border border-border px-2 py-1">
            {totalPending} roll · {totalPendingKg.toFixed(2)} kg menunggu
          </span>
        </div>

        <form onSubmit={submitScan} className="p-6 flex flex-col sm:flex-row gap-3 items-end border-b border-border">
          <div className="flex flex-col gap-1.5 flex-1 w-full">
            <Label className="font-semibold text-sm">Scan / Ketik Kode QR Roll</Label>
            <div className="relative">
              <ScanLine className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <Input
                ref={inputRef} value={scan}
                onChange={(e) => setScan(e.target.value.toUpperCase())}
                placeholder="mis. COT-NVY-202606251030-03"
                autoComplete="off" spellCheck={false}
                className="rounded-none border-border h-11 pl-9 font-mono uppercase tracking-wider"
                data-testid="roll-scan-input"
              />
            </div>
          </div>
          <Button type="submit" disabled={busy || !scan.trim()}
            className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground h-11 px-6"
            data-testid="roll-scan-btn">
            {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <PackageCheck className="w-4 h-4 mr-2" />}
            Terima Roll
          </Button>
        </form>

        {recent.length > 0 && (
          <div className="px-6 py-4 border-b border-border" data-testid="recent-scans">
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono mb-2">Baru saja diterima</div>
            <div className="flex flex-wrap gap-2">
              {recent.map((r) => (
                <span key={r.roll_code + r._ts} className="inline-flex items-center gap-2 border border-[hsl(var(--success))] text-[hsl(var(--success))] px-2 py-1 font-mono text-xs">
                  <CheckCircle2 className="w-3 h-3" /> {r.roll_code} · {r.weight_kg}kg
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="pending-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Code</Th><Th>Item</Th><Th>Rolls Awaiting</Th><Th>Total Kg</Th>
              </tr>
            </thead>
            <tbody>
              {inbound.length === 0 && (
                <tr><td colSpan={4} className="px-6 py-10 text-center text-muted-foreground">Tidak ada roll menunggu.</td></tr>
              )}
              {inbound.map((g) => (
                <tr key={g.item_code} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`pending-row-${g.item_code}`}>
                  <Td mono className="font-bold tracking-wider">{g.item_code}</Td>
                  <Td>{g.color} · {g.fabric_type} gsm</Td>
                  <Td mono className="text-base font-semibold">{g.roll_count}</Td>
                  <Td mono>{g.total_kg.toFixed(2)} kg</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}

/* ===================== IN STOCK · grouped + per-roll details ===================== */
function InStockView({ stock }) {
  const [detail, setDetail] = useState(null);
  const totalRolls = stock.reduce((a, g) => a + g.roll_count, 0);
  const totalKg = stock.reduce((a, g) => a + g.total_kg, 0);

  return (
    <Card className="rounded-none border-border" data-testid="instock-card">
      <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-3">
          <WarehouseIcon className="w-4 h-4 text-[hsl(var(--success))]" />
          <div>
            <div className="font-display font-bold tracking-tight">In Stock</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Stok Tersedia · {totalRolls} rolls · {totalKg.toFixed(2)} kg
            </div>
          </div>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="instock-table">
          <thead>
            <tr className="border-b border-border bg-accent/30">
              <Th>Code</Th><Th>Item</Th><Th>Rolls</Th><Th>Total Kg</Th><Th className="text-right">Detail</Th>
            </tr>
          </thead>
          <tbody>
            {stock.length === 0 && (
              <tr><td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">Belum ada stok.</td></tr>
            )}
            {stock.map((g) => (
              <tr key={g.item_code} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`instock-row-${g.item_code}`}>
                <Td mono className="font-bold">{g.item_code}</Td>
                <Td>{g.color} · {g.fabric_type} gsm</Td>
                <Td mono className="text-base font-semibold">{g.roll_count}</Td>
                <Td mono>{g.total_kg.toFixed(2)} kg</Td>
                <Td className="text-right">
                  <Button size="sm" variant="outline" className="rounded-none border-border h-8"
                    onClick={() => setDetail(g)} data-testid={`btn-details-${g.item_code}`}>
                    <Boxes className="w-3.5 h-3.5 mr-1.5" /> Lihat Roll
                  </Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <RollDetailDialog group={detail} open={!!detail} setOpen={(v) => !v && setDetail(null)} />
    </Card>
  );
}

/* ===================== OUTBOUND VIEW (scan / partial send) ===================== */
function OutboundView({ salesOrders, shipments, createShipment }) {
  const dr = useDateRange(7);
  const filteredOrders = dr.filter(salesOrders, "created_at");
  const orders = filteredOrders.filter((o) => o.total_rolls > 0 && o.shipment_status !== "complete");
  const completedOrders = filteredOrders.filter((o) => o.shipment_status === "complete");
  const [pickOpen, setPickOpen] = useState(false);
  const [picked, setPicked] = useState(null);
  const open = (o) => { setPicked(o); setPickOpen(true); };

  return (
    <div data-testid="outbound-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">OUTBOUND</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Pengiriman · Scan Roll · Partial / Full · Surat Jalan
        </div>
      </div>

      <Card className="rounded-none border-border mb-8" data-testid="outbound-pending-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">
          <Truck className="w-4 h-4 text-secondary" />
          <div>
            <div className="font-display font-bold tracking-tight">Orders to Ship</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              {orders.length} perlu kirim · {completedOrders.length} completed (in range)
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
                <Th>Order #</Th><Th>Customer</Th><Th>Rolls</Th><Th>Shipped</Th><Th>Total Kg</Th><Th>Status</Th><Th className="text-right">Action</Th>
              </tr>
            </thead>
            <tbody>
              {orders.length === 0 && (
                <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">Tidak ada order perlu kirim.</td></tr>
              )}
              {orders.map((o) => (
                <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`outbound-row-${o.order_number}`}>
                  <Td mono className="font-bold">{o.order_number}</Td>
                  <Td>{o.customer}</Td>
                  <Td mono>{o.total_rolls}</Td>
                  <Td mono className="text-[hsl(var(--success))]">{o.total_shipped}</Td>
                  <Td mono>{(o.total_kg ?? 0)} kg</Td>
                  <Td><ShipmentStatusPill status={o.shipment_status} /></Td>
                  <Td className="text-right">
                    <Button size="sm" onClick={() => open(o)}
                      className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground h-9"
                      data-testid={`btn-ship-${o.order_number}`}>
                      <ScanLine className="w-3.5 h-3.5 mr-2" /> Scan & Kirim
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
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Arsip Surat Jalan</div>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Order #</Th><Th>Customer</Th><Th>Kg</Th><Th className="text-right">Surat Jalan</Th>
              </tr>
            </thead>
            <tbody>
              {completedOrders.map((o) => {
                const oShip = shipments.filter((s) => s.order_id === o.id);
                return (
                  <tr key={o.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                    <Td mono className="font-bold">{o.order_number}</Td>
                    <Td>{o.customer}</Td>
                    <Td mono>{(o.total_kg ?? 0)} kg</Td>
                    <Td className="text-right">
                      <div className="flex justify-end gap-1 flex-wrap">
                        {oShip.length === 0 && <span className="text-[10px] font-mono text-muted-foreground">—</span>}
                        {oShip.map((s) => (
                          <Button key={s.id} size="sm" variant="outline" className="rounded-none border-border h-8"
                            onClick={() => printSuratJalan(s, o)} data-testid={`btn-print-sj-${s.surat_jalan_no}`}>
                            <FileDown className="w-3.5 h-3.5 mr-1.5" /> {s.surat_jalan_no}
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
      )}

      <OutboundDialog open={pickOpen} setOpen={setPickOpen}
        order={picked ? (salesOrders.find((x) => x.id === picked.id) || picked) : null}
        shipments={shipments}
        onShip={async (roll_codes) => {
          if (!picked) return;
          try {
            await createShipment({ order_id: picked.id, roll_codes });
            toast.success(`Surat Jalan dibuat (${roll_codes.length} roll)`);
            setPickOpen(false);
          } catch (err) {
            toast.error(err?.response?.data?.detail || "Gagal membuat Surat Jalan");
          }
        }} />
    </div>
  );
}

function OutboundDialog({ open, setOpen, order, shipments, onShip }) {
  const [selected, setSelected] = useState({});
  const [scan, setScan] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    if (open && order) { setSelected({}); setScan(""); setTimeout(() => inputRef.current?.focus(), 60); }
  }, [open, order?.id]); // eslint-disable-line

  if (!order) return <Dialog open={open} onOpenChange={setOpen}><DialogContent className="rounded-none border-border max-w-3xl" /></Dialog>;

  const items = order.items || [];
  const unshipped = items.filter((it) => !it.shipped);
  const byCode = Object.fromEntries(items.map((it) => [it.roll_code, it]));
  const orderShipments = shipments.filter((s) => s.order_id === order.id).sort((a, b) => a.batch_number - b.batch_number);

  const toggle = null;
  const onScan = (e) => {
    e?.preventDefault();
    const code = scan.trim().toUpperCase();
    if (!code) return;
    const it = byCode[code];
    if (!it) { toast.error(`${code} bukan bagian PO ${order.order_number}`); setScan(""); return; }
    if (it.shipped) { toast.warning(`${code} sudah dikirim`); setScan(""); return; }
    setSelected((s) => ({ ...s, [code]: true }));
    toast.success(`+ ${code}`);
    setScan(""); inputRef.current?.focus();
  };

  const chosen = unshipped.filter((it) => selected[it.roll_code]);
  const chosenKg = chosen.reduce((a, it) => a + (parseFloat(it.kg) || 0), 0);
  const willComplete = chosen.length === unshipped.length && unshipped.length > 0;

  const submit = async () => {
    if (chosen.length === 0) { toast.error("Pilih / scan minimal satu roll"); return; }
    setBusy(true);
    await onShip(chosen.map((it) => it.roll_code));
    setBusy(false);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-3xl" data-testid="outbound-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">Scan & Kirim · {order.order_number}</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            {order.customer} · {unshipped.length} roll belum dikirim · Batch #{orderShipments.length + 1} · partial diperbolehkan
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={onScan} className="flex gap-2 items-end">
          <div className="flex flex-col gap-1.5 flex-1">
            <Label className="font-semibold text-sm">Scan QR Roll dari PO ini</Label>
            <div className="relative">
              <ScanLine className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <Input ref={inputRef} value={scan} onChange={(e) => setScan(e.target.value.toUpperCase())}
                placeholder="scan kode roll" autoComplete="off" spellCheck={false}
                className="rounded-none border-border h-11 pl-9 font-mono uppercase tracking-wider" data-testid="outbound-scan-input" />
            </div>
          </div>
          <Button type="submit" className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground h-11 px-5" data-testid="outbound-scan-add">
            <CheckCircle2 className="w-4 h-4 mr-2" /> Pilih
          </Button>
        </form>

        <div className="border border-border" data-testid="outbound-roll-list">
          <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
            Roll di PO · SCAN QR untuk memilih (wajib scan, tidak bisa dicentang manual)
          </div>
          <ScrollArea className="max-h-[280px]">
            <ul className="divide-y divide-border">
              {items.map((it) => {
                const isSel = !!selected[it.roll_code];
                return (
                  <li key={it.roll_code}
                    className={`px-3 py-2 flex items-center gap-3 ${it.shipped ? "opacity-50" : ""}`}
                    data-testid={`outbound-item-${it.roll_code}`}>
                    <div className={`w-5 h-5 border flex items-center justify-center shrink-0 ${isSel ? "bg-primary border-primary" : "border-border"}`}>
                      {isSel && <CheckCircle2 className="w-3.5 h-3.5 text-primary-foreground" />}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="font-mono text-xs font-bold truncate">{it.roll_code}</div>
                      <div className="text-[11px] text-muted-foreground">{it.color} · {it.fabric_type} gsm · {it.kg} kg</div>
                    </div>
                    {it.shipped
                      ? <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-[hsl(var(--success))]">Shipped</span>
                      : isSel && <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-primary">Discan</span>}
                  </li>
                );
              })}
            </ul>
          </ScrollArea>
        </div>

        <div className="flex items-center justify-between text-sm font-mono">
          <span className="text-muted-foreground">Dipilih: <b className="text-foreground">{chosen.length}</b> roll · <b className="text-foreground">{chosenKg.toFixed(2)} kg</b></span>
          {willComplete && <span className="text-[hsl(var(--success))] flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5" /> Batch ini menyelesaikan PO</span>}
        </div>

        {orderShipments.length > 0 && (
          <div className="border border-border" data-testid="outbound-history">
            <div className="px-3 py-2 border-b border-border bg-accent/30 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">Batch sebelumnya</div>
            <ul className="divide-y divide-border">
              {orderShipments.map((s) => (
                <li key={s.id} className="px-3 py-2 flex items-center justify-between gap-2 text-sm">
                  <span className="font-mono font-bold">{s.surat_jalan_no}</span>
                  <span className="font-mono text-[11px] text-muted-foreground">Batch #{s.batch_number} · {s.items.reduce((a, b) => a + b.quantity_rolls, 0)} roll · {(s.total_kg ?? 0)} kg</span>
                  <Button size="sm" variant="outline" className="rounded-none border-border h-7" onClick={() => printSuratJalan(s, order)} data-testid={`btn-print-sj-${s.surat_jalan_no}`}>
                    <FileDown className="w-3 h-3 mr-1" /> Export
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Tutup</Button>
          <Button onClick={submit} disabled={chosen.length === 0 || busy}
            className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground" data-testid="btn-save-shipment">
            {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Truck className="w-4 h-4 mr-2" />}
            Buat Surat Jalan ({chosen.length})
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
