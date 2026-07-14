import React, { createContext, useContext, useEffect, useState, useCallback, useRef } from "react";
import { api } from "../lib/api";
import { useAuth } from "./AuthContext";
import { API } from "./AuthContext";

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

function pickDefaultRole(userRoles = []) {
  if (!userRoles.length) return "owner";
  if (userRoles.includes("owner")) return "owner";
  return userRoles[0];
}

export function AppProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const userRoles = user?.roles || [];

  const [activeRole, setActiveRoleState] = useState(() => localStorage.getItem(ACTIVE_ROLE_KEY) || "owner");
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
  const [celupanProductions, setCelupanProductions] = useState([]);
  const [stock, setStock] = useState([]);
  const [celupanStock, setCelupanStock] = useState([]);
  const [inbound, setInbound] = useState([]);
  const [celupanInbound, setCelupanInbound] = useState([]);
  const [kainOutbound, setKainOutbound] = useState([]);
  const [celupanOutbound, setCelupanOutbound] = useState([]);
  const [dyeJobs, setDyeJobs] = useState([]);
  const [prices, setPrices] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [salesOrders, setSalesOrders] = useState([]);
  const [shipments, setShipments] = useState([]);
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
      const [p, cp, s, cs, ib, cib, ko, co, dj, so, sh, po, tx, ev, k, rc, pb, pr, cu, vn] = await Promise.all([
        api.listProductions("kain"), api.listProductions("celupan"),
        api.listStock("kain"), api.listStock("celupan"),
        api.listInbound("kain"), api.listInbound("celupan"),
        api.listOutbound("kain"), api.listOutbound("celupan"), api.listDyeJobs(),
        api.listSalesOrders(), api.listShipments(), api.listPurchaseOrders(), api.listTransactions(),
        api.listEvents(30), api.getKpi(), api.getReceivables(), api.getPayables(),
        api.listPrices(), api.listCustomers(), api.listVendors(),
      ]);
      setProductions(p); setCelupanProductions(cp);
      setStock(s); setCelupanStock(cs); setInbound(ib); setCelupanInbound(cib);
      setKainOutbound(ko); setCelupanOutbound(co); setDyeJobs(dj);
      setSalesOrders(so); setShipments(sh); setPurchaseOrders(po);
      setTransactions(tx); setEvents(ev); setKpi(k);
      setReceivables(rc); setPayables(pb); setPrices(pr); setCustomers(cu); setVendors(vn);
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
        if (userRoles.includes("owner")) {
          try { await api.seed(); } catch (_e) {}
        }
      }
      await refetchAll();
      setLoading(false);
    })();
  }, [isAuthenticated, refetchAll]);

  useEffect(() => {
    if (!isAuthenticated) return;
    // Real-time updates via Server-Sent Events; refetch on every backend mutation.
    const token = localStorage.getItem("erp_token");
    let debounce = null;
    const scheduleRefetch = () => {
      if (debounce) return;
      debounce = setTimeout(() => { debounce = null; refetchAll(); }, 300);
    };
    let es = null;
    if (token && typeof window !== "undefined" && "EventSource" in window) {
      es = new EventSource(`${API}/events/stream?token=${encodeURIComponent(token)}`);
      es.addEventListener("factory_event", scheduleRefetch);
    }
    // Safety-net poll (much lighter than before) in case SSE is unavailable.
    const t = setInterval(refetchAll, 20000);
    return () => {
      if (debounce) clearTimeout(debounce);
      if (es) es.close();
      clearInterval(t);
    };
  }, [isAuthenticated, refetchAll]);

  const createProduction = async (p) => { const r = await api.createProduction(p); await refetchAll(); return r; };
  const createCelupan = async (p) => { const r = await api.createCelupan(p); await refetchAll(); return r; };
  const updateProductionProgress = async (id, weights) => { const r = await api.updateProductionProgress(id, weights); await refetchAll(); return r; };
  const scanInRoll = async (roll_code, expected_type) => { const r = await api.scanInRoll(roll_code, expected_type); await refetchAll(); return r; };
  const updatePrice = async (code, price) => { const r = await api.upsertPrice(code, price); await refetchAll(); return r; };
  const createSalesOrder = async (p) => { const r = await api.createSalesOrder(p); await refetchAll(); return r; };
  const updateSalesPayment = async (id, amt) => { const r = await api.updateSalesPayment(id, amt); await refetchAll(); return r; };
  const createShipment = async (p) => { const r = await api.createShipment(p); await refetchAll(); return r; };
  const createPurchaseOrder = async (p) => { const r = await api.createPurchaseOrder(p); await refetchAll(); return r; };
  const createVendor = async (p) => { const r = await api.createVendor(p); await refetchAll(); return r; };
  const updatePurchasePayment = async (id, amt) => { await api.updatePurchasePayment(id, amt); await refetchAll(); };
  const setDyePrice = async (id, price) => { const r = await api.setDyePrice(id, price); await refetchAll(); return r; };
  const payDyeJob = async (id, amt) => { const r = await api.payDyeJob(id, amt); await refetchAll(); return r; };

  const value = {
    role, activeRole, setActiveRole, userRoles,
    theme, setTheme,
    productions, celupanProductions, stock, celupanStock, inbound, celupanInbound,
    kainOutbound, celupanOutbound, dyeJobs,
    prices, customers, salesOrders, shipments, purchaseOrders,
    transactions, events, kpi, receivables, payables,
    loading, refetchAll,
    createProduction, createCelupan, updateProductionProgress, scanInRoll, updatePrice,
    createSalesOrder, updateSalesPayment, createShipment, getRoll: api.getRoll,
    createPurchaseOrder, updatePurchasePayment, setDyePrice, payDyeJob,
    vendors, createVendor,
  };
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be inside AppProvider");
  return ctx;
};
