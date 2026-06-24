import React, { useEffect, useState } from "react";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Package, Search, Boxes } from "lucide-react";
import { api } from "../lib/api";
import { useApp } from "../context/AppContext";

/**
 * Item Master / Katalog Barang
 * Makes it explicit that item codes are tied to fabric+color combos, not to
 * individual production runs. Every fabric+color always produces the same code.
 */
export default function ItemMaster() {
  const { stock } = useApp();
  const [catalog, setCatalog] = useState([]);
  const [q, setQ] = useState("");

  useEffect(() => {
    api.itemCatalog().then(setCatalog).catch(() => setCatalog([]));
  }, []);

  // Aggregate in-stock per code from the polled stock list
  const stockByCode = {};
  for (const s of stock) {
    if (s.status !== "in_stock") continue;
    const c = s.item_code;
    stockByCode[c] = (stockByCode[c] || 0) + (s.received_qty || s.quantity_rolls || 0);
  }

  const rows = catalog
    .map((c) => ({ ...c, in_stock: stockByCode[c.item_code] || 0 }))
    .filter((c) => {
      if (!q) return true;
      const k = q.toLowerCase();
      return (
        c.item_code.toLowerCase().includes(k) ||
        c.fabric_type.toLowerCase().includes(k) ||
        c.color.toLowerCase().includes(k)
      );
    });

  return (
    <div data-testid="item-master-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">ITEM MASTER</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Master Barang · Kode unik per kombinasi Kain + Warna
        </div>
      </div>

      <Card className="rounded-none border-border mb-4 p-4 bg-accent/30 text-sm" data-testid="item-master-note">
        <div className="flex items-start gap-3">
          <Boxes className="w-4 h-4 mt-0.5 text-secondary shrink-0" />
          <div>
            <div className="font-semibold">Item codes are deterministic per fabric + color combination.</div>
            <div className="text-muted-foreground text-xs mt-1">
              Setiap produksi dengan Kain + Warna yang sama akan memiliki <b>kode barang yang sama</b>.
              Kode = <span className="font-mono">[3-huruf kain]-[3-huruf warna]</span>, contoh <span className="font-mono">COT-IVO</span> = Cotton + Ivory White.
            </div>
          </div>
        </div>
      </Card>

      <Card className="rounded-none border-border" data-testid="item-master-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-3">
          <div className="flex items-center gap-3">
            <Package className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Item Catalog</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                Katalog · {rows.length} of {catalog.length} entries
              </div>
            </div>
          </div>
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search code, fabric, color…"
              className="rounded-none border-border h-9 pl-9 w-[260px] font-mono"
              data-testid="item-master-search"
            />
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="item-master-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Code</Th><Th>Fabric Type</Th><Th>Color</Th><Th className="text-right">In Stock</Th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && (
                <tr><td colSpan={4} className="px-6 py-10 text-center text-muted-foreground">No items match your search.</td></tr>
              )}
              {rows.map((c) => (
                <tr key={c.item_code} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`item-master-row-${c.item_code}`}>
                  <Td mono className="font-bold tracking-wider">{c.item_code}</Td>
                  <Td>{c.fabric_type}</Td>
                  <Td>{c.color}</Td>
                  <Td mono className={`text-right font-semibold ${c.in_stock > 0 ? "text-[hsl(var(--success))]" : "text-muted-foreground"}`}>
                    {c.in_stock} rolls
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

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
