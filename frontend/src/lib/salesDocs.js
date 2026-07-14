/* Printable sales documents: customer Invoice + payment Receipt (Kwitansi). */

const rupiah = (n) =>
  new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 })
    .format(Number(n) || 0);

const dateLong = (iso) =>
  (iso ? new Date(iso) : new Date()).toLocaleDateString("id-ID", { dateStyle: "long" });

/* Auto invoice number derived from the order number (SO-1001 -> INV-1001). */
export function invoiceNo(order) {
  const seq = String(order?.order_number || "").split("-").pop() || "0000";
  return `INV-${seq}`;
}

const BASE_CSS = `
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
  .mono{font-family:'Courier New',monospace}
  .num{font-family:'Courier New',monospace;text-align:right;font-weight:bold}
  .totals{margin-top:14px;margin-left:auto;width:320px;font-family:'Courier New',monospace;font-size:13px}
  .totals .row{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #eee}
  .totals .grand{font-size:16px;font-weight:900;border-bottom:2px solid #111}
  .paid{color:#1a7f37}.out{color:#c62828}
  .sigs{display:grid;grid-template-columns:repeat(2,1fr);gap:24px;margin-top:56px;text-align:center;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#444}
  .sigline{border-top:1px solid #111;padding-top:6px;margin-top:50px}
  @media print{.noprint{display:none}}
`;

export function printInvoice(order) {
  const w = window.open("", "_blank", "width=900,height=1000");
  if (!w) return;
  const inv = invoiceNo(order);
  const items = order.items || [];
  let idx = 0;
  const rows = items.map((it) => {
    idx += 1;
    const kg = Number(it.kg || 0);
    const price = Number(it.unit_price || 0);
    const sub = Number(it.line_total ?? kg * price);
    return `<tr>
      <td>${idx}</td>
      <td class="mono"><b>${it.roll_code || it.item_code || ""}</b></td>
      <td>${(it.color || "")} · ${(it.fabric_type || "")} gsm</td>
      <td class="num">${kg}</td>
      <td class="num">${rupiah(price)}</td>
      <td class="num">${rupiah(sub)}</td>
    </tr>`;
  }).join("");
  const total = Number(order.total || 0);
  const paid = Number(order.amount_paid || 0);
  const outstanding = Math.max(0, total - paid);
  w.document.write(`<!DOCTYPE html><html><head><title>${inv}</title><style>${BASE_CSS}</style></head><body>
    <div class="header">
      <div><div class="brand">TWIN TEXTIL</div><div class="sub-t">CV TWIN TEXTIL · Tekstil Manufaktur</div></div>
      <div class="meta">${dateLong(new Date().toISOString())}<br/>${inv}</div>
    </div>
    <h2>INVOICE</h2>
    <div class="sub-t">Faktur Penjualan</div>
    <div class="info">
      <div><b>Tagihan Kepada · Bill To</b>${order.customer || "-"}</div>
      <div><b>No. Invoice</b>${inv}</div>
      <div><b>Sales Order</b>${order.order_number || "-"}</div>
      <div><b>Jatuh Tempo · Due Date</b>${order.payment_due_date ? dateLong(order.payment_due_date) : "-"}</div>
    </div>
    <table>
      <thead><tr><th>#</th><th>Roll / Item Code</th><th>Deskripsi</th><th>Kg</th><th>Harga/Kg</th><th>Subtotal</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="6" style="text-align:center;color:#999">Tidak ada item</td></tr>`}</tbody>
    </table>
    <div class="totals">
      <div class="row"><span>Subtotal</span><span>${rupiah(total)}</span></div>
      <div class="row grand"><span>TOTAL</span><span>${rupiah(total)}</span></div>
      <div class="row paid"><span>Sudah Dibayar</span><span>${rupiah(paid)}</span></div>
      <div class="row out"><span>Sisa Tagihan</span><span>${rupiah(outstanding)}</span></div>
    </div>
    <div class="sigs">
      <div class="sigline">Hormat Kami · Twin Textil</div>
      <div class="sigline">Diterima · Customer</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin-top:30px;padding:10px 20px;font-weight:700">Print Invoice</button>
    <script>setTimeout(()=>window.print(),400)<\/script>
  </body></html>`);
  w.document.close();
}

export function printPaymentReceipt(receipt) {
  const w = window.open("", "_blank", "width=760,height=760");
  if (!w) return;
  w.document.write(`<!DOCTYPE html><html><head><title>${receipt.receipt_number}</title><style>${BASE_CSS}
    .amount{font-family:'Courier New',monospace;font-size:40px;font-weight:900;margin:6px 0 2px}
    .stamp{display:inline-block;border:3px solid #1a7f37;color:#1a7f37;padding:6px 16px;font-weight:900;letter-spacing:.12em;transform:rotate(-6deg);margin-top:10px}
  </style></head><body>
    <div class="header">
      <div><div class="brand">TWIN TEXTIL</div><div class="sub-t">CV TWIN TEXTIL</div></div>
      <div class="meta">${dateLong(receipt.created_at)}<br/>${receipt.receipt_number}</div>
    </div>
    <h2>KWITANSI</h2>
    <div class="sub-t">Resi Penerimaan Pembayaran · Payment Receipt</div>
    <div class="info">
      <div><b>Diterima Dari · Received From</b>${receipt.customer || "-"}</div>
      <div><b>No. Resi</b>${receipt.receipt_number}</div>
      <div><b>Sales Order</b>${receipt.order_number || "-"}</div>
      <div><b>Invoice</b>INV-${String(receipt.order_number || "").split("-").pop()}</div>
    </div>
    <div style="margin-top:18px">
      <div class="sub-t">Jumlah Diterima · Amount Received</div>
      <div class="amount paid">${rupiah(receipt.amount)}</div>
    </div>
    <div class="totals" style="margin-left:0;margin-top:18px">
      <div class="row"><span>Total Invoice</span><span>${rupiah(receipt.total)}</span></div>
      <div class="row paid"><span>Total Dibayar (kumulatif)</span><span>${rupiah(receipt.cumulative_paid)}</span></div>
      <div class="row out"><span>Sisa Tagihan</span><span>${rupiah(receipt.outstanding)}</span></div>
    </div>
    ${Number(receipt.outstanding) <= 0 ? `<div class="stamp">LUNAS · PAID</div>` : ""}
    <div class="sigs">
      <div class="sigline">Penerima · Twin Textil</div>
      <div class="sigline">Pembayar · Customer</div>
    </div>
    <button class="noprint" onclick="window.print()" style="margin-top:30px;padding:10px 20px;font-weight:700">Print Kwitansi</button>
    <script>setTimeout(()=>window.print(),400)<\/script>
  </body></html>`);
  w.document.close();
}
