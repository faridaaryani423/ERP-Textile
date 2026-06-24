import React, { useEffect, useState } from "react";
import Sidebar from "./Sidebar";
import Header from "./Header";
import { useApp } from "../../context/AppContext";
import OwnerDashboard from "../../pages/OwnerDashboard";
import Production from "../../pages/Production";
import Warehouse from "../../pages/Warehouse";
import Sales from "../../pages/Sales";
import Purchasing from "../../pages/Purchasing";
import Accounting from "../../pages/Accounting";
import UserAdmin from "../../pages/UserAdmin";
import ItemMaster from "../../pages/ItemMaster";

const DEFAULT_SECTION = {
  owner: "dashboard",
  production: "input-production",
  warehouse: "inbound-pending",
  purchasing: "create-po",
  sales: "create-order",
  accounting: "transactions",
};

export default function MainLayout() {
  const { role, loading } = useApp();
  const [activeSection, setActiveSection] = useState(DEFAULT_SECTION[role]);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setActiveSection(DEFAULT_SECTION[role] || "dashboard");
  }, [role]);

  const renderContent = () => {
    if (loading) {
      return (
        <div className="flex items-center justify-center h-[60vh]" data-testid="app-loading">
          <div className="text-center">
            <div className="font-display text-2xl tracking-tighter">LOADING…</div>
            <div className="font-mono text-[11px] tracking-[0.3em] uppercase text-muted-foreground mt-2">Memuat data</div>
          </div>
        </div>
      );
    }
    if (role === "owner" && activeSection === "users") return <UserAdmin />;
    if (role === "warehouse" && activeSection === "item-master") return <ItemMaster />;
    switch (role) {
      case "owner":      return <OwnerDashboard activeSection={activeSection} />;
      case "production": return <Production activeSection={activeSection} />;
      case "warehouse":  return <Warehouse activeSection={activeSection} />;
      case "purchasing": return <Purchasing activeSection={activeSection} />;
      case "sales":      return <Sales activeSection={activeSection} />;
      case "accounting": return <Accounting activeSection={activeSection} />;
      default:           return <OwnerDashboard activeSection={activeSection} />;
    }
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground" data-testid="main-layout">
      <Sidebar activeSection={activeSection} onSelect={setActiveSection}
        mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0">
        <Header onMenuClick={() => setMobileOpen(true)} />
        <main className="flex-1 p-4 md:p-8" data-testid="main-content">{renderContent()}</main>
      </div>
    </div>
  );
}
