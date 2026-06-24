import React, { useMemo } from "react";
import { useApp } from "../context/AppContext";
import { Card } from "../components/ui/card";
import { Badge } from "../components/ui/badge";
import { ScrollArea } from "../components/ui/scroll-area";
import {
  Banknote, Factory, PackageOpen, Activity, ShoppingCart, CheckCircle2,
  Warehouse as WarehouseIcon, ArrowUpRight, ArrowDownRight,
} from "lucide-react";
import { useDateRange, DateRangeFilter } from "../components/DateRangeFilter";

const fmtRupiah = (n) =>
  new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n || 0);

function KpiCard({ label, sublabel, value, hint, icon: Icon, trend, testid }) {
  return (
    <Card className="rounded-none border-border p-6 transition-all hover:-translate-y-0.5 hover:border-foreground/40" data-testid={testid}>
      <div className="flex items-start justify-between mb-6">
        <div>
          <div className="text-sm font-bold tracking-tight">{label}</div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground mt-0.5">{sublabel}</div>
        </div>
        <div className="w-9 h-9 bg-accent border border-border flex items-center justify-center">
          <Icon className="w-4 h-4" strokeWidth={1.75} />
        </div>
      </div>
      <div className="font-display text-3xl md:text-4xl font-black tracking-tighter leading-none">
        {value}
      </div>
      {hint && (
        <div className="mt-3 flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
          {trend === "up" && <ArrowUpRight className="w-3.5 h-3.5 text-[hsl(var(--success))]" />}
          {trend === "down" && <ArrowDownRight className="w-3.5 h-3.5 text-primary" />}
          <span>{hint}</span>
        </div>
      )}
    </Card>
  );
}

const EVENT_ICONS = {
  production_started:   { I: Factory,        cls: "text-secondary" },
  production_completed: { I: CheckCircle2,   cls: "text-[hsl(var(--success))]" },
  warehouse_approved:   { I: WarehouseIcon,  cls: "text-[hsl(var(--success))]" },
  sales_order_created:  { I: ShoppingCart,   cls: "text-primary" },
};

