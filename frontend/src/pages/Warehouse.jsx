import React, { useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { toast } from "sonner";
import { Warehouse as WarehouseIcon, Loader2, ScanLine, Truck, PackageCheck, Boxes } from "lucide-react";
import { RollDetailDialog } from "../components/rollLabels";

const LANE = {
  "inbound-kain": { type: "kain", view: "inbound" }, "stock-kain": { type: "kain", view: "stock" },
  "outbound-kain": { type: "kain", view: "outbound" },
  "inbound-celupan": { type: "celupan", view: "inbound" }, "stock-celupan": { type: "celupan", view: "stock" },
  "outbound-celupan": { type: "celupan", view: "outbound" },
};

export default function Warehouse({ activeSection }) {
  const app = useApp();
  const lane = LANE[activeSection] || LANE["inbound-kain"];
  const { type, view } = lane;
  const label = type === "kain" ? "Kain" : "Celupan";

  return (
    <div data-testid="warehouse-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">GUDANG · {label.toUpperCase()}</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          {view === "inbound" ? "Scan Masuk" : view === "stock" ? "Stok Tersedia (+ terkunci)" : "Scan Keluar"} · {label}
        </div>
      </div>
      {view === "inbound" && <InboundView type={type} label={label} app={app} />}
      {view === "stock" && <StockView type={type} label={label} app={app} />}
      {view === "outbound" && <OutboundView type={type} label={label} app={app} />}
    </div>
  );
}

function InboundView({ type, label, app }) {
  const groups = type === "kain" ? app.inbound : app.celupanInbound;
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const scan = async (e) => {
    e.preventDefault();
    const rc = code.trim().toUpperCase();
    if (!rc) return;
    setBusy(true);
    try {
      const r = await app.scanInRoll(rc, type);
      toast.success(`Roll ${r.roll_code} masuk stok ${label}`);
      setCode("");
    } catch (err) { toast.error(err?.response?.data?.detail || "Scan gagal"); }
    finally { setBusy(false); }
  };
  return (
    <>
      <Card className="rounded-none border-border mb-8">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3"><ScanLine className="w-4 h-4 text-primary" />
          <div className="font-display font-bold tracking-tight">Scan Masuk {label}</div></div>
        <form onSubmit={scan} className="p-6 flex gap-3" data-testid="scanin-form">
          <Input value={code} onChange={(e) => setCode(e.target.value)} placeholder={`Scan / ketik kode roll ${label}`}
            className="rounded-none border-border font-mono" data-testid="scanin-input" autoFocus />
          <Button type="submit" disabled={busy} className="rounded-none bg-primary text-primary-foreground px-6" data-testid="scanin-submit">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Terima"}
          </Button>
        </form>
      </Card>
      <GroupGrid groups={groups} testid="inbound-grid" emptyText={`Tidak ada roll ${label} menunggu scan.`} />
    </>
  );
}

function StockView({ type, label, app }) {
  const groups = type === "kain" ? app.stock : app.celupanStock;
  const [group, setGroup] = useState(null);
  const [open, setOpen] = useState(false);
  const openRolls = (g) => { setGroup(g); setOpen(true); };
  return (
    <>
      <Card className="rounded-none border-border" data-testid="stock-card">
        <div className="px-6 py-4 border-b border-border flex items-center gap-3">{type === "kain" ? <WarehouseIcon className="w-4 h-4 text-primary" /> : <Boxes className="w-4 h-4 text-primary" />}
          <div className="font-display font-bold tracking-tight">Stok {label} · {groups.length} item</div></div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="stock-table">
            <thead><tr className="border-b border-border bg-accent/30">
              <Th>Code</Th><Th>Detail</Th><Th>Roll</Th><Th>Terkunci</Th><Th>Total Kg</Th><Th className="text-right">Aksi</Th>
            </tr></thead>
            <tbody>
              {groups.length === 0 && <tr><td colSpan={6} className="px-6 py-10 text-center text-muted-foreground">Stok kosong.</td></tr>}
              {groups.map((g) => (
                <tr key={g.item_code} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`stock-row-${g.item_code}`}>
                  <Td mono className="font-bold">{g.item_code}</Td>
                  <Td>{g.color ? `${g.color} · ` : ""}{g.operator} · {g.fabric_type} gsm{g.mesin ? ` · M${g.mesin}` : ""}</Td>
                  <Td mono className="font-semibold">{g.roll_count}</Td>
                  <Td mono className={g.reserved_count ? "text-[hsl(var(--warning))] font-semibold" : "text-muted-foreground"}>{g.reserved_count || 0}</Td>
                  <Td mono>{g.total_kg} kg</Td>
                  <Td className="text-right">
                    <Button size="sm" variant="outline" onClick={() => openRolls(g)} className="rounded-none border-border h-8" data-testid={`btn-details-${g.item_code}`}>Lihat Roll</Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <RollDetailDialog group={group} open={open} setOpen={setOpen} />
    </>
  );
}

function OutboundView({ type, label, app }) {
  const groups = type === "kain" ? app.kainOutbound : app.celupanOutbound;
  const destLabel = type === "kain" ? "Vendor" : "Customer";
  const [busyId, setBusyId] = useState(null);
  const ship = async (g) => {
    setBusyId(g.target_id);
    try {
      const r = await app.createShipment({ target_type: g.target_type, target_id: g.target_id });
      toast.success(`Terkirim ${r.surat_jalan_no} → ${destLabel} ${r.destination}`);
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal kirim"); }
    finally { setBusyId(null); }
  };
  return (
    <Card className="rounded-none border-border" data-testid="outbound-card">
      <div className="px-6 py-4 border-b border-border flex items-center gap-3"><Truck className="w-4 h-4 text-primary" />
        <div><div className="font-display font-bold tracking-tight">Scan Keluar {label} → {destLabel}</div>
        <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{groups.length} kiriman menunggu</div></div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="outbound-table">
          <thead><tr className="border-b border-border bg-accent/30">
            <Th>Ref</Th><Th>{destLabel}</Th><Th>Keterangan</Th><Th>Roll</Th><Th>Total Kg</Th><Th className="text-right">Aksi</Th>
          </tr></thead>
          <tbody>
            {groups.length === 0 && <tr><td colSpan={6} className="px-6 py-10 text-center text-muted-foreground">Tidak ada roll terkunci untuk dikirim.</td></tr>}
            {groups.map((g) => (
              <tr key={g.target_id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`outbound-row-${g.ref}`}>
                <Td mono className="font-bold">{g.ref}</Td>
                <Td>{g.destination}</Td>
                <Td className="text-xs text-muted-foreground">{g.label}</Td>
                <Td mono className="font-semibold">{g.roll_count}</Td>
                <Td mono>{g.total_kg} kg</Td>
                <Td className="text-right">
                  <Button size="sm" disabled={busyId === g.target_id} onClick={() => ship(g)}
                    className="rounded-none bg-primary text-primary-foreground h-8" data-testid={`btn-ship-${g.ref}`}>
                    {busyId === g.target_id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <><PackageCheck className="w-3.5 h-3.5 mr-1.5" /> Kirim Semua</>}
                  </Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function GroupGrid({ groups, testid, emptyText }) {
  const [group, setGroup] = useState(null);
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4" data-testid={testid}>
        {groups.length === 0 && <div className="col-span-full text-center text-muted-foreground py-10 border border-dashed border-border">{emptyText}</div>}
        {groups.map((g) => (
          <Card key={g.item_code} className="rounded-none border-border p-4" data-testid={`inbound-card-${g.item_code}`}>
            <div className="font-mono font-bold">{g.item_code}</div>
            <div className="text-xs text-muted-foreground mb-2">{g.color ? `${g.color} · ` : ""}{g.operator} · {g.fabric_type} gsm{g.mesin ? ` · M${g.mesin}` : ""}</div>
            <div className="flex items-center justify-between">
              <div className="font-mono text-sm">{g.roll_count} roll · {g.total_kg} kg</div>
              <Button size="sm" variant="outline" onClick={() => { setGroup(g); setOpen(true); }} className="rounded-none border-border h-8" data-testid={`btn-view-${g.item_code}`}>Lihat</Button>
            </div>
          </Card>
        ))}
      </div>
      <RollDetailDialog group={group} open={open} setOpen={setOpen} />
    </>
  );
}

function Th({ children, className = "" }) { return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>; }
function Td({ children, mono, className = "" }) { return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>; }
