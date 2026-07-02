import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Card } from "../components/ui/card";
import { fmtIDR } from "../lib/payment.jsx";
import { TrendingUp, Loader2, Users, Package, Wallet, Scale } from "lucide-react";
import {
  ResponsiveContainer, BarChart, Bar, LineChart, Line, XAxis, YAxis,
  CartesianGrid, Tooltip, Cell,
} from "recharts";

const BAR_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FB8C00", "#8E24AA", "#00897B"];

export default function SalesAnalytics() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let on = true;
    api.getSalesAnalytics().then((d) => { if (on) { setData(d); setLoading(false); } })
      .catch(() => on && setLoading(false));
    return () => { on = false; };
  }, []);

  if (loading) {
    return <div className="flex items-center justify-center h-64 text-muted-foreground" data-testid="analytics-loading">
      <Loader2 className="w-6 h-6 animate-spin mr-2" /> Memuat analitik…
    </div>;
  }
  if (!data) return <div className="text-muted-foreground" data-testid="analytics-error">Gagal memuat analitik.</div>;

  const { monthly, top_customers, top_products, summary } = data;
  const kFmt = (n) => `Rp ${(n / 1e6).toFixed(1)}jt`;

  return (
    <div data-testid="sales-analytics-page">
      <div className="mb-8">
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">SALES ANALYTICS</h1>
        <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">
          Analitik Penjualan · Tren · Top Customer · Produk Terlaris
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <Stat icon={Package} label="Total Orders" value={summary.orders} />
        <Stat icon={Scale} label="Total Kg Terjual" value={`${summary.total_kg.toLocaleString("id-ID")} kg`} />
        <Stat icon={TrendingUp} label="Total Revenue" value={fmtIDR(summary.revenue)} accent />
        <Stat icon={Wallet} label="Outstanding" value={fmtIDR(summary.outstanding)} warn />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <ChartCard title="Revenue per Bulan" sub="6 Bulan Terakhir" testid="chart-revenue">
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={monthly} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
              <XAxis dataKey="month" tick={{ fontSize: 11, fontFamily: "monospace" }} stroke="hsl(var(--muted-foreground))" />
              <YAxis tickFormatter={kFmt} tick={{ fontSize: 10, fontFamily: "monospace" }} stroke="hsl(var(--muted-foreground))" width={64} />
              <Tooltip formatter={(v) => fmtIDR(v)} contentStyle={{ borderRadius: 0, fontFamily: "monospace", fontSize: 12 }} />
              <Line type="monotone" dataKey="revenue" stroke="#E53935" strokeWidth={2.5} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Volume (Kg) per Bulan" sub="6 Bulan Terakhir" testid="chart-kg">
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={monthly} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
              <XAxis dataKey="month" tick={{ fontSize: 11, fontFamily: "monospace" }} stroke="hsl(var(--muted-foreground))" />
              <YAxis tick={{ fontSize: 10, fontFamily: "monospace" }} stroke="hsl(var(--muted-foreground))" width={44} />
              <Tooltip formatter={(v) => `${v} kg`} contentStyle={{ borderRadius: 0, fontFamily: "monospace", fontSize: 12 }} />
              <Bar dataKey="kg" fill="#1E88E5" />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Produk Terlaris" sub="Berdasarkan Kg Terjual" testid="chart-products">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={top_products} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 10, fontFamily: "monospace" }} stroke="hsl(var(--muted-foreground))" />
              <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 10 }} stroke="hsl(var(--muted-foreground))" />
              <Tooltip formatter={(v) => `${v} kg`} contentStyle={{ borderRadius: 0, fontFamily: "monospace", fontSize: 12 }} />
              <Bar dataKey="kg">
                {top_products.map((_, i) => <Cell key={i} fill={BAR_COLORS[i % BAR_COLORS.length]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Top Customers" sub="Berdasarkan Nilai Pembelian" testid="chart-customers" icon={Users}>
          <div className="divide-y divide-border" data-testid="top-customers-list">
            {top_customers.length === 0 && <div className="py-8 text-center text-muted-foreground text-sm">Belum ada data.</div>}
            {top_customers.map((c, i) => {
              const max = top_customers[0]?.value || 1;
              return (
                <div key={c.name} className="py-3" data-testid={`top-customer-${i}`}>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="font-semibold text-sm flex items-center gap-2">
                      <span className="w-5 h-5 flex items-center justify-center bg-primary text-primary-foreground font-mono text-[10px] font-bold">{i + 1}</span>
                      {c.name}
                    </span>
                    <span className="font-mono text-sm font-bold">{fmtIDR(c.value)}</span>
                  </div>
                  <div className="h-2 bg-accent">
                    <div className="h-full bg-secondary" style={{ width: `${(c.value / max) * 100}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </ChartCard>
      </div>
    </div>
  );
}

function Stat({ icon: Icon, label, value, accent, warn }) {
  return (
    <Card className="rounded-none border-border p-4" data-testid={`stat-${label}`}>
      <div className="flex items-center gap-2 text-[10px] tracking-[0.2em] uppercase text-muted-foreground font-mono mb-2">
        <Icon className="w-3.5 h-3.5" /> {label}
      </div>
      <div className={`font-display font-black text-2xl tracking-tighter ${accent ? "text-primary" : warn ? "text-[hsl(var(--warning))]" : ""}`}>{value}</div>
    </Card>
  );
}

function ChartCard({ title, sub, children, testid, icon: Icon = TrendingUp }) {
  return (
    <Card className="rounded-none border-border" data-testid={testid}>
      <div className="px-6 py-4 border-b border-border flex items-center gap-3">
        <Icon className="w-4 h-4 text-secondary" />
        <div>
          <div className="font-display font-bold tracking-tight">{title}</div>
          <div className="text-[10px] tracking-[0.22em] uppercase text-muted-foreground">{sub}</div>
        </div>
      </div>
      <div className="p-4">{children}</div>
    </Card>
  );
}
