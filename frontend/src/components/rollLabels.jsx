import React, { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import Barcode from "react-barcode";
import { Button } from "./ui/button";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "./ui/dialog";
import { ScrollArea } from "./ui/scroll-area";
import { QrCode, Printer, Barcode as BarcodeIcon, Lock } from "lucide-react";

export const ROLL_CODE_PATTERN = /^[A-Z0-9]{2,5}-[A-Z0-9]{2,5}-[A-Z0-9]{2,5}-\d{12}-\d{2,}$/;

export function ShipmentStatusPill({ status }) {
  const map = {
    pending: { txt: "Pending", cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]" },
    partial_send: { txt: "Partial Send", cls: "border-secondary text-secondary" },
    complete: { txt: "Complete", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
  };
  const m = map[status] || { txt: status, cls: "border-border text-muted-foreground" };
  return <span className={`inline-flex items-center px-2 py-0.5 border ${m.cls} font-mono text-[10px] tracking-[0.18em] uppercase`}>{m.txt}</span>;
}

/* Print a single roll label (QR or Barcode) */
export function printRollLabel(roll, group, codeType = "qr") {
  const w = window.open("", "_blank", "width=480,height=640");
  if (!w) return;
  const host = codeType === "qr" ? ".qr-host" : ".bc-host";
  const svg = document.querySelector(`[data-testid="roll-card-${roll.roll_code}"] ${host} svg`);
  const code = svg ? svg.outerHTML : "";
  const gram = group ? group.fabric_type : roll.fabric_type;
  w.document.write(`<!DOCTYPE html><html><head><title>${roll.roll_code}</title>
    <style>
      body{font-family:'Courier New',monospace;padding:8mm;color:#111}
      .wrap{border:2px solid #111;padding:6mm;text-align:center}
      h1{font-family:Helvetica,Arial,sans-serif;font-weight:900;letter-spacing:-.04em;font-size:20px;margin:0 0 4mm}
      .code{font-size:16px;font-weight:900;letter-spacing:.04em;word-break:break-all;margin:4mm 0}
      .kg{font-size:34px;font-weight:900;margin:2mm 0}
      .kv{font-size:12px;margin:2px 0}
      .qr{display:flex;justify-content:center;margin:4mm 0}
      .qr svg{max-width:100%}
      @media print{.noprint{display:none}}
    </style></head><body>
    <div class="wrap">
      <h1>TWIN TEXTIL</h1>
      <div class="qr">${code}</div>
      <div class="code">${roll.roll_code}</div>
      <div class="kv"><b>${roll.color} · ${gram} gsm</b></div>
      <div class="kg">${roll.weight_kg} kg</div>
      <div class="kv">CV TWIN TEXTIL</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin:8mm auto;display:block;padding:10px 20px;font-weight:700">Print</button>
    <script>setTimeout(()=>window.print(),400)<\/script>
    </body></html>`);
  w.document.close();
}

/* Print ALL roll labels of a group in one sheet (QR grid or Barcode list) */
export function printAllRolls(group, codeType = "qr") {
  const w = window.open("", "_blank", "width=1000,height=1200");
  if (!w) return;
  const host = codeType === "qr" ? ".qr-host" : ".bc-host";
  const cards = group.rolls.map((r) => {
    const svg = document.querySelector(`[data-testid="roll-card-${r.roll_code}"] ${host} svg`);
    const code = svg ? svg.outerHTML : "";
    return `<div class="label">
      <div class="qr">${code}</div>
      <div class="code">${r.roll_code}</div>
      <div class="kv"><b>${group.color} · ${group.fabric_type} gsm</b></div>
      <div class="kg">${r.weight_kg} kg</div>
    </div>`;
  }).join("");
  const cols = codeType === "qr" ? 3 : 2;
  const label = codeType === "qr" ? "QR" : "Barcode";
  w.document.write(`<!DOCTYPE html><html><head><title>${label} ${group.item_code} (${group.roll_count})</title>
    <style>
      body{font-family:'Courier New',monospace;padding:8mm;color:#111}
      .head{font-family:Helvetica,Arial,sans-serif;font-weight:900;letter-spacing:-.03em;font-size:18px;margin-bottom:6mm}
      .grid{display:grid;grid-template-columns:repeat(${cols},1fr);gap:6mm}
      .label{border:2px solid #111;padding:4mm;text-align:center;break-inside:avoid}
      .qr{display:flex;justify-content:center;margin:2mm 0}
      .qr svg{max-width:100%}
      .code{font-size:11px;font-weight:900;letter-spacing:.02em;word-break:break-all;margin:2mm 0}
      .kg{font-size:22px;font-weight:900;margin:1mm 0}
      .kv{font-size:11px}
      @media print{.noprint{display:none}}
    </style></head><body>
    <div class="head">TWIN TEXTIL · ${group.item_code} · ${group.color} · ${group.fabric_type} gsm · ${group.roll_count} roll</div>
    <div class="grid">${cards}</div>
    <button class="noprint" onclick="window.print()" style="margin:8mm 0;padding:10px 20px;font-weight:700">Print Semua</button>
    <script>setTimeout(()=>window.print(),500)<\/script>
    </body></html>`);
  w.document.close();
}

/* Print Surat Jalan with per-roll weight detail */
export function printSuratJalan(shipment, order) {
  const w = window.open("", "_blank", "width=900,height=1000");
  if (!w) return;
  let idx = 0;
  const rows = shipment.items.map((it) => {
    idx += 1;
    const header = `
      <tr>
        <td>${idx}</td>
        <td class="mono"><b>${it.item_code}</b></td>
        <td>${it.color} · ${it.fabric_type} gsm</td>
        <td class="num">${it.quantity_rolls}</td>
        <td class="num">${(it.total_kg ?? 0)} kg</td>
      </tr>`;
    const subRows = (it.rolls || []).map((r) => `
      <tr class="sub">
        <td></td>
        <td class="mono" style="font-size:11px;color:#555">${r.roll_code}</td>
        <td style="color:#777;font-size:11px">roll</td>
        <td class="num" style="font-size:11px;color:#777">1</td>
        <td class="num" style="font-size:11px;color:#555">${r.weight_kg} kg</td>
      </tr>`).join("");
    return header + subRows;
  }).join("");
  const totalRolls = shipment.items.reduce((a, b) => a + b.quantity_rolls, 0);
  const totalKg = shipment.total_kg ?? shipment.items.reduce((a, b) => a + (b.total_kg || 0), 0);
  w.document.write(`<!DOCTYPE html><html><head><title>${shipment.surat_jalan_no}</title>
    <style>
      body{font-family:'Helvetica Neue',Arial,sans-serif;padding:28px;color:#111}
      .header{display:flex;justify-content:space-between;align-items:start;border-bottom:2px solid #111;padding-bottom:12px}
      .brand{font-weight:900;letter-spacing:-.04em;font-size:28px}
      .meta{font-family:'Courier New',monospace;font-size:11px;text-transform:uppercase;letter-spacing:.18em;color:#444;text-align:right}
      h2{font-weight:900;letter-spacing:-.03em;font-size:32px;margin:18px 0 6px}
      .sub-t{font-family:'Courier New',monospace;font-size:11px;text-transform:uppercase;letter-spacing:.22em;color:#666}
      .info{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px;border-top:1px solid #ddd;border-bottom:1px solid #ddd;padding:12px 0}
      .info b{display:block;font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#666;margin-bottom:4px}
      table{width:100%;border-collapse:collapse;margin-top:18px}
      th,td{padding:8px;border-bottom:1px solid #eee;text-align:left}
      th{background:#f5f5f5;font-size:10px;letter-spacing:.2em;text-transform:uppercase;color:#444}
      tr.sub td{border-bottom:1px dashed #eee;background:#fafafa}
      .mono{font-family:'Courier New',monospace}
      .num{font-family:'Courier New',monospace;text-align:right;font-weight:bold}
      .total{display:flex;justify-content:flex-end;gap:24px;margin-top:8px;font-family:'Courier New',monospace;font-size:14px}
      .sigs{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin-top:50px;text-align:center;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#444}
      .sigline{border-top:1px solid #111;padding-top:6px;margin-top:50px}
      @media print{.noprint{display:none}}
    </style></head><body>
    <div class="header">
      <div><div class="brand">TWIN TEXTIL</div><div class="sub-t">CV TWIN TEXTIL</div></div>
      <div class="meta">${new Date().toLocaleString("en-GB")}<br/>${shipment.surat_jalan_no}</div>
    </div>
    <h2>SURAT JALAN</h2>
    <div class="sub-t">Delivery Note · Batch #${shipment.batch_number}</div>
    <div class="info">
      <div><b>Customer · Pelanggan</b>${shipment.customer}</div>
      <div><b>Sales Order · No. PO</b>${shipment.order_number}</div>
      <div><b>Surat Jalan No.</b>${shipment.surat_jalan_no}</div>
      <div><b>Date · Tanggal</b>${new Date(shipment.created_at).toLocaleDateString("en-GB", { dateStyle: "long" })}</div>
    </div>
    <table>
      <thead><tr><th>#</th><th>Item / Roll Code</th><th>Description</th><th>Qty</th><th>Berat</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="total"><span>TOTAL</span> <span><b>${totalRolls}</b> rolls · <b>${(typeof totalKg === "number" ? totalKg.toFixed(2) : totalKg)}</b> kg</span></div>
    <div class="sigs">
      <div class="sigline">Issued By · Warehouse</div>
      <div class="sigline">Driver · Sopir</div>
      <div class="sigline">Received By · Penerima</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin-top:30px;padding:10px 20px;font-weight:700">Print Surat Jalan</button>
    <script>setTimeout(()=>window.print(),400)<\/script>
    </body></html>`);
  w.document.close();
}

/* ===================== Roll Detail Dialog (QR / Barcode per roll) ===================== */
export function RollDetailDialog({ group, open, setOpen }) {
  const [codeType, setCodeType] = useState("qr");
  if (!group) return null;
  const fmt = (iso) => iso ? new Date(iso).toLocaleString("id-ID", { dateStyle: "short", timeStyle: "short" }) : "—";
  const isQR = codeType === "qr";
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-2xl" data-testid="roll-detail-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">{group.item_code}</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            {group.color} · {group.fabric_type} gsm · {group.roll_count} roll · {group.total_kg.toFixed(2)} kg
          </DialogDescription>
        </DialogHeader>

        {/* Code type switch — QR (default) or Barcode for scanners that can't read QR */}
        <div className="flex items-center gap-2" data-testid="code-type-switch">
          <span className="font-mono text-[10px] tracking-[0.2em] uppercase text-muted-foreground mr-1">Jenis Kode</span>
          <Button size="sm" variant={isQR ? "default" : "outline"}
            className={`rounded-none h-8 ${isQR ? "bg-primary text-primary-foreground" : "border-border"}`}
            onClick={() => setCodeType("qr")} data-testid="btn-codetype-qr">
            <QrCode className="w-3.5 h-3.5 mr-1.5" /> QR
          </Button>
          <Button size="sm" variant={!isQR ? "default" : "outline"}
            className={`rounded-none h-8 ${!isQR ? "bg-primary text-primary-foreground" : "border-border"}`}
            onClick={() => setCodeType("barcode")} data-testid="btn-codetype-barcode">
            <BarcodeIcon className="w-3.5 h-3.5 mr-1.5" /> Barcode
          </Button>
        </div>

        <ScrollArea className="max-h-[60vh]">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3" data-testid="roll-detail-grid">
            {group.rolls.map((r) => {
              const lb = r.locked_by;
              return (
              <div key={r.roll_code} className={`relative border p-3 flex flex-col gap-2 ${lb ? "border-[hsl(var(--warning))] bg-[hsl(var(--warning))]/5" : "border-border"}`} data-testid={`roll-card-${r.roll_code}`}>
                {/* Code (QR or Barcode) — centered, barcode scales to card width */}
                <div className="bg-white border border-border px-2 py-2 flex items-center justify-center min-h-[72px]">
                  <div className="qr-host" style={{ display: isQR ? "block" : "none" }}>
                    <QRCodeSVG value={r.roll_code} size={72} level="M" />
                  </div>
                  <div className="bc-host w-full [&_svg]:w-full [&_svg]:h-[44px]" style={{ display: isQR ? "none" : "block" }}>
                    <Barcode value={r.roll_code} format="CODE128" width={1.4} height={44} margin={0} displayValue={false} />
                  </div>
                </div>
                {/* Info */}
                <div className="min-w-0">
                  <div className="font-mono text-[11px] font-bold break-all leading-tight">{r.roll_code}</div>
                  <div className="flex items-baseline justify-between gap-2 mt-0.5">
                    <div className="font-mono text-lg font-black">{r.weight_kg} <span className="text-xs font-normal text-muted-foreground">kg</span></div>
                    <div className="font-mono text-[10px] text-muted-foreground tracking-[0.12em] uppercase truncate">
                      {r.received_at ? `Masuk ${fmt(r.received_at)}` : `Dibuat ${fmt(r.produced_at)}`}
                    </div>
                  </div>
                </div>
                {/* Lock indicator — which process reserves this roll */}
                {lb && (
                  <div className="flex items-start gap-1.5 border-t border-[hsl(var(--warning))]/40 pt-1.5 text-[hsl(var(--warning))]" data-testid={`roll-lock-${r.roll_code}`}>
                    <Lock className="w-3 h-3 mt-0.5 shrink-0" />
                    <div className="min-w-0">
                      <div className="font-mono text-[9px] tracking-[0.18em] uppercase opacity-80">Terkunci oleh</div>
                      <div className="font-mono text-[11px] font-bold break-all leading-tight">
                        {lb.kind === "celupan" ? "Celupan" : "Sales Order"} {lb.ref}
                      </div>
                      <div className="font-mono text-[10px] opacity-90 truncate">→ {lb.dest_label} {lb.dest}</div>
                    </div>
                  </div>
                )}
                <Button size="icon" variant="outline" className="rounded-none h-7 w-7 absolute top-2 right-2"
                  onClick={() => printRollLabel(r, group, codeType)} data-testid={`btn-roll-print-${r.roll_code}`}>
                  {isQR ? <QrCode className="w-3.5 h-3.5" /> : <BarcodeIcon className="w-3.5 h-3.5" />}
                </Button>
              </div>
              );
            })}
          </div>
        </ScrollArea>
        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Tutup</Button>
          <Button className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
            onClick={() => printAllRolls(group, codeType)} data-testid="btn-print-all-qr">
            <Printer className="w-4 h-4 mr-2" /> Print Semua {isQR ? "QR" : "Barcode"} ({group.roll_count})
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
