import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from "react";
import { api } from "../lib/api";
import { useAuth } from "./AuthContext";

const AppContext = createContext(null);

export const ROLES = [
  { id: "owner",      en: "Owner",      id_label: "Pemilik" },
  { id: "production", en: "Production", id_label: "Produksi" },
  { id: "warehouse",  en: "Warehouse",  id_label: "Gudang" },
  { id: "sales",      en: "Sales",      id_label: "Penjualan" },
  { id: "accounting", en: "Accounting", id_label: "Akuntansi" },
];

const THEME_KEY = "erp_theme";

export function AppProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const role = user?.role || "owner";

  const [theme, setTheme] = useState(() => localStorage.getItem(THEME_KEY) || "light");

  const [productions, setProductions] = useState([]);
  const [stock, setStock] = useState([]);
  const [salesOrders, setSalesOrders] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [events, setEvents] = useState([]);
  const [kpi, setKpi] = useState({
    today_revenue: 0, rolls_produced: 0, pending_stock: 0,
    active_production: 0, in_stock_count: 0, pending_orders: 0,
  });
  const [loading, setLoading] = useState(true);
  const seededRef = useRef(false);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") root.classList.add("dark");
    else root.classList.remove("dark");
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);

  const refetchAll = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const [p, s, so, tx, ev, k] = await Promise.all([
        api.listProductions(),
        api.listStock(),
        api.listSalesOrders(),
        api.listTransactions(),
        api.listEvents(30),
        api.getKpi(),
      ]);
      setProductions(p); setStock(s); setSalesOrders(so);
      setTransactions(tx); setEvents(ev); setKpi(k);
    } catch (e) {
      console.error("refetchAll failed", e);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated) { setLoading(false); return; }
    (async () => {
      setLoading(true);
      if (!seededRef.current) {
        seededRef.current = true;
        try { await api.seed(); } catch (e) { /* already seeded */ }
      }
      await refetchAll();
      setLoading(false);
    })();
  }, [isAuthenticated, refetchAll]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const t = setInterval(refetchAll, 4000);
    return () => clearInterval(t);
  }, [isAuthenticated, refetchAll]);

  const createProduction = async (payload) => {
    const created = await api.createProduction(payload);
    await refetchAll();
    return created;
  };
  const completeProduction = async (id) => {
    await api.completeProduction(id);
    await refetchAll();
  };
  const approveStock = async (id) => {
    await api.approveStock(id);
    await refetchAll();
  };
  const createSalesOrder = async (payload) => {
    const created = await api.createSalesOrder(payload);
    await refetchAll();
    return created;
  };

  const value = {
    role,
    theme, setTheme,
    productions, stock, salesOrders, transactions, events, kpi,
    loading,
    refetchAll,
    createProduction, completeProduction, approveStock, createSalesOrder,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be inside AppProvider");
  return ctx;
};
