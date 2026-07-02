import { http } from "../context/AuthContext";

export const api = {
  seed: (force = false) => http.post(`/seed${force ? "?force=true" : ""}`),
  // Productions
  listProductions: () => http.get("/productions").then((r) => r.data),
  createProduction: (p) => http.post("/productions", p).then((r) => r.data),
  completeProduction: (id) => http.patch(`/productions/${id}/complete`).then((r) => r.data),
  updateProductionProgress: (id, weights) =>
    http.patch(`/productions/${id}/progress`, { weights }).then((r) => r.data),
  // Warehouse (roll-based)
  listStock: () => http.get("/warehouse/stock").then((r) => r.data),
  listInbound: () => http.get("/warehouse/inbound").then((r) => r.data),
  listRolls: (params) => http.get("/rolls", { params: params || {} }).then((r) => r.data),
  scanInRoll: (roll_code) => http.post("/warehouse/scan-in", { roll_code }).then((r) => r.data),
  getRoll: (code) => http.get(`/rolls/${encodeURIComponent(code)}`).then((r) => r.data),
  // Price & Customer databases
  listPrices: () => http.get("/prices").then((r) => r.data),
  upsertPrice: (code, price_per_kg) => http.put(`/prices/${encodeURIComponent(code)}`, { price_per_kg }).then((r) => r.data),
  listCustomers: () => http.get("/customers").then((r) => r.data),
  getSalesAnalytics: () => http.get("/analytics/sales").then((r) => r.data),
  // Item Codes
  itemCatalog: () => http.get("/items/catalog").then((r) => r.data),
  itemTypes: () => http.get("/items/types").then((r) => r.data),
  lookupItem: (code) => http.get(`/items/lookup/${encodeURIComponent(code)}`).then((r) => r.data),
  // Sales
  listSalesOrders: () => http.get("/sales-orders").then((r) => r.data),
  getSalesOrder: (id) => http.get(`/sales-orders/${id}`).then((r) => r.data),
  createSalesOrder: (p) => http.post("/sales-orders", p).then((r) => r.data),
  updateSalesPayment: (id, amount_paid) =>
    http.patch(`/sales-orders/${id}/payment`, { amount_paid }).then((r) => r.data),
  // Shipments
  listShipments: (order_id) => http.get("/shipments", { params: order_id ? { order_id } : {} }).then((r) => r.data),
  createShipment: (p) => http.post("/shipments", p).then((r) => r.data),
  // Purchasing
  listPurchaseOrders: () => http.get("/purchase-orders").then((r) => r.data),
  createPurchaseOrder: (p) => http.post("/purchase-orders", p).then((r) => r.data),
  updatePurchasePayment: (id, amount_paid) =>
    http.patch(`/purchase-orders/${id}/payment`, { amount_paid }).then((r) => r.data),
  // Accounting / Events / KPI
  listTransactions: () => http.get("/transactions").then((r) => r.data),
  getReceivables: () => http.get("/accounting/receivables").then((r) => r.data),
  getPayables: () => http.get("/accounting/payables").then((r) => r.data),
  listEvents: (limit = 30) => http.get("/events", { params: { limit } }).then((r) => r.data),
  getKpi: () => http.get("/dashboard/kpi").then((r) => r.data),
  // Users
  listUsers: () => http.get("/users").then((r) => r.data),
  createUser: (p) => http.post("/users", p).then((r) => r.data),
  updateUser: (id, p) => http.patch(`/users/${id}`, p).then((r) => r.data),
  deleteUser: (id) => http.delete(`/users/${id}`).then((r) => r.data),
};