function fmtTime(iso) {
  try {
    const d = new Date(iso);
    const diff = (Date.now() - d.getTime()) / 1000;
    if (diff < 60) return `${Math.floor(diff)}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return d.toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" });
  } catch { return ""; }
}

export default function OwnerDashboard({ activeSection }) {
  const { kpi, events, productions, stock, salesOrders, transactions } = useApp();

  const completedToday = useMemo(
    () => productions.filter((p) => p.status === "completed").length,
    [productions]
  );

  const Header = (
    <div className="mb-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">
            CONTROL ROOM
          </h1>
          <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
            Ruang Kontrol · Real-time Overview
          </div>
        </div>
        <Badge variant="outline" className="rounded-none border-border font-mono text-[10px] tracking-[0.25em] uppercase">
          <span className="live-dot inline-block w-1.5 h-1.5 bg-[hsl(var(--success))] rounded-full mr-2" />
          Streaming
        </Badge>
      </div>
    </div>
  );

  // Sections — owner role
  if (activeSection === "overview-production") {
    return (
      <div data-testid="owner-production-overview">
        {Header}
        <h2 className="font-display text-2xl font-bold tracking-tight mb-4">Production Overview</h2>
        <Card className="rounded-none border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Status</Th><Th>Operator</Th>
              </tr>
            </thead>
            <tbody>
              {productions.map((p) => (
                <tr key={p.id} className="border-b border-border last:border-0">
                  <Td>{p.fabric_type}</Td><Td>{p.color}</Td>
                  <Td mono>{p.quantity_rolls}</Td>
                  <Td><StatusPill status={p.status} /></Td>
                  <Td mono>{p.operator}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    );
  }
  if (activeSection === "overview-warehouse") {
    return (
      <div data-testid="owner-warehouse-overview">
        {Header}
        <h2 className="font-display text-2xl font-bold tracking-tight mb-4">Warehouse Overview</h2>
        <Card className="rounded-none border-border">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-border"><Th>Fabric</Th><Th>Color</Th><Th>Rolls</Th><Th>Status</Th></tr></thead>
            <tbody>
              {stock.map((s) => (
                <tr key={s.id} className="border-b border-border last:border-0">
                  <Td>{s.fabric_type}</Td><Td>{s.color}</Td>
                  <Td mono>{s.quantity_rolls}</Td>
                  <Td><StatusPill status={s.status} /></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    );
  }
  if (activeSection === "overview-finance") {
    return (
      <div data-testid="owner-finance-overview">
        {Header}
        <h2 className="font-display text-2xl font-bold tracking-tight mb-4">Finance Overview</h2>
        <Card className="rounded-none border-border">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-border"><Th>Ref</Th><Th>Description</Th><Th>Type</Th><Th>Amount</Th></tr></thead>
            <tbody>
              {transactions.map((t) => (
                <tr key={t.id} className="border-b border-border last:border-0">
                  <Td mono>{t.ref}</Td><Td>{t.description}</Td>
                  <Td><StatusPill status={t.type} /></Td>
                  <Td mono className={t.type === "revenue" ? "text-[hsl(var(--success))]" : "text-primary"}>
                    {t.type === "revenue" ? "+" : "−"} {fmtRupiah(t.amount)}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    );
  }
  if (activeSection === "live-feed") {
    return (
      <div data-testid="owner-live-feed-page">
        {Header}
        <h2 className="font-display text-2xl font-bold tracking-tight mb-4">Live Factory Feed</h2>
        <LiveFeedFiltered events={events} />
      </div>
    );
  }

  // Default: dashboard
  return (
    <div data-testid="owner-dashboard">
      {Header}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4" data-testid="kpi-row">
        <KpiCard
          testid="kpi-revenue"
          label="Today's Revenue" sublabel="Pendapatan Hari Ini"
          value={fmtRupiah(kpi.today_revenue)}
          icon={Banknote}
          hint={`${salesOrders.length} total orders`}
          trend="up"
        />
        <KpiCard
          testid="kpi-rolls"
          label="Fabric Rolls Produced" sublabel="Gulungan Diproduksi"
          value={kpi.rolls_produced.toLocaleString("en-US")}
          icon={Factory}
          hint={`${completedToday} runs completed`}
          trend="up"
        />
        <KpiCard
          testid="kpi-pending-stock"
          label="Pending Stock" sublabel="Stok Menunggu"
          value={kpi.pending_stock}
          icon={PackageOpen}
          hint={`${kpi.in_stock_count} in stock`}
          trend={kpi.pending_stock > 0 ? "down" : "up"}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2">
          <LiveFeed events={events} />
        </div>
        <Card className="rounded-none border-border p-6" data-testid="quick-stats">
          <div className="text-[10px] tracking-[0.3em] uppercase text-muted-foreground font-mono mb-4">
            Operational Snapshot · Ringkasan
          </div>
          <ul className="space-y-4 text-sm">
            <Stat label="Active Production" sub="Produksi Aktif" value={kpi.active_production} />
            <Stat label="Pending Approval" sub="Menunggu Persetujuan" value={kpi.pending_stock} />
            <Stat label="In Stock Items" sub="Stok Tersedia" value={kpi.in_stock_count} />
            <Stat label="Pending Orders" sub="Pesanan Tertunda" value={kpi.pending_orders} />
          </ul>
        </Card>
      </div>
    </div>
  );
}

function Stat({ label, sub, value }) {
  return (
    <li className="flex items-center justify-between border-b border-border pb-3 last:border-0">
      <div>
        <div className="font-semibold">{label}</div>
        <div className="text-[10px] tracking-[0.18em] uppercase text-muted-foreground">{sub}</div>
      </div>
      <span className="font-mono text-2xl font-bold">{value}</span>
    </li>
  );
}

function LiveFeedFiltered({ events }) {
  const dr = useDateRange(7);
  const filtered = dr.filter(events, "created_at");
  return (
    <>
      <DateRangeFilter range={dr.range} setRange={dr.setRange} setPreset={dr.setPreset} clear={dr.clear} testid="livefeed-date-filter" />
      <LiveFeed events={filtered} fullHeight />
    </>
  );
}

function LiveFeed({ events, fullHeight = false }) {
  return (
    <Card className="rounded-none border-border" data-testid="live-feed">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border">
        <div>
          <div className="font-display font-bold tracking-tight flex items-center gap-2">
            <Activity className="w-4 h-4 text-primary" />
            Live Factory Feed
          </div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground mt-0.5">
            Umpan Pabrik Langsung
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="live-dot inline-block w-2 h-2 bg-primary rounded-full" />
          <span className="font-mono text-[10px] tracking-[0.25em] uppercase">Socket Stream</span>
        </div>
      </div>
      <ScrollArea className={fullHeight ? "h-[60vh]" : "h-[420px]"}>
        <ul className="divide-y divide-border">
          {events.length === 0 && (
            <li className="px-6 py-10 text-center text-muted-foreground text-sm">
              No events yet — waiting for activity…
            </li>
          )}
          {events.map((ev) => {
            const meta = EVENT_ICONS[ev.kind] || { I: Activity, cls: "" };
            const Icon = meta.I;
            return (
              <li key={ev.id} className="px-6 py-4 flex items-start gap-3 feed-item" data-testid={`event-${ev.kind}`}>
                <div className="w-8 h-8 border border-border bg-accent flex items-center justify-center shrink-0">
                  <Icon className={`w-4 h-4 ${meta.cls}`} strokeWidth={1.75} />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium leading-snug">{ev.message}</div>
                  <div className="flex items-center gap-3 mt-1">
                    <span className="font-mono text-[10px] tracking-[0.2em] uppercase text-muted-foreground">
                      {ev.kind.replace(/_/g, " ")}
                    </span>
                    <span className="font-mono text-[10px] text-muted-foreground">·</span>
                    <span className="font-mono text-[10px] text-muted-foreground">{fmtTime(ev.created_at)}</span>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </ScrollArea>
    </Card>
  );
}

function Th({ children }) {
  return <th className="text-left px-4 py-3 text-[10px] tracking-[0.22em] uppercase text-muted-foreground font-mono font-semibold">{children}</th>;
}
function Td({ children, mono, className = "" }) {
  return <td className={`px-4 py-3 ${mono ? "font-mono" : ""} ${className}`}>{children}</td>;
}
function StatusPill({ status }) {
  const map = {
    active: { txt: "Active", cls: "border-secondary text-secondary" },
    completed: { txt: "Completed", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
    pending: { txt: "Pending", cls: "border-[hsl(var(--warning))] text-[hsl(var(--warning))]" },
    in_stock: { txt: "In Stock", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
    fulfilled: { txt: "Fulfilled", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
    revenue: { txt: "Revenue", cls: "border-[hsl(var(--success))] text-[hsl(var(--success))]" },
    expense: { txt: "Expense", cls: "border-primary text-primary" },
  };
  const m = map[status] || { txt: status, cls: "border-border text-muted-foreground" };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 border ${m.cls} font-mono text-[10px] tracking-[0.18em] uppercase`}>
      {m.txt}
    </span>
  );
}
