import React, { useEffect, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Button } from "../components/ui/button";
import { Label } from "../components/ui/label";
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from "../components/ui/select";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "../components/ui/dialog";
import { toast } from "sonner";
import { Factory, CheckCircle2, Loader2, PackageCheck, Clock, QrCode, TrendingUp, History, Plus } from "lucide-react";
import { FABRICS, COLORS, makeItemCode } from "../lib/itemCode";
import { api } from "../lib/api";
import { RollDetailDialog } from "../components/rollLabels";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

const YARN_TYPES = ["Sunson", "DMC", "SuperBTX", "Unico", "Jawa"];
const GRAMMAGE_OPTIONS = ["280", "230", "200"];

export default function Production({ activeSection }) {
  const { productions, createProduction, updateProductionProgress } = useApp();
  const dr = useDateRange(7);
  const filteredProductions = dr.filter(productions, "created_at");
  const [form, setForm] = useState({
    fabric_type: "280", color: "HITAM 516",
    quantity_rolls: "", operator: "Sunson",
  });
  const [submitting, setSubmitting] = useState(false);
  const [progressItem, setProgressItem] = useState(null);
  const [progressOpen, setProgressOpen] = useState(false);
  const [rollGroup, setRollGroup] = useState(null);
  const [rollOpen, setRollOpen] = useState(false);

  const openRolls = async (p) => {
    try {
      const rolls = await api.listRolls({ production_id: p.id });
      if (!rolls.length) { toast.info("Belum ada roll untuk diprint"); return; }
      setRollGroup({
        item_code: p.item_code, fabric_type: p.fabric_type, color: p.color,
        roll_count: rolls.length,
        total_kg: Math.round(rolls.reduce((a, r) => a + (r.weight_kg || 0), 0) * 100) / 100,
        rolls,
      });
      setRollOpen(true);
    } catch (_e) { toast.error("Gagal memuat roll"); }
  };

  // Load dynamic fabric/color suggestions (built-in + any custom values previously entered)
  const [types, setTypes] = useState({ fabrics: FABRICS, colors: COLORS });
  useEffect(() => {
    api.itemTypes().then(setTypes).catch(() => setTypes({ fabrics: FABRICS, colors: COLORS }));
  }, [productions.length]);

  const previewCode = makeItemCode(form.fabric_type, form.operator, form.color);
  const active = filteredProductions.filter((p) => p.status === "active" || p.status === "partial_complete");
  const completed = filteredProductions.filter((p) => p.status === "completed");

  const onSubmit = async (e) => {
    e.preventDefault();
    const q = parseInt(form.quantity_rolls, 10);
    if (!q || q <= 0) { toast.error("Quantity must be greater than 0"); return; }
    setSubmitting(true);
    try {
      await createProduction({ ...form, quantity_rolls: q });
      toast.success(`Production started: ${q} rolls of ${form.color} ${form.fabric_type}gsm [${previewCode}]`);
      setForm((f) => ({ ...f, quantity_rolls: "" }));
    } catch (_e) {
      toast.error("Failed to create production");
    } finally { setSubmitting(false); }
  };

  const onComplete = (p) => {
    setProgressItem({ ...p, _completeMode: true });
    setProgressOpen(true);
  };

  const onUpdateProgress = (p) => {
    setProgressItem({ ...p, _completeMode: false });
    setProgressOpen(true);
  };

  const submitProgress = async (id, weights) => {
    await updateProductionProgress(id, weights);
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
            <Field label="Gramasi" sub="Gramasi (gsm)">
              <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-gramasi"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {GRAMMAGE_OPTIONS.map((g) => <SelectItem key={g} value={g} className="rounded-none">{g}</SelectItem>)}
                </SelectContent>
              </Select>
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
            <Field label="Yarn Type" sub="Jenis Benang">
              <Select value={form.operator} onValueChange={(v) => setForm({ ...form, operator: v })}>
                <SelectTrigger className="rounded-none border-border" data-testid="select-yarn-type"><SelectValue /></SelectTrigger>
                <SelectContent className="rounded-none">
                  {YARN_TYPES.map((l) => <SelectItem key={l} value={l} className="rounded-none">{l}</SelectItem>)}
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
                  <Th>Code</Th><Th>Gramasi</Th><Th>Color</Th><Th>Rolls</Th><Th>Benang</Th><Th>Started</Th><Th className="text-right">Action</Th>
                </tr>
              </thead>
              <tbody>
                {active.length === 0 && (
                  <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">No active production.</td></tr>
                )}
                {active.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`production-row-${p.id}`}>
                    <Td mono className="font-bold tracking-wider">{p.item_code}</Td>
                    <Td>{p.fabric_type} gsm</Td><Td>{p.color}</Td>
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
                        <Button size="sm" variant="outline" onClick={() => openRolls(p)}
                          className="rounded-none border-border h-9" data-testid={`btn-qr-rolls-${p.id}`}>
                          <QrCode className="w-3.5 h-3.5 mr-1.5" /> QR Roll
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => onUpdateProgress(p)}
                          className="rounded-none border-border h-9"
                          data-testid={`btn-progress-${p.id}`}>
                          + Roll Update
                        </Button>
                        <Button size="sm" onClick={() => onComplete(p)}
                          className="rounded-none bg-[hsl(var(--success))] hover:bg-[hsl(var(--success))]/85 text-white h-9"
                          data-testid={`btn-complete-${p.id}`}>
                          <CheckCircle2 className="w-3.5 h-3.5 mr-2" />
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
                  <Th>Code</Th><Th>Item</Th><Th>Produced</Th><Th>Received</Th><Th>Total Kg</Th><Th>Status</Th><Th>Received At</Th><Th className="text-right">QR</Th>
                </tr>
              </thead>
              <tbody>
                {completed.length === 0 && (
                  <tr><td colSpan={8} className="px-6 py-10 text-center text-muted-foreground">No completed runs yet.</td></tr>
                )}
                {completed.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`history-row-${p.id}`}>
                    <Td mono className="font-bold">{p.item_code}</Td>
                    <Td>{p.color} · {p.fabric_type} gsm</Td>
                    <Td mono className="font-semibold">{p.quantity_rolls}</Td>
                    <Td mono className={p.received_count != null ? (p.received_count < p.quantity_rolls ? "text-[hsl(var(--warning))] font-semibold" : "text-[hsl(var(--success))] font-semibold") : "text-muted-foreground"}>
                      {p.received_count != null ? p.received_count : "—"}
                    </Td>
                    <Td mono className="text-xs">{p.total_kg != null ? `${p.total_kg} kg` : "—"}</Td>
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
                    <Td className="text-right">
                      <Button size="sm" variant="outline" onClick={() => openRolls(p)}
                        className="rounded-none border-border h-8" data-testid={`btn-qr-rolls-${p.id}`}>
                        <QrCode className="w-3.5 h-3.5 mr-1.5" /> QR Roll
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      <RollDetailDialog group={rollGroup} open={rollOpen} setOpen={setRollOpen} />
      <ProgressDialog
        open={progressOpen}
        setOpen={setProgressOpen}
        item={progressItem ? { ...(productions.find((p) => p.id === progressItem.id) || progressItem), _completeMode: progressItem._completeMode } : null}
        onSubmit={submitProgress}
      />
    </div>
  );
}

