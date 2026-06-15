import { http } from "../context/AuthContext";

export const api = {
  seed: () => http.post("/seed"),
  // Productions
  listProductions: (status) =>
    http.get("/productions", { params: status ? { status } : {} }).then((r) => r.data),
  createProduction: (payload) => http.post("/productions", payload).then((r) => r.data),
  completeProduction: (id) => http.patch(`/productions/${id}/complete`).then((r) => r.data),
  // Warehouse
  listStock: (status) =>
    http.get("/warehouse/stock", { params: status ? { status } : {} }).then((r) => r.data),
  approveStock: (id) => http.post(`/warehouse/${id}/approve`).then((r) => r.data),
  // Sales
  listSalesOrders: () => http.get("/sales-orders").then((r) => r.data),
  createSalesOrder: (payload) => http.post("/sales-orders", payload).then((r) => r.data),
  // Accounting
  listTransactions: () => http.get("/transactions").then((r) => r.data),
  // Events / KPI
  listEvents: (limit = 30) => http.get("/events", { params: { limit } }).then((r) => r.data),
  getKpi: () => http.get("/dashboard/kpi").then((r) => r.data),
  // Users
  listUsers: () => http.get("/users").then((r) => r.data),
  createUser: (payload) => http.post("/users", payload).then((r) => r.data),
  updateUser: (id, payload) => http.patch(`/users/${id}`, payload).then((r) => r.data),
  deleteUser: (id) => http.delete(`/users/${id}`).then((r) => r.data),
};
