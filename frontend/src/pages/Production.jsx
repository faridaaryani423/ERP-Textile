import React, { useEffect, useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "../components/ui/select";
import { toast } from "sonner";
import { Factory, CheckCircle2, Loader2, PackageCheck, Clock, QrCode } from "lucide-react";
import { ItemCodePrintButton } from "../components/ItemCodePrintButton";
import { FABRICS, COLORS, makeItemCode } from "../lib/itemCode";
import { api } from "../lib/api";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

const LINES = ["Line A", "Line B", "Line C"];

export default function Production({ activeSection }) {
  const { productions, createProduction, completeProduction, updateProductionProgress } = useApp();
  const dr = useDateRange(7);
  const filteredProductions = dr.filter(productions, "created_at");
  const [form, setForm] = useState({
    fabric_type: "Cotton", color: "Ivory White",
    quantity_rolls: "", operator: "Line A",
  });
  const [submitting, setSubmitting] = useState(false);
  const [completingId, setCompletingId] = useState(null);

  // Load dynamic fabric/color suggestions (built-in + any custom values previously entered)
  const [types, setTypes] = useState({ fabrics: FABRICS, colors: COLORS });
  useEffect(() => {
    api.itemTypes().then(setTypes).catch(() => setTypes({ fabrics: FABRICS, colors: COLORS }));
  }, [productions.length]);

  const previewCode = makeItemCode(form.fabric_type, form.color);
  const active = filteredProductions.filter((p) => p.status === "active");
  const completed = filteredProductions.filter((p) => p.status === "completed");

  const onSubmit = async (e) => {
    e.preventDefault();
    const q = parseInt(form.quantity_rolls, 10);
    if (!q || q <= 0) { toast.error("Quantity must be greater than 0"); return; }
    setSubmitting(true);
    try {
      await createProduction({ ...form, quantity_rolls: q });
      toast.success(`Production started: ${q} rolls of ${form.color} ${form.fabric_type} [${previewCode}]`);
      setForm((f) => ({ ...f, quantity_rolls: "" }));
    } catch (_e) {
      toast.error("Failed to create production");
    } finally { setSubmitting(false); }
  };

  const onComplete = async (id) => {
    setCompletingId(id);
    try {
      await completeProduction(id);
      toast.success("Marked complete — awaiting warehouse scan-in");
    } catch (_e) { toast.error("Failed to mark complete"); }
    finally { setCompletingId(null); }
  };

  const onUpdateProgress = async (p) => {
    const prev = p.completed_rolls || 0;
    const ans = window.prompt(
      `Update completed rolls for [${p.item_code}]\n\nCurrent: ${prev} of ${p.quantity_rolls}\nEnter NEW total completed (must be > ${prev}, ≤ ${p.quantity_rolls}):`,
      String(Math.min(p.quantity_rolls, prev + Math.max(1, Math.floor(p.quantity_rolls / 4))))
    );
    if (ans == null) return;
    const n = parseInt(ans, 10);
    if (!n || n <= prev || n > p.quantity_rolls) {
      toast.error(`Enter a value between ${prev + 1} and ${p.quantity_rolls}`);
      return;
    }
    try {
      await updateProductionProgress(p.id, n);
      toast.success(`Progress updated: ${n}/${p.quantity_rolls} rolls`);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed to update progress");
    }
  };

  const fmtDur = (fromIso) => {
    if (!fromIso) return "";
    const ms = Date.now() - new Date(fromIso).getTime();
    const m = Math.floor(ms / 60000);
    if (m < 60) return `${m}m`;
    const h = Math.floor(m / 60);
    return `${h}h ${m % 60}m`;
  };

  return (
    <div data-testid="production-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">PRODUCTION FLOOR</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Lantai Produksi · Item-Code Generator · Print QR/Barcode
        </div>
      </div>

      {activeSection === "input-production" && (
        <Card className="rounded-none border-border mb-8" data-testid="production-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <Factory className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Input New Production</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Input Produksi Baru</div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 grid grid-cols-1 md:grid-cols-5 gap-4" data-testid="production-form">
            <Field label="Fabric Type" sub="Jenis Kain · ketik bebas atau pilih">
              <Input
                list="fabric-options"
                value={form.fabric_type}
                onChange={(e) => setForm({ ...form, fabric_type: e.target.value })}
                placeholder="Type or pick a fabric"
                className="rounded-none border-border"
                data-testid="input-fabric-type"
                required
              />
              <datalist id="fabric-options">
                {types.fabrics.map((f) => <option key={f} value={f} />)}
              </datalist>
            </Field>
            <Field label="Color" sub="Warna · ketik bebas atau pilih">
              <Input
                list="color-options"
                value={form.color}
                onChange={(e) => setForm({ ...form, color: e.target.value })}
                placeholder="Type or pick a color"
                className="rounded-none border-border"
                data-testid="input-color"
                required
              />
              <datalist id="color-options">
                {types.colors.map((c) => <option key={c} value={c} />)}
              </datalist>
            </Field>
            <Field label="Quantity (Rolls)" sub="Jumlah Gulungan">
              <Input type="number" min="1" placeholder="e.g. 50"
                value={form.quantity_rolls}
                onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
                className="rounded-none border-border font-mono" data-testid="input-quantity" required />
            </Field>
            <Field label="Production Line" sub="Lini Produksi">
              <Select value={form.operator} onValueChange={(v) => setForm({ ...form, operator: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-line"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {LINES.map((l) => <SelectItem key={l} value={l} className="rounded-none">{l}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
            <Field label="Item Code" sub="Kode Barang (auto · selalu sama untuk kombinasi yang sama)">
              <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-bold tracking-wider" data-testid="preview-item-code">
                <QrCode className="w-4 h-4 mr-2 opacity-60" /> {previewCode}
              </div>
            </Field>
            <div className="md:col-span-5 flex justify-end">
              <Button type="submit" disabled={submitting}
                className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                data-testid="btn-start-production">
                {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                Start Production
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* Active Production Table */}
      {(activeSection === "input-production" || activeSection === "active-production") && (
        <Card className="rounded-none border-border mb-8" data-testid="active-production-card">
          <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
            <div>
              <div className="font-display font-bold tracking-tight">Active Production</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Produksi Aktif · {active.length} running</div>
            </div>
            <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Tap &quot;Print QR/Barcode&quot; to label rolls before warehouse hand-off
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="active-production-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Code</Th><Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Line</Th><Th>Started</Th><Th className="text-right">Action</Th>
                </tr>
              </thead>
              <tbody>
                {active.length === 0 && (
                  <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">No active production.</td></tr>
                )}
                {active.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`production-row-${p.id}`}>
                    <Td mono className="font-bold tracking-wider">{p.item_code}</Td>
                    <Td>{p.fabric_type}</Td><Td>{p.color}</Td>
                    <Td mono className="text-base font-semibold">
                      <span className={p.completed_rolls > 0 ? "text-secondary" : ""}>{p.completed_rolls || 0}</span>
                      <span className="text-muted-foreground"> / {p.quantity_rolls}</span>
                    </Td>
                    <Td mono>{p.operator}</Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {p.last_progress_at ? `Δ ${fmtDur(p.last_progress_at)}` : new Date(p.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}
                    </Td>
                    <Td className="text-right">
                      <div className="flex items-center justify-end gap-2 flex-wrap">
                        <ItemCodePrintButton {...p} testid={`btn-print-${p.id}`} />
                        <Button size="sm" variant="outline" onClick={() => onUpdateProgress(p)}
                          className="rounded-none border-border h-9"
                          data-testid={`btn-progress-${p.id}`}>
                          + Roll Update
                        </Button>
                        <Button size="sm" onClick={() => onComplete(p.id)} disabled={completingId === p.id}
                          className="rounded-none bg-[hsl(var(--success))] hover:bg-[hsl(var(--success))]/85 text-white h-9"
                          data-testid={`btn-complete-${p.id}`}>
                          {completingId === p.id
                            ? <Loader2 className="w-3.5 h-3.5 mr-2 animate-spin" />
                            : <CheckCircle2 className="w-3.5 h-3.5 mr-2" />}
                          Mark as Complete
                        </Button>
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Completed + Received-by-warehouse history */}
      {activeSection === "production-history" && (
        <Card className="rounded-none border-border" data-testid="production-history-card">
          <div className="px-6 py-4 border-b border-border">
            <div className="font-display font-bold tracking-tight">Completed Production · Warehouse Reception Status</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Status Penerimaan Gudang · {completed.length} entries in range
            </div>
          </div>
          <div className="px-6 pt-4">
            <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="prod-history-date-filter" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="production-history-table">
              <thead>
                <tr className="border-b border-border bg-accent/30">
                  <Th>Code</Th><Th>Item</Th><Th>Produced</Th><Th>Received</Th><Th>Status</Th><Th>Received At</Th>
                </tr>
              </thead>
              <tbody>
                {completed.length === 0 && (
                  <tr><td colSpan={6} className="px-6 py-10 text-center text-muted-foreground">No completed runs yet.</td></tr>
                )}
                {completed.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`history-row-${p.id}`}>
                    <Td mono className="font-bold">{p.item_code}</Td>
                    <Td>{p.color} {p.fabric_type}</Td>
                    <Td mono className="font-semibold">{p.quantity_rolls}</Td>
                    <Td mono className={p.received_qty != null ? (p.received_qty < p.quantity_rolls ? "text-[hsl(var(--warning))] font-semibold" : "text-[hsl(var(--success))] font-semibold") : "text-muted-foreground"}>
                      {p.received_qty != null ? p.received_qty : "—"}
                    </Td>
                    <Td>
                      {p.received_status === "received" && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 border border-[hsl(var(--success))] text-[hsl(var(--success))] font-mono text-[10px] tracking-[0.18em] uppercase">
                          <PackageCheck className="w-3 h-3" /> Received
                        </span>
                      )}
                      {p.received_status === "awaiting_warehouse" && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 border border-[hsl(var(--warning))] text-[hsl(var(--warning))] font-mono text-[10px] tracking-[0.18em] uppercase">
                          <Clock className="w-3 h-3" /> Awaiting Scan
                        </span>
                      )}
                      {!p.received_status && (
                        <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-muted-foreground">—</span>
                      )}
                    </Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {p.received_at ? new Date(p.received_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" }) : "—"}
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

function Field({ label, sub, children }) {
  return (
    <div className="flex flex-col gap-1.5">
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