function ProgressDialog({ open, setOpen, item, onSubmit }) {
  const [count, setCount] = useState("");
  const [weights, setWeights] = useState([]);
  const [bulk, setBulk] = useState("");
  const [busy, setBusy] = useState(false);

  const prev = item?.completed_rolls || 0;
  const total = item?.quantity_rolls || 0;
  const remaining = Math.max(0, total - prev);
  const updates = item?.updates || [];
  const completeMode = !!item?._completeMode;

  useEffect(() => {
    if (open && item) {
      const def = completeMode ? remaining : Math.min(remaining, 5);
      setCount(String(def));
      setWeights(Array.from({ length: def }, () => ""));
      setBulk("");
    }
  }, [open, item?.id]); // eslint-disable-line

  if (!item) return null;

  const onCountChange = (v) => {
    let c = parseInt(v, 10);
    if (Number.isFinite(c)) {
      c = Math.max(0, Math.min(c, remaining));
      v = String(c);
    }
    setCount(v);
    if (Number.isFinite(c) && c >= 0) {
      setWeights((w) => {
        const next = w.slice(0, c);
        while (next.length < c) next.push("");
        return next;
      });
    }
  };
  const setWeight = (i, v) => setWeights((w) => w.map((x, idx) => (idx === i ? v : x)));
  const applyBulk = () => {
    const b = bulk.trim();
    if (b) setWeights((w) => w.map(() => b));
  };

  const fmtTime = (iso) =>
    iso ? new Date(iso).toLocaleString("id-ID", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
  const fmtGap = (fromIso, toIso) => {
    if (!fromIso || !toIso) return "—";
    const ms = new Date(toIso).getTime() - new Date(fromIso).getTime();
    if (ms < 0) return "—";
    const m = Math.floor(ms / 60000);
    if (m < 1) return "<1m";
    if (m < 60) return `${m}m`;
    return `${Math.floor(m / 60)}j ${m % 60}m`;
  };

  const rows = updates.map((u, i) => ({
    at: u.at, delta: u.delta, to: u.to, total_kg: u.total_kg,
    gapFrom: i === 0 ? item.created_at : updates[i - 1].at,
  }));

  const c = parseInt(count, 10);
  const wNums = weights.map((x) => parseFloat(x));
  const countOk = Number.isFinite(c) && c >= 1 && c <= remaining;
  const weightsOk = wNums.length === c && wNums.every((x) => Number.isFinite(x) && x > 0);
  const valid = countOk && weightsOk;
  const newTotal = prev + (countOk ? c : 0);
  const batchKg = wNums.reduce((a, x) => a + (Number.isFinite(x) ? x : 0), 0);

  const submit = async (e) => {
    e?.preventDefault();
    if (!countOk) { toast.error(`Jumlah roll harus 1–${remaining}`); return; }
    if (!weightsOk) { toast.error("Isi berat (kg) tiap roll, harus > 0"); return; }
    setBusy(true);
    try {
      await onSubmit(item.id, wNums.map((x) => Math.round(x * 100) / 100));
      toast.success(`+${c} roll (${batchKg.toFixed(2)} kg) · ${newTotal}/${total}`);
      setOpen(false);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Gagal memperbarui progress");
    } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-lg" data-testid="progress-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-secondary" /> {completeMode ? "Selesaikan Produksi" : "Update Progress"} · {item.item_code}
          </DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            {item.color} · {item.fabric_type} gsm · {prev}/{total} roll selesai · sisa {remaining}
          </DialogDescription>
        </DialogHeader>

        {/* History timeline */}
        <div className="border border-border" data-testid="progress-history">
          <div className="px-3 py-2 border-b border-border bg-accent/30 flex items-center gap-2 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono">
            <History className="w-3.5 h-3.5" /> Riwayat Update · Jam · Kg · Durasi
          </div>
          <table className="w-full text-sm" data-testid="progress-history-table">
            <thead>
              <tr className="border-b border-border bg-accent/10">
                <th className="text-left px-3 py-2 text-[10px] tracking-[0.18em] uppercase text-muted-foreground font-mono">Jam Input</th>
                <th className="text-left px-3 py-2 text-[10px] tracking-[0.18em] uppercase text-muted-foreground font-mono">+ Roll</th>
                <th className="text-left px-3 py-2 text-[10px] tracking-[0.18em] uppercase text-muted-foreground font-mono">Kg</th>
                <th className="text-left px-3 py-2 text-[10px] tracking-[0.18em] uppercase text-muted-foreground font-mono">Kumulatif</th>
                <th className="text-right px-3 py-2 text-[10px] tracking-[0.18em] uppercase text-muted-foreground font-mono">Durasi</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-border">
                <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{fmtTime(item.created_at)}</td>
                <td className="px-3 py-2 font-mono text-xs text-muted-foreground" colSpan={3}>Produksi dimulai</td>
                <td className="px-3 py-2 text-right font-mono text-xs text-muted-foreground">—</td>
              </tr>
              {rows.length === 0 && (
                <tr><td colSpan={5} className="px-3 py-4 text-center text-muted-foreground text-xs font-mono">Belum ada update parsial.</td></tr>
              )}
              {rows.map((r, i) => (
                <tr key={i} className="border-b border-border last:border-0" data-testid={`progress-history-row-${i}`}>
                  <td className="px-3 py-2 font-mono text-xs">{fmtTime(r.at)}</td>
                  <td className="px-3 py-2 font-mono text-secondary font-semibold">+{r.delta}</td>
                  <td className="px-3 py-2 font-mono text-xs">{r.total_kg != null ? `${r.total_kg}` : "—"}</td>
                  <td className="px-3 py-2 font-mono">{r.to}/{total}</td>
                  <td className="px-3 py-2 text-right font-mono text-xs text-muted-foreground">{fmtGap(r.gapFrom, r.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <form onSubmit={submit} className="space-y-3">
          <div className="flex items-end gap-3">
            <div className="flex flex-col gap-1.5 w-40">
              <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                <span>Jumlah Roll Baru</span>
                <span className="text-[9px] tracking-[0.2em] uppercase text-muted-foreground font-normal">max {remaining}</span>
              </Label>
              <Input type="number" min={1} max={remaining} value={count}
                onChange={(e) => onCountChange(e.target.value)}
                className="rounded-none border-border font-mono h-10" data-testid="progress-count" />
            </div>
            <div className="flex flex-col gap-1.5 flex-1">
              <Label className="font-semibold text-sm flex flex-col leading-tight gap-0">
                <span>Isi semua (kg)</span>
                <span className="text-[9px] tracking-[0.2em] uppercase text-muted-foreground font-normal">opsional · samakan berat</span>
              </Label>
              <div className="flex gap-2">
                <Input type="number" step="0.01" min="0" value={bulk} placeholder="mis. 25.50"
                  onChange={(e) => setBulk(e.target.value)}
                  className="rounded-none border-border font-mono h-10" data-testid="progress-bulk" />
                <Button type="button" variant="outline" className="rounded-none h-10 shrink-0"
                  onClick={applyBulk} data-testid="progress-bulk-apply">Terapkan</Button>
              </div>
            </div>
          </div>

          <div>
            <div className="text-[10px] tracking-[0.2em] uppercase text-muted-foreground font-mono mb-1.5">
              Berat per Roll (kg) · {weights.length} input
            </div>
            <div className="max-h-48 overflow-y-auto border border-border p-2 grid grid-cols-2 gap-2" data-testid="progress-weights">
              {weights.length === 0 && (
                <div className="col-span-2 text-center text-xs text-muted-foreground py-3 font-mono">Set jumlah roll dulu.</div>
              )}
              {weights.map((w, i) => (
                <div key={i} className="flex items-center gap-1.5">
                  <span className="font-mono text-[10px] text-muted-foreground w-12 shrink-0">#{prev + i + 1}</span>
                  <Input type="number" step="0.01" min="0" value={w}
                    onChange={(e) => setWeight(i, e.target.value)}
                    placeholder="kg"
                    className="rounded-none border-border font-mono h-9"
                    data-testid={`progress-weight-${i}`} />
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between mt-1.5 text-xs font-mono">
              <span className="text-muted-foreground">Total kumulatif: <b className="text-foreground">{newTotal}/{total}</b></span>
              <span className="text-muted-foreground">Total batch: <b className="text-foreground">{batchKg.toFixed(2)} kg</b></span>
            </div>
            {valid && newTotal >= total && (
              <p className="text-xs text-[hsl(var(--success))] font-mono flex items-center gap-1 mt-1">
                <CheckCircle2 className="w-3.5 h-3.5" /> Update ini akan MENYELESAIKAN produksi.
              </p>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Tutup</Button>
            <Button type="submit" disabled={!valid || busy}
              className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground"
              data-testid="progress-submit">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Plus className="w-4 h-4 mr-2" />}
              Catat Update
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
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
