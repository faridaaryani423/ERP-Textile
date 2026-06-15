import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from "react";
import { api } from "../lib/api";
import { useAuth } from "./AuthContext";

const AppContext = createContext(null);

export const ROLES = [
  { id: "owner",      en: "Owner",      id_label: "Pemilik" },
  { id: "production", en: "Production", id_label: "Produksi" },
  { id: "warehouse",  en: "Warehouse",  id_label: "Gudang" },
  { id: "purchasing", en: "Purchasing", id_label: "Pembelian" },
  { id: "sales",      en: "Sales",      id_label: "Penjualan" },
  { id: "accounting", en: "Accounting", id_label: "Akuntansi" },
];
export const ROLE_LABEL = Object.fromEntries(ROLES.map((r) => [r.id, r]));

const THEME_KEY = "erp_theme";
const ACTIVE_ROLE_KEY = "erp_active_role";

// Preferred default: owner first, then declared order
function pickDefaultRole(userRoles = []) {
  if (!userRoles.length) return "owner";
  if (userRoles.includes("owner")) return "owner";
  return userRoles[0];
}

export function AppProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const userRoles = user?.roles || [];

  const [activeRole, setActiveRoleState] = useState(() => localStorage.getItem(ACTIVE_ROLE_KEY) || "owner");
  // Whenever the logged-in user changes, reconcile activeRole with what they actually have
  useEffect(() => {
    if (!user) return;
    const stored = localStorage.getItem(ACTIVE_ROLE_KEY);
    const next = stored && userRoles.includes(stored) ? stored : pickDefaultRole(userRoles);
    setActiveRoleState(next);
    localStorage.setItem(ACTIVE_ROLE_KEY, next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id, userRoles.join(",")]);

  const setActiveRole = (r) => {
    if (!userRoles.includes(r)) return;
    setActiveRoleState(r);
    localStorage.setItem(ACTIVE_ROLE_KEY, r);
  };
  const role = activeRole;

  const [theme, setTheme] = useState(() => localStorage.getItem(THEME_KEY) || "light");

  const [productions, setProductions] = useState([]);
  const [stock, setStock] = useState([]);
  const [salesOrders, setSalesOrders] = useState([]);
  const [purchaseOrders, setPurchaseOrders] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [events, setEvents] = useState([]);
  const [receivables, setReceivables] = useState({ items: [], total_outstanding: 0, count: 0 });
  const [payables, setPayables] = useState({ items: [], total_outstanding: 0, count: 0 });
  const [kpi, setKpi] = useState({
    today_revenue: 0, rolls_produced: 0, pending_stock: 0,
    active_production: 0, in_stock_count: 0, pending_orders: 0,
    total_receivables: 0, total_payables: 0,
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
      const [p, s, so, po, tx, ev, k, rc, pb] = await Promise.all([
        api.listProductions(),
        api.listStock(),
        api.listSalesOrders(),
        api.listPurchaseOrders(),
        api.listTransactions(),
        api.listEvents(30),
        api.getKpi(),
        api.getReceivables(),
        api.getPayables(),
      ]);
      setProductions(p); setStock(s);
      setSalesOrders(so); setPurchaseOrders(po);
      setTransactions(tx); setEvents(ev); setKpi(k);
      setReceivables(rc); setPayables(pb);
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
        try { await api.seed(); } catch (_e) { /* already seeded */ }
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
  const updateSalesPayment = async (id, amount_paid) => {
    await api.updateSalesPayment(id, amount_paid);
    await refetchAll();
  };
  const createPurchaseOrder = async (payload) => {
    const created = await api.createPurchaseOrder(payload);
    await refetchAll();
    return created;
  };
  const updatePurchasePayment = async (id, amount_paid) => {
    await api.updatePurchasePayment(id, amount_paid);
    await refetchAll();
  };

  const value = {
    role, activeRole, setActiveRole, userRoles,
    theme, setTheme,
    productions, stock, salesOrders, purchaseOrders,
    transactions, events, kpi, receivables, payables,
    loading,
    refetchAll,
    createProduction, completeProduction, approveStock,
    createSalesOrder, updateSalesPayment,
    createPurchaseOrder, updatePurchasePayment,
  };
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be inside AppProvider");
  return ctx;
};
