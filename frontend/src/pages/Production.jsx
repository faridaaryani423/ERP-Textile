import React, { useEffect, useMemo, useState } from "react";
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
import { Factory, CheckCircle2, Loader2, PackageCheck, Clock, QrCode, TrendingUp, History, Plus, Beaker, Check } from "lucide-react";
import { COLORS, GRAMMAGE_YARNS, YARN_NO_MESIN, MESIN_OPTIONS, makeKainCode, makeItemCode } from "../lib/itemCode";
import { api } from "../lib/api";
import { RollDetailDialog } from "../components/rollLabels";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

const GRAMMAGE_OPTIONS = ["240", "280", "RIB"];
const JOB_TYPES = ["Celupan", "Garukan"];

export default function Production({ activeSection }) {
  const { productions, celupanProductions, purchaseOrders, dyeJobs, vendors: vendorDir,
          createProduction, createCelupan, updateProductionProgress } = useApp();
  const isCelupan = activeSection.includes("celupan");
  const dr = useDateRange(7);
  const list = dr.filter(isCelupan ? celupanProductions : productions, "created_at");
  const active = list.filter((p) => p.status === "active" || p.status === "partial_complete");
  const completed = list.filter((p) => p.status === "completed");

  const vendors = useMemo(() => {
    const set = new Set();
    (vendorDir || []).forEach((v) => v.name && set.add(v.name));
    (purchaseOrders || []).forEach((p) => p.supplier && set.add(p.supplier));
    (dyeJobs || []).forEach((j) => j.vendor && set.add(j.vendor));
    return [...set];
  }, [vendorDir, purchaseOrders, dyeJobs]);

  const [progressItem, setProgressItem] = useState(null);
  const [progressOpen, setProgressOpen] = useState(false);
  const [rollGroup, setRollGroup] = useState(null);
  const [rollOpen, setRollOpen] = useState(false);

  const openRolls = async (p) => {
    try {
      const rolls = await api.listRolls({ production_id: p.id });
      if (!rolls.length) { toast.info("Belum ada roll untuk diprint"); return; }
      setRollGroup({
        item_code: p.item_code, fabric_type: p.fabric_type,
        color: p.color || p.operator, roll_count: rolls.length,
        total_kg: Math.round(rolls.reduce((a, r) => a + (r.weight_kg || 0), 0) * 100) / 100, rolls,
      });
      setRollOpen(true);
    } catch (_e) { toast.error("Gagal memuat roll"); }
  };

  const openProgress = (p, completeMode) => { setProgressItem({ ...p, _completeMode: completeMode }); setProgressOpen(true); };
  const submitProgress = async (id, weights) => { await updateProductionProgress(id, weights); };
  const fmtDur = (iso) => {
    if (!iso) return "";
    const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`;
  };
  const activeProd = progressItem ? (isCelupan ? celupanProductions : productions).find((p) => p.id === progressItem.id) : null;

  return (
    <div data-testid="production-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
          {isCelupan ? "PRODUKSI CELUPAN" : "PRODUKSI KAIN"}
        </h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          {isCelupan ? "Dyeing / Garukan · Vendor Work Orders" : "Lantai Produksi Kain · Item-Code Generator"}
        </div>
      </div>

      {activeSection === "input-kain" && <KainForm createProduction={createProduction} />}
      {activeSection === "input-celupan" && <CelupanForm createCelupan={createCelupan} vendors={vendors} />}

      {(activeSection === "input-kain" || activeSection === "active-kain" ||
        activeSection === "input-celupan" || activeSection === "active-celupan") && (
        <Card className="rounded-none border-border mb-8" data-testid="active-production-card">
          <div className="px-6 py-4 border-b border-border">
            <div className="font-display font-bold tracking-tight">{isCelupan ? "Active Production Celupan" : "Active Production Kain"}</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{active.length} berjalan</div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="active-production-table">
              <thead><tr className="border-b border-border bg-accent/30">
                <Th>Code</Th><Th>Gramasi</Th><Th>Benang</Th>
                {isCelupan ? <Th>Warna</Th> : <Th>Mesin</Th>}
                {isCelupan && <Th>Vendor · Kerja</Th>}
                <Th>Rolls</Th><Th>Started</Th><Th className="text-right">Action</Th>
              </tr></thead>
              <tbody>
                {active.length === 0 && <tr><td colSpan={isCelupan ? 8 : 7} className="px-6 py-10 text-center text-muted-foreground">Tidak ada produksi aktif.</td></tr>}
                {active.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`production-row-${p.id}`}>
                    <Td mono className="font-bold tracking-wider">{p.item_code}</Td>
                    <Td>{p.fabric_type} gsm</Td><Td mono>{p.operator}</Td>
                    {isCelupan ? <Td>{p.color}</Td> : <Td mono>{p.mesin || "—"}</Td>}
                    {isCelupan && <Td className="text-xs">{p.vendor}<div className="text-muted-foreground">{p.job_type}</div></Td>}
                    <Td mono className="text-base font-semibold">
                      <span className={p.completed_rolls > 0 ? "text-secondary" : ""}>{p.completed_rolls || 0}</span>
                      <span className="text-muted-foreground"> / {p.quantity_rolls}</span>
                    </Td>
                    <Td mono className="text-xs text-muted-foreground">
                      {p.last_progress_at ? `Δ ${fmtDur(p.last_progress_at)}` : new Date(p.created_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}
                    </Td>
                    <Td className="text-right">
                      <div className="flex items-center justify-end gap-2 flex-wrap">
                        <Button size="sm" variant="outline" onClick={() => openRolls(p)} className="rounded-none border-border h-9" data-testid={`btn-qr-rolls-${p.id}`}>
                          <QrCode className="w-3.5 h-3.5 mr-1.5" /> QR Roll
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => openProgress(p, false)} className="rounded-none border-border h-9" data-testid={`btn-progress-${p.id}`}>+ Roll Update</Button>
                        <Button size="sm" onClick={() => openProgress(p, true)} className="rounded-none bg-[hsl(var(--success))] hover:bg-[hsl(var(--success))]/85 text-white h-9" data-testid={`btn-complete-${p.id}`}>
                          <CheckCircle2 className="w-3.5 h-3.5 mr-2" /> Mark Complete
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

      {(activeSection === "history-kain" || activeSection === "history-celupan") && (
        <Card className="rounded-none border-border" data-testid="production-history-card">
          <div className="px-6 py-4 border-b border-border">
            <div className="font-display font-bold tracking-tight">{isCelupan ? "Completed & Received Celupan" : "Completed & Received Kain"}</div>
            <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{completed.length} entri</div>
          </div>
          <div className="px-6 pt-4"><DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="prod-history-date-filter" /></div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="production-history-table">
              <thead><tr className="border-b border-border bg-accent/30">
                <Th>Code</Th><Th>Item</Th><Th>Produced</Th><Th>Received</Th><Th>Total Kg</Th><Th>Status</Th><Th className="text-right">QR</Th>
              </tr></thead>
              <tbody>
                {completed.length === 0 && <tr><td colSpan={7} className="px-6 py-10 text-center text-muted-foreground">Belum ada yang selesai.</td></tr>}
                {completed.map((p) => (
                  <tr key={p.id} className="border-b border-border last:border-0 hover:bg-accent/40" data-testid={`history-row-${p.id}`}>
                    <Td mono className="font-bold">{p.item_code}</Td>
                    <Td>{isCelupan ? `${p.color} · ` : ""}{p.operator} · {p.fabric_type} gsm{p.mesin ? ` · M${p.mesin}` : ""}</Td>
                    <Td mono className="font-semibold">{p.quantity_rolls}</Td>
                    <Td mono className={p.received_count != null ? (p.received_count < p.quantity_rolls ? "text-[hsl(var(--warning))] font-semibold" : "text-[hsl(var(--success))] font-semibold") : "text-muted-foreground"}>{p.received_count != null ? p.received_count : "—"}</Td>
                    <Td mono className="text-xs">{p.total_kg != null ? `${p.total_kg} kg` : "—"}</Td>
                    <Td>
                      {p.received_status === "received" && <span className="inline-flex items-center gap-1 px-2 py-0.5 border border-[hsl(var(--success))] text-[hsl(var(--success))] font-mono text-[10px] tracking-[0.18em] uppercase"><PackageCheck className="w-3 h-3" /> Received</span>}
                      {p.received_status === "awaiting_warehouse" && <span className="inline-flex items-center gap-1 px-2 py-0.5 border border-[hsl(var(--warning))] text-[hsl(var(--warning))] font-mono text-[10px] tracking-[0.18em] uppercase"><Clock className="w-3 h-3" /> Awaiting</span>}
                      {(p.received_status === "partial") && <span className="font-mono text-[10px] tracking-[0.18em] uppercase text-secondary">Partial</span>}
                      {!p.received_status && <span className="font-mono text-[10px] text-muted-foreground">—</span>}
                    </Td>
                    <Td className="text-right"><Button size="sm" variant="outline" onClick={() => openRolls(p)} className="rounded-none border-border h-8" data-testid={`btn-qr-rolls-${p.id}`}><QrCode className="w-3.5 h-3.5 mr-1.5" /> QR</Button></Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <RollDetailDialog group={rollGroup} open={rollOpen} setOpen={setRollOpen} />
      <ProgressDialog open={progressOpen} setOpen={setProgressOpen}
        item={progressItem ? { ...(activeProd || progressItem), _completeMode: progressItem._completeMode } : null}
        onSubmit={submitProgress} />
    </div>
  );
}

function useYarnMesin(gramasi) {
  const yarns = GRAMMAGE_YARNS[gramasi] || [];
  return yarns;
}

function KainForm({ createProduction }) {
  const [form, setForm] = useState({ fabric_type: "240", operator: "DMC", mesin: "34", quantity_rolls: "" });
  const [busy, setBusy] = useState(false);
  const yarns = useYarnMesin(form.fabric_type);
  const mesinDisabled = YARN_NO_MESIN.includes(form.operator);
  useEffect(() => {
    if (!yarns.includes(form.operator)) setForm((f) => ({ ...f, operator: yarns[0] }));
  }, [form.fabric_type]); // eslint-disable-line
  const previewCode = makeKainCode(form.fabric_type, form.operator, mesinDisabled ? "" : form.mesin);
  const submit = async (e) => {
    e.preventDefault();
    const q = parseInt(form.quantity_rolls, 10);
    if (!q || q <= 0) { toast.error("Jumlah roll harus > 0"); return; }
    setBusy(true);
    try {
      await createProduction({ fabric_type: form.fabric_type, operator: form.operator,
        mesin: mesinDisabled ? null : form.mesin, quantity_rolls: q });
      toast.success(`Produksi kain dibuat [${previewCode}]`);
      setForm((f) => ({ ...f, quantity_rolls: "" }));
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal membuat produksi"); }
    finally { setBusy(false); }
  };
  return (
    <Card className="rounded-none border-border mb-8" data-testid="production-form-card">
      <div className="px-6 py-4 border-b border-border flex items-center gap-3"><Factory className="w-4 h-4 text-primary" />
        <div><div className="font-display font-bold tracking-tight">Input Produksi Kain</div>
        <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Kain mentah · tanpa warna</div></div>
      </div>
      <form onSubmit={submit} className="p-6 grid grid-cols-1 md:grid-cols-5 gap-4" data-testid="production-form">
        <Field label="Gramasi" sub="240 / 280 / RIB">
          <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
            <SelectTrigger className="rounded-none border-border" data-testid="select-gramasi"><SelectValue /></SelectTrigger>
            <SelectContent className="rounded-none">{GRAMMAGE_OPTIONS.map((g) => <SelectItem key={g} value={g} className="rounded-none">{g}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Jenis Benang" sub="tergantung gramasi">
          <Select value={form.operator} onValueChange={(v) => setForm({ ...form, operator: v })}>
            <SelectTrigger className="rounded-none border-border" data-testid="select-yarn-type"><SelectValue /></SelectTrigger>
            <SelectContent className="rounded-none">{yarns.map((y) => <SelectItem key={y} value={y} className="rounded-none">{y}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Mesin" sub={mesinDisabled ? "nonaktif untuk benang ini" : "34 / 36"}>
          <Select value={form.mesin} onValueChange={(v) => setForm({ ...form, mesin: v })} disabled={mesinDisabled}>
            <SelectTrigger className="rounded-none border-border" data-testid="select-mesin"><SelectValue placeholder="—" /></SelectTrigger>
            <SelectContent className="rounded-none">{MESIN_OPTIONS.map((m) => <SelectItem key={m} value={m} className="rounded-none">{m}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Jumlah Roll" sub="Quantity">
          <Input type="number" min="1" placeholder="mis. 50" value={form.quantity_rolls}
            onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
            className="rounded-none border-border font-mono" data-testid="input-quantity" required />
        </Field>
        <Field label="Item Code" sub="auto">
          <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-bold tracking-wider" data-testid="preview-item-code">
            <QrCode className="w-4 h-4 mr-2 opacity-60" /> {previewCode}
          </div>
        </Field>
        <div className="md:col-span-5 flex justify-end">
          <Button type="submit" disabled={busy} className="rounded-none bg-primary hover:bg-primary/90 text-primary-foreground px-8 h-11 font-semibold" data-testid="btn-start-production">
            {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />} Buat Produksi Kain
          </Button>
        </div>
      </form>
    </Card>
  );
}

function CelupanForm({ createCelupan, vendors }) {
  const [form, setForm] = useState({ fabric_type: "240", operator: "DMC", color: "HITAM 516",
    quantity_rolls: "", vendor: "" });
  const [jobTypes, setJobTypes] = useState(["Celupan"]);
  const [busy, setBusy] = useState(false);
  const yarns = useYarnMesin(form.fabric_type);
  useEffect(() => { if (!yarns.includes(form.operator)) setForm((f) => ({ ...f, operator: yarns[0] })); }, [form.fabric_type]); // eslint-disable-line
  const previewCode = makeItemCode(form.fabric_type, form.operator, form.color);
  const toggleJob = (jt) => setJobTypes((s) => s.includes(jt) ? s.filter((x) => x !== jt) : [...s, jt]);
  const submit = async (e) => {
    e.preventDefault();
    const q = parseInt(form.quantity_rolls, 10);
    if (!q || q <= 0) { toast.error("Jumlah roll harus > 0"); return; }
    if (jobTypes.length === 0) { toast.error("Pilih minimal satu jenis pekerjaan"); return; }
    if (!form.vendor.trim()) { toast.error("Pilih / isi vendor"); return; }
    setBusy(true);
    try {
      const job_type = JOB_TYPES.filter((jt) => jobTypes.includes(jt)).join(" + ");
      await createCelupan({ ...form, job_type, quantity_rolls: q });
      toast.success(`Produksi celupan dibuat [${previewCode}] · stok kain dikunci`);
      setForm((f) => ({ ...f, quantity_rolls: "" }));
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal membuat produksi celupan"); }
    finally { setBusy(false); }
  };
  return (
    <Card className="rounded-none border-border mb-8" data-testid="celupan-form-card">
      <div className="px-6 py-4 border-b border-border flex items-center gap-3"><Beaker className="w-4 h-4 text-secondary" />
        <div><div className="font-display font-bold tracking-tight">Input Produksi Celupan</div>
        <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">Ambil & kunci stok kain · kirim ke vendor</div></div>
      </div>
      <form onSubmit={submit} className="p-6 grid grid-cols-1 md:grid-cols-3 gap-4" data-testid="celupan-form">
        <Field label="Gramasi" sub="240 / 280 / RIB">
          <Select value={form.fabric_type} onValueChange={(v) => setForm({ ...form, fabric_type: v })}>
            <SelectTrigger className="rounded-none border-border" data-testid="cel-select-gramasi"><SelectValue /></SelectTrigger>
            <SelectContent className="rounded-none">{GRAMMAGE_OPTIONS.map((g) => <SelectItem key={g} value={g} className="rounded-none">{g}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Jenis Benang" sub="tergantung gramasi">
          <Select value={form.operator} onValueChange={(v) => setForm({ ...form, operator: v })}>
            <SelectTrigger className="rounded-none border-border" data-testid="cel-select-yarn"><SelectValue /></SelectTrigger>
            <SelectContent className="rounded-none">{yarns.map((y) => <SelectItem key={y} value={y} className="rounded-none">{y}</SelectItem>)}</SelectContent>
          </Select>
        </Field>
        <Field label="Warna Kain" sub="Warna">
          <Input list="cel-colors" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })}
            className="rounded-none border-border" data-testid="cel-input-color" required />
          <datalist id="cel-colors">{COLORS.map((c) => <option key={c} value={c} />)}</datalist>
        </Field>
        <Field label="Jumlah Roll" sub="Quantity">
          <Input type="number" min="1" placeholder="mis. 10" value={form.quantity_rolls}
            onChange={(e) => setForm({ ...form, quantity_rolls: e.target.value })}
            className="rounded-none border-border font-mono" data-testid="cel-input-quantity" required />
        </Field>
        <Field label="Jenis Pekerjaan" sub="Celupan / Garukan · pilih satu atau keduanya">
          <div className="flex gap-2" data-testid="cel-jobtype">
            {JOB_TYPES.map((jt) => {
              const on = jobTypes.includes(jt);
              return (
                <button type="button" key={jt} onClick={() => toggleJob(jt)}
                  aria-pressed={on}
                  className={`flex-1 h-10 border rounded-none font-mono text-xs uppercase tracking-wider flex items-center justify-center gap-2 ${on ? "bg-secondary text-secondary-foreground border-secondary" : "border-border"}`}
                  data-testid={`cel-jobtype-${jt}`}>
                  <span className={`w-3.5 h-3.5 border flex items-center justify-center ${on ? "bg-white/90 border-white" : "border-current"}`}>
                    {on && <Check className="w-3 h-3 text-secondary" strokeWidth={3} />}
                  </span>
                  {jt}
                </button>
              );
            })}
          </div>
        </Field>
        <Field label="Vendor" sub="dari daftar vendor purchasing">
          <Input list="cel-vendors" value={form.vendor} onChange={(e) => setForm({ ...form, vendor: e.target.value })}
            placeholder="pilih / ketik vendor" className="rounded-none border-border" data-testid="cel-input-vendor" required />
          <datalist id="cel-vendors">{vendors.map((v) => <option key={v} value={v} />)}</datalist>
        </Field>
        <Field label="Item Code" sub="auto">
          <div className="h-10 px-3 flex items-center border border-border bg-accent/40 font-mono text-base font-bold tracking-wider" data-testid="cel-preview-code">
            <QrCode className="w-4 h-4 mr-2 opacity-60" /> {previewCode}
          </div>
        </Field>
        <div className="md:col-span-3 flex justify-end">
          <Button type="submit" disabled={busy} className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground px-8 h-11 font-semibold" data-testid="btn-start-celupan">
            {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />} Buat Produksi Celupan
          </Button>
        </div>
      </form>
    </Card>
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
      setCount(String(def)); setWeights(Array.from({ length: def }, () => "")); setBulk("");
    }
  }, [open, item?.id]); // eslint-disable-line
  if (!item) return null;

  const onCountChange = (v) => {
    let c = parseInt(v, 10);
    if (Number.isFinite(c)) { c = Math.max(0, Math.min(c, remaining)); v = String(c); }
    setCount(v);
    if (Number.isFinite(c) && c >= 0) setWeights((w) => { const n = w.slice(0, c); while (n.length < c) n.push(""); return n; });
  };
  const setWeight = (i, v) => setWeights((w) => w.map((x, idx) => (idx === i ? v : x)));
  const applyBulk = () => { const b = bulk.trim(); if (b) setWeights((w) => w.map(() => b)); };
  const c = parseInt(count, 10);
  const wNums = weights.map((x) => parseFloat(x));
  const countOk = Number.isFinite(c) && c >= 1 && c <= remaining;
  const weightsOk = wNums.length === c && wNums.every((x) => Number.isFinite(x) && x > 0);
  const valid = countOk && weightsOk;
  const newTotal = prev + (countOk ? c : 0);
  const batchKg = wNums.reduce((a, x) => a + (Number.isFinite(x) ? x : 0), 0);

  const submit = async (e) => {
    e?.preventDefault();
    if (!valid) { toast.error("Isi jumlah & berat (kg) tiap roll"); return; }
    setBusy(true);
    try {
      await onSubmit(item.id, wNums.map((x) => Math.round(x * 100) / 100));
      toast.success(`+${c} roll (${batchKg.toFixed(2)} kg) · ${newTotal}/${total}`);
      setOpen(false);
    } catch (err) { toast.error(err?.response?.data?.detail || "Gagal update"); }
    finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="rounded-none border-border max-w-lg" data-testid="progress-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl tracking-tighter flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-secondary" /> {completeMode ? "Selesaikan" : "Update Progress"} · {item.item_code}
          </DialogTitle>
          <DialogDescription className="font-mono text-[10px] tracking-[0.22em] uppercase">
            {(item.color ? item.color + " · " : "")}{item.operator} · {item.fabric_type} gsm · {prev}/{total} · sisa {remaining}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <div className="flex items-end gap-3">
            <div className="flex flex-col gap-1.5 w-40">
              <Label className="font-semibold text-sm">Jumlah Roll Baru <span className="text-[9px] uppercase text-muted-foreground">max {remaining}</span></Label>
              <Input type="number" min={1} max={remaining} value={count} onChange={(e) => onCountChange(e.target.value)} className="rounded-none border-border font-mono h-10" data-testid="progress-count" />
            </div>
            <div className="flex flex-col gap-1.5 flex-1">
              <Label className="font-semibold text-sm">Isi semua (kg) <span className="text-[9px] uppercase text-muted-foreground">opsional</span></Label>
              <div className="flex gap-2">
                <Input type="number" step="0.01" min="0" value={bulk} placeholder="mis. 25.50" onChange={(e) => setBulk(e.target.value)} className="rounded-none border-border font-mono h-10" data-testid="progress-bulk" />
                <Button type="button" variant="outline" className="rounded-none h-10 shrink-0" onClick={applyBulk} data-testid="progress-bulk-apply">Terapkan</Button>
              </div>
            </div>
          </div>
          <div>
            <div className="text-[10px] tracking-[0.2em] uppercase text-muted-foreground font-mono mb-1.5">Berat per Roll (kg) · {weights.length} input</div>
            <div className="max-h-48 overflow-y-auto border border-border p-2 grid grid-cols-2 gap-2" data-testid="progress-weights">
              {weights.length === 0 && <div className="col-span-2 text-center text-xs text-muted-foreground py-3 font-mono">Set jumlah roll dulu.</div>}
              {weights.map((w, i) => (
                <div key={i} className="flex items-center gap-1.5">
                  <span className="font-mono text-[10px] text-muted-foreground w-12 shrink-0">#{prev + i + 1}</span>
                  <Input type="number" step="0.01" min="0" value={w} onChange={(e) => setWeight(i, e.target.value)} placeholder="kg" className="rounded-none border-border font-mono h-9" data-testid={`progress-weight-${i}`} />
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between mt-1.5 text-xs font-mono">
              <span className="text-muted-foreground">Kumulatif: <b className="text-foreground">{newTotal}/{total}</b></span>
              <span className="text-muted-foreground">Batch: <b className="text-foreground">{batchKg.toFixed(2)} kg</b></span>
            </div>
            {valid && newTotal >= total && <p className="text-xs text-[hsl(var(--success))] font-mono flex items-center gap-1 mt-1"><CheckCircle2 className="w-3.5 h-3.5" /> Update ini akan MENYELESAIKAN produksi.</p>}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" className="rounded-none" onClick={() => setOpen(false)}>Tutup</Button>
            <Button type="submit" disabled={!valid || busy} className="rounded-none bg-secondary hover:bg-secondary/85 text-secondary-foreground" data-testid="progress-submit">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Plus className="w-4 h-4 mr-2" />} Catat Update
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
      <Label className="font-semibold text-sm flex flex-col leading-tight gap-0"><span>{label}</span>
        <span className="text-[9px] tracking-[0.22em] uppercase text-muted-foreground font-normal">{sub}</span></Label>
      {children}
    </div>
  );
}
function Th({ children, className = "" }) { return <th className={`text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold ${className}`}>{children}</th>; }
function Td({ children, mono, className = "" }) { return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>; }
