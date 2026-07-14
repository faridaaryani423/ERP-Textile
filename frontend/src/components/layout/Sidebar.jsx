import React from "react";
import { useApp } from "../../context/AppContext";
import twinLogo from "../../assets/twin-logo.png";
import {
  LayoutDashboard, Factory, Warehouse as WarehouseIcon, ShoppingCart,
  Receipt, Activity, Boxes, FileText, ClipboardList, BookOpenCheck, TrendingUp, Users,
  ShoppingBag, Truck, CreditCard, HandCoins, ScanLine, PackageCheck, Package, Tag, Contact, BarChart3,
} from "lucide-react";

const NAV = {
  owner: [
    { key: "dashboard", en: "Dashboard", id: "Dasbor", icon: LayoutDashboard },
    { key: "live-feed", en: "Live Feed", id: "Umpan Langsung", icon: Activity },
    { key: "overview-production", en: "Production Overview", id: "Tinjauan Produksi", icon: Factory },
    { key: "overview-warehouse", en: "Warehouse Overview", id: "Tinjauan Gudang", icon: WarehouseIcon },
    { key: "overview-finance", en: "Finance Overview", id: "Tinjauan Keuangan", icon: TrendingUp },
    { key: "sales-analytics", en: "Sales Analytics", id: "Analitik Penjualan", icon: BarChart3 },
    { key: "users", en: "User Administration", id: "Administrasi Pengguna", icon: Users },
  ],
  production: [
    { key: "input-kain", en: "Input Produksi Kain", id: "Input Produksi Kain", icon: Factory },
    { key: "active-kain", en: "Active Production Kain", id: "Produksi Kain Aktif", icon: ClipboardList },
    { key: "history-kain", en: "Completed & Received Kain", id: "Kain Selesai & Diterima", icon: PackageCheck },
    { key: "input-celupan", en: "Input Produksi Celupan", id: "Input Produksi Celupan", icon: Factory },
    { key: "active-celupan", en: "Active Production Celupan", id: "Produksi Celupan Aktif", icon: ClipboardList },
    { key: "history-celupan", en: "Completed & Received Celupan", id: "Celupan Selesai & Diterima", icon: PackageCheck },
  ],
  warehouse: [
    { key: "inbound-kain", en: "Inbound Kain · Scan In", id: "Masuk Kain · Scan", icon: ScanLine },
    { key: "stock-kain", en: "In Stock Kain", id: "Stok Kain", icon: WarehouseIcon },
    { key: "outbound-kain", en: "Outbound Kain · to Vendor", id: "Keluar Kain · ke Vendor", icon: Truck },
    { key: "inbound-celupan", en: "Inbound Celupan · Scan In", id: "Masuk Celupan · Scan", icon: ScanLine },
    { key: "stock-celupan", en: "In Stock Celupan", id: "Stok Celupan", icon: Boxes },
    { key: "outbound-celupan", en: "Outbound Celupan · to Customer", id: "Keluar Celupan · ke Customer", icon: Truck },
  ],
  purchasing: [
    { key: "create-po", en: "Create Purchase Order", id: "Buat Pesanan Pembelian", icon: ShoppingBag },
    { key: "po-list", en: "Purchase Orders", id: "Daftar PO", icon: Truck },
    { key: "vendors", en: "Vendor Database", id: "Database Vendor", icon: Contact },
    { key: "dye-jobs", en: "Dyeing Work Orders", id: "Pekerjaan Celupan", id2: "Celupan", icon: Package },
    { key: "po-payables", en: "Pending to Suppliers", id: "Hutang ke Pemasok", icon: HandCoins },
  ],
  sales: [
    { key: "create-order", en: "Create Sales Order", id: "Buat Pesanan", icon: ShoppingCart },
    { key: "orders-list", en: "Sales Orders", id: "Daftar Pesanan", icon: FileText },
    { key: "price-list", en: "Price Database", id: "Database Harga", icon: Tag },
    { key: "customers", en: "Customer Database", id: "Database Pelanggan", icon: Contact },
    { key: "sales-analytics", en: "Sales Analytics", id: "Analitik Penjualan", icon: BarChart3 },
    { key: "shipment-status", en: "Shipment Status", id: "Status Pengiriman", icon: Truck },
    { key: "sales-receivables", en: "Pending from Clients", id: "Piutang Pelanggan", icon: CreditCard },
  ],
  accounting: [
    { key: "transactions", en: "Recent Transactions", id: "Transaksi Terbaru", icon: Receipt },
    { key: "receivables", en: "Receivables · Debt", id: "Piutang", icon: CreditCard },
    { key: "payables", en: "Payables · Credit", id: "Hutang", icon: HandCoins },
    { key: "ledger", en: "General Ledger", id: "Buku Besar", icon: BookOpenCheck },
  ],
};

export function Sidebar({ activeSection, onSelect, mobileOpen, onClose }) {
  const { role } = useApp();
  const items = NAV[role] || [];

  const content = (
    <nav className="flex flex-col h-full" data-testid="sidebar-nav">
      <div className="px-6 py-6 border-b border-border">
        <div className="flex items-center gap-3">
          <img src={twinLogo} alt="Twin Textil" className="w-9 h-9 object-contain" data-testid="sidebar-logo" />
          <div>
            <div className="font-display font-black text-lg tracking-tighter leading-none">TWIN TEXTIL</div>
            <div className="text-[9px] tracking-[0.25em] uppercase text-muted-foreground mt-1">ERP · v1.0</div>
          </div>
        </div>
      </div>
      <div className="px-3 py-4 flex-1 overflow-y-auto">
        <div className="px-3 mb-3">
          <div className="text-[9px] tracking-[0.3em] uppercase text-muted-foreground font-mono">{role} Module</div>
        </div>
        <ul className="space-y-1">
          {items.map((it) => {
            const Icon = it.icon;
            const active = activeSection === it.key;
            return (
              <li key={it.key}>
                <button
                  data-testid={`nav-${it.key}`}
                  onClick={() => { onSelect(it.key); onClose?.(); }}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 text-left transition-colors border-l-2 ${
                    active ? "border-primary bg-accent text-foreground"
                           : "border-transparent text-muted-foreground hover:text-foreground hover:bg-accent/50"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" strokeWidth={1.75} />
                  <div className="flex flex-col leading-tight">
                    <span className="text-sm font-semibold">{it.en}</span>
                    <span className="text-[9px] tracking-[0.15em] uppercase opacity-70">{it.id}</span>
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
      <div className="border-t border-border px-5 py-4">
        <div className="text-[9px] tracking-[0.25em] uppercase text-muted-foreground font-mono">Build · 2026.02</div>
        <div className="text-xs mt-1 font-mono text-muted-foreground">CV TWIN TEXTIL</div>
      </div>
    </nav>
  );

  return (
    <>
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-border bg-card flex-col" data-testid="sidebar-desktop">
        {content}
      </aside>
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex" data-testid="sidebar-mobile">
          <div className="absolute inset-0 bg-black/60" onClick={onClose} data-testid="sidebar-backdrop" />
          <aside className="relative w-72 bg-card border-r border-border h-full flex flex-col">{content}</aside>
        </div>
      )}
    </>
  );
}

export default Sidebar;
