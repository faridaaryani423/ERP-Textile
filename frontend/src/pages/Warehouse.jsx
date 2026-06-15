import React, { useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Warehouse as WarehouseIcon, PackageCheck, Loader2, Boxes } from "lucide-react";
import { toast } from "sonner";

export default function Warehouse({ activeSection }) {
  const { stock, approveStock } = useApp();
  const [approvingId, setApprovingId] = useState(null);

  const pending = stock.filter((s) => s.status === "pending");
  const inStock = stock.filter((s) => s.status === "in_stock");

  const onApprove = async (id) => {
    setApprovingId(id);
    try {
      await approveStock(id);
      toast.success("Approved to stock");
    } catch (e) {
      toast.error("Failed to approve");
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <div data-testid="warehouse-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          WAREHOUSE
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Gudang · Inventory Receiving & Stock
        </div>
      </div>

      {(activeSection === "inbound-pending" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="pending-card">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <Boxes className="w-4 h-4 text-[hsl(var(--warning))]" />
              <div>
                <div className="font-display font-bold tracking-tight">Inbound Pending</div>
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                  Menunggu Penerimaan · From Production Floor
                </div>
              </div>
            </div>
            <span className="font-mono text-[10px] tracking-[0.22em] uppercase border border-border px-2 py-1">
              {pending.length} pending
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="pending-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Arrived</Th><Th className="text-right">Action</Th>
                </tr>
              </thead>
              <tbody>
                {pending.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-6 py-10 text-center text-muted-foreground">
                      No items waiting — production floor is caught up.
                    </td>
                  </tr>
                )}
                {pending.map((s) => (
                  <tr key={s.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`pending-row-${s.id}`}>
                    <Td>{s.fabric_type}</Td>
                    <Td>{s.color}</Td>
                    <Td mono className="text-base font-semibold">{s.quantity_rolls}</Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {new Date(s.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}
                    </Td>
                    <Td className="text-right">
                      <Button
                        size="sm"
                        onClick={() => onApprove(s.id)}
                        disabled={approvingId === s.id}
                        className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground h-9"
                        data-testid={`btn-approve-${s.id}`}
                      >
                        {approvingId === s.id ? (
                          <Loader2 className="w-3.5 h-3.5 mr-2 animate-spin" />
                        ) : (
                          <PackageCheck className="w-3.5 h-3.5 mr-2" />
                        )}
                        Approve to Stock
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {(activeSection === "in-stock" || !activeSection) && (
        <Card className="rounded-none border-border" data-testid="instock-card">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <WarehouseIcon className="w-4 h-4 text-[hsl(var(--success))]" />
              <div>
                <div className="font-display font-bold tracking-tight">In Stock</div>
                <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                  Stok Tersedia · Total {inStock.reduce((a, b) => a + b.quantity_rolls, 0)} rolls
                </div>
              </div>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="instock-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Approved</Th>
                </tr>
              </thead>
              <tbody>
                {inStock.length === 0 && (
                  <tr><td colSpan={4} className="px-6 py-10 text-center text-muted-foreground">Nothing in stock yet.</td></tr>
                )}
                {inStock.map((s) => (
                  <tr key={s.id} className="border-b border-border last:border-0 hover:bg-accent/40">
                    <Td>{s.fabric_type}</Td>
                    <Td>{s.color}</Td>
                    <Td mono className="text-base font-semibold">{s.quantity_rolls}</Td>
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
    </div>
  );
}

function Th({ children, className = "" }) {
  return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
