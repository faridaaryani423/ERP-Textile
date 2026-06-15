import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const http = axios.create({
  baseURL: API,
  headers: { "Content-Type": "application/json" },
});

export const api = {
  seed: () => http.post("/seed"),
  // Productions
  listProductions: (status) =>
    http.get("/productions", { params: status ? { status } : {} }).then((r) => r.data),
  createProduction: (payload) => http.post("/productions", payload).then((r) => r.data),
  completeProduction: (id) =>
    http.patch(`/productions/${id}/complete`).then((r) => r.data),
  // Warehouse
  listStock: (status) =>
    http.get("/warehouse/stock", { params: status ? { status } : {} }).then((r) => r.data),
  approveStock: (id) => http.post(`/warehouse/${id}/approve`).then((r) => r.data),
  // Sales
  listSalesOrders: () => http.get("/sales-orders").then((r) => r.data),
  createSalesOrder: (payload) => http.post("/sales-orders", payload).then((r) => r.data),
  // Accounting
  listTransactions: () => http.get("/transactions").then((r) => r.data),
  // Events
  listEvents: (limit = 30) =>
    http.get("/events", { params: { limit } }).then((r) => r.data),
  // KPI
  getKpi: () => http.get("/dashboard/kpi").then((r) => r.data),
};
