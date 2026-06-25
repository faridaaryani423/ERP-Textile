import React, { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import Barcode from "react-barcode";
import { Button } from "../components/ui/button";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { Printer, QrCode } from "lucide-react";

/**
 * Opens a printable label in a new window for a given item code.
 * Label includes QR + Barcode + fabric/color + (optional) production qty.
 */
function printLabel({ item_code, fabric_type, color, quantity_rolls, qrSvg, barcodeSvg }) {
  const w = window.open("", "_blank", "width=600,height=800");
  if (!w) return;
  w.document.write(`<!DOCTYPE html><html><head><title>Item Label · ${item_code}</title>
    <style>
      @page { size: 80mm 120mm; margin: 4mm; }
      body { font-family: 'Courier New', monospace; padding: 8mm; color: #111; background: #fff; }
      .wrap { border: 2px solid #111; padding: 6mm; }
      .row { display: flex; justify-content: space-between; gap: 4mm; align-items: center; margin-bottom: 4mm; }
      .code { font-size: 28px; font-weight: 900; letter-spacing: 0.05em; }
      .meta { font-size: 11px; color: #444; text-transform: uppercase; letter-spacing: 0.18em; }
      h1 { font-family: Helvetica, Arial, sans-serif; font-weight: 900; letter-spacing: -0.04em; font-size: 22px; margin: 0 0 4mm; }
      .kv { font-size: 13px; margin: 2px 0; }
      .kv b { font-weight: 700; }
      .qr, .bc { display: flex; justify-content: center; margin: 4mm 0; }
      @media print { .noprint { display: none; } }
    </style></head><body>
    <div class="wrap">
      <div class="row">
        <h1>TWIN TEXTIL</h1>
        <div class="meta">Lot ${new Date().toLocaleDateString("en-GB")}</div>
      </div>
      <div class="code">${item_code}</div>
      <div class="kv"><b>Fabric:</b> ${fabric_type}</div>
      <div class="kv"><b>Color:</b> ${color}</div>
      ${quantity_rolls ? `<div class="kv"><b>Qty:</b> ${quantity_rolls} rolls</div>` : ""}
      <div class="qr">${qrSvg}</div>
      <div class="bc">${barcodeSvg}</div>
      <div class="meta" style="text-align:center;">CV TWIN TEXTIL</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin:10mm auto; display:block; padding:10px 20px; font-weight:700;">Print</button>
    <script>setTimeout(() => window.print(), 400);</script>
    </body></html>`);
  w.document.close();
}

export function ItemCodePrintButton({ item_code, fabric_type, color, quantity_rolls, testid }) {
  const [open, setOpen] = useState(false);

  const handlePrint = () => {
    // Serialize QR + Barcode SVG contents from the currently mounted dialog
    const root = document.getElementById(`label-preview-${item_code}`);
    if (!root) return;
    const qrEl = root.querySelector(".qr-host svg");
    const bcEl = root.querySelector(".bc-host svg");
    if (!qrEl || !bcEl) return;
    printLabel({
      item_code, fabric_type, color, quantity_rolls,
      qrSvg: qrEl.outerHTML, barcodeSvg: bcEl.outerHTML,
    });
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button
        variant="outline" size="sm"
        className="rounded-none h-8 border-border"
        onClick={() => setOpen(true)}
        data-testid={testid || `btn-print-${item_code}`}
      >
        <QrCode className="w-3.5 h-3.5 mr-1.5" /> Print QR/Barcode
      </Button>
      <DialogContent className="rounded-none border-border max-w-md" data-testid="print-label-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter">Item Label</DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            Label Barang · {item_code}
          </DialogDescription>
        </DialogHeader>
        <div
          id={`label-preview-${item_code}`}
          className="border-2 border-foreground p-6 bg-white text-black font-mono"
          data-testid="label-preview"
        >
          <div className="flex items-center justify-between mb-3">
            <div className="font-display font-black text-xl tracking-tighter">TWIN TEXTIL</div>
            <div className="text-[9px] tracking-[0.25em] uppercase text-neutral-500">
              Lot {new Date().toLocaleDateString("en-GB")}
            </div>
          </div>
          <div className="text-3xl font-black tracking-wider mb-2">{item_code}</div>
          <div className="text-sm"><b>Fabric:</b> {fabric_type}</div>
          <div className="text-sm"><b>Color:</b> {color}</div>
          {quantity_rolls ? <div className="text-sm"><b>Qty:</b> {quantity_rolls} rolls</div> : null}
          <div className="qr-host flex justify-center my-3">
            <QRCodeSVG value={item_code} size={140} level="M" includeMargin={false} />
          </div>
          <div className="bc-host flex justify-center">
            <Barcode value={item_code} format="CODE128" width={1.6} height={48} fontSize={12} margin={0} />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Close</Button>
          <Button
            onClick={handlePrint}
            className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground"
            data-testid="btn-print-now"
          >
            <Printer className="w-4 h-4 mr-2" /> Print Label
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default ItemCodePrintButton;
