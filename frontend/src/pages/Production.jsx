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
import { Factory, CheckCircle2, Loader2 } from "lucide-react";

const FABRIC_TYPES = ["Cotton", "Polyester", "Rayon", "Linen", "Silk", "Denim", "Wool"];
const COLORS = ["Ivory White", "Navy Blue", "Emerald Green", "Charcoal", "Burgundy", "Indigo", "Mustard"];
const LINES = ["Line A", "Line B", "Line C"];

export default function Production({ activeSection }) {
  const { productions, createProduction, completeProduction } = useApp();
  const [form, setForm] = useState({
    fabric_type: "Cotton", color: "Ivory White",
    quantity_rolls: "", operator: "Line A",
  });
  const [submitting, setSubmitting] = useState(false);
  const [completingId, setCompletingId] = useState(null);

  const active = productions.filter((p) => p.status === "active");
  const completed = productions.filter((p) => p.status === "completed");

  const onSubmit = async (e) => {
    e.preventDefault();
    const q = parseInt(form.quantity_rolls, 10);
    if (!q || q <= 0) {
      toast.error("Quantity must be greater than 0");
      return;
    }
    setSubmitting(true);
    try {
      await createProduction({ ...form, quantity_rolls: q });
      toast.success(`Production started: ${q} rolls of ${form.color} ${form.fabric_type}`);
      setForm((f) => ({ ...f, quantity_rolls: "" }));
    } catch (err) {
      toast.error("Failed to create production");
    } finally {
      setSubmitting(false);
    }
  };

  const onComplete = async (id) => {
    setCompletingId(id);
    try {
      await completeProduction(id);
      toast.success("Marked complete — sent to Warehouse for approval");
    } catch (e) {
      toast.error("Failed to mark complete");
    } finally {
      setCompletingId(null);
    }
  };

  return (
    <div data-testid="production-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          PRODUCTION FLOOR
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Lantai Produksi · Real-time Production Control
        </div>
      </div>

      {(activeSection === "input-production" || !activeSection) && (
        <Card className="rounded-none border-border mb-8" data-testid="production-form-card">
          <div className="px-6 py-4 border-b border-border flex items-center gap-3">
            <Factory className="w-4 h-4 text-primary" />
            <div>
              <div className="font-display font-bold tracking-tight">Input New Production</div>
              <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
                Input Produksi Baru
              </div>
            </div>
          </div>
          <form onSubmit={onSubmit} className="p-6 grid grid-cols-1 md:grid-cols-4 gap-4" data-testid="production-form">
            <FormField label="Fabric Type" sub="Jenis Kain">
              <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-fabric-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="rounded-none">
                  {FABRIC_TYPES.map((f) => (
                    <SelectItem key={f} value={f} className="rounded-none">{f}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>

            <FormField label="Color" sub="Warna">
              <Select value={form.color} onValueChange={(v) => setForm({ ...form, color: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-color">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="rounded-none">
                  {COLORS.map((c) => (
                    <SelectItem key={c} value={c} className="rounded-none">{c}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>

            <FormField label="Quantity (Rolls)" sub="Jumlah Gulungan">
              <Input
                type="number"
                min="1"
                placeholder="e.g. 50"
                value={form.quantity_rolls}
                onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
                className="rounded-none border-border font-mono"
                data-testid="input-quantity"
                required
              />
            </FormField>

            <FormField label="Production Line" sub="Lini Produksi">
              <Select value={form.operator} onValueChange={(v) => setForm({ ...form, operator: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-line">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="rounded-none">
                  {LINES.map((l) => (
                    <SelectItem key={l} value={l} className="rounded-none">{l}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </FormField>

            <div className="md:col-span-4 flex justify-end">
              <Button
                type="submit"
                disabled={submitting}
                className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold"
                data-testid="btn-start-production"
              >
                {submitting && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                Start Production
                <span className="ml-2 text-[10px] tracking-[0.2em] uppercase opacity-70">Mulai Produksi</span>
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* Active Production Table */}
      <Card className="rounded-none border-border" data-testid="active-production-card">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between flex-wrap gap-2">
          <div>
            <div className="font-display font-bold tracking-tight">Active Production</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
              Produksi Aktif · {active.length} running
            </div>
          </div>
          <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-muted-foreground">
            {completed.length} completed today
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="active-production-table">
            <thead>
              <tr className="border-b border-border bg-accent/30">
                <Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Line</Th><Th>Started</Th><Th className="text-right">Action</Th>
              </tr>
            </thead>
            <tbody>
              {active.length === 0 && (
                <tr><td colSpan={6} className="px-6 py-10 text-center text-muted-foreground">
                  No active production. Start a new run above.
                </td></tr>
              )}
              {active.map((p) => (
                <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40 transition-colors" data-testid={`production-row-${p.id}`}>
                  <Td>{p.fabric_type}</Td>
                  <Td>{p.color}</Td>
                  <Td mono className="text-base font-semibold">{p.quantity_rolls}</Td>
                  <Td mono>{p.operator}</Td>
                  <Td mono className="text-xs text-muted-foreground">{new Date(p.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}</Td>
                  <Td className="text-right">
                    <Button
                      size="sm"
                      onClick={() => onComplete(p.id)}
                      disabled={completingId === p.id}
                      className="rounded-none bg-[hsl(var(--success))] hover:bg-[hsl(var(--success))]/85 text-white h-9"
                      data-testid={`btn-complete-${p.id}`}
                    >
                      {completingId === p.id ? (
                        <Loader2 className="w-3.5 h-3.5 mr-2 animate-spin" />
                      ) : (
                        <CheckCircle2 className="w-3.5 h-3.5 mr-2" />
                      )}
                      Mark as Complete
                    </Button>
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

function FormField({ label, sub, children }) {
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
