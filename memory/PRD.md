# TEXTILA ERP — Textile Manufacturing & Retail (Mockup → MVP)


## Iteration 22 (2026-06) — Sales: cetak Invoice customer + Kwitansi (resi) pembayaran

- **Cetak Invoice**: tombol "Invoice" di tiap baris Sales Order (`btn-invoice-<order>`) membuka dokumen invoice cetak (header perusahaan, **nomor otomatis** `INV-<seq>` dari order number, bill-to customer, tabel roll/kg/harga/subtotal, total, sudah dibayar, sisa tagihan, due date). Helper `frontend/src/lib/salesDocs.js` → `printInvoice(order)`.
- **Kwitansi / Resi pembayaran**: setiap update payment kini menghasilkan resi dengan **nomor otomatis** `RCP-<n>` (persisten di koleksi `payments`). Backend `PATCH /sales-orders/{id}/payment` mengembalikan `receipt` + menyimpan doc. Frontend auto-print kwitansi setelah save (`printPaymentReceipt`), menampilkan jumlah diterima, kumulatif, sisa, cap LUNAS bila lunas. Resi lama bisa **dicetak ulang** dari baris order yang diperluas (`order-receipts-<order>` → `btn-receipt-<RCP>`).
- Backend: `list/get sales-orders` melampirkan `o.payments[]`; seed membuat resi `RCP-5001` untuk order yang sudah lunas; koleksi `payments` masuk daftar reset seed.
- **Status uji**: testing_agent frontend **100% PASS** (iteration_18) — invoice popup INV-1001, auto-print kwitansi RCP-xxxx + toast, reprint dari riwayat, tanpa mengganggu expand row.


## Iteration 21 (2026-06) — Celupan multi job-type, Warehouse outbound scan-based, Vendor Database

- **(1) Jenis Pekerjaan = checkbox multi-select**: Form Produksi Celupan kini bisa memilih Celupan, Garukan, atau **keduanya**. Frontend kirim `job_type` gabungan (`"Celupan + Garukan"`). Backend `create_celupan` mem-parse token (split `+`/`,`), validasi subset {Celupan,Garukan}, dedupe.
- **(2) Outbound Warehouse scan-based (hapus "Kirim Semua")**: Outbound Kain→Vendor & Celupan→Customer kini pakai dialog **Scan & Kirim** (`OutboundScanDialog`). Operator scan tiap kode roll (partial diperbolehkan); roll di luar kiriman ditolak ("bukan bagian kiriman ini"); "Buat Surat Jalan" → `POST /shipments {roll_codes}` (subset) → SJ otomatis dengan **kg per roll**, lalu auto-print. Sisa roll berkurang; batch SJ berikutnya menyusul.
- **(3) Vendor Database (Purchasing)**: menu baru `nav-vendors`. Form tambah vendor (nama/alamat/kontak PIC → `POST /vendors`). Tabel vendor + expand: alamat & PIC, **riwayat pekerjaan celupan** (dye jobs, total/dibayar/outstanding, status Lunas), **record surat jalan** kirim kain (SJ no, roll, kg). Backend `GET /vendors` agregasi dye_jobs + shipments(shipment_type=celupan) + koleksi `vendors`. Vendor auto-upsert saat celupan dibuat (pindah dari koleksi `customers` → `vendors`). Seed: vendors + alamat/PIC + surat-jalan kain riil.
- **Status uji**: testing_agent **100% PASS** (iteration_17, backend 5/5 + frontend 5/5). Testing agent memperbaiki 1 bug seed yang saya perkenalkan (shadowing var `g` → `gl`) yang membuat `GET /productions` 500.


## Iteration 20 (2026-06) — Indikator "Roll Dikunci Oleh" di Stok Gudang

- **P1 selesai**: Di dialog detail roll (`RollDetailDialog`, dipakai Stok Gudang Kain/Celupan), setiap roll ber-status `reserved` kini menampilkan badge **"Terkunci oleh"** — proses yang mengunci (Celupan `item_code` / Sales Order `order_number`) + tujuan (→ Vendor / → Customer). Kartu roll terkunci diberi border warna warning.
- Backend `GET /warehouse/stock` kini memanggil `_annotate_locks()` yang melampirkan `roll["locked_by"] = {kind, ref, dest, dest_label}` pada roll reserved (lookup batch ke `productions`/`sales_orders`, tanpa N+1). Roll non-reserved tak diberi field.
- **Status uji**: testing_agent frontend **100% PASS** (iteration_16) — badge muncul pas jumlah "Terkunci", teks & border benar, roll in_stock tidak menampilkan badge, toggle QR/Barcode & print tetap jalan. Backend diverifikasi via curl (SO-1001→PT Bumi Tekstil, SO-1002→CV Sandang Jaya). Catatan: seed saat ini hanya punya reserved rolls di jalur Celupan (dikunci sales order); jalur Kain belum ada reservasi.


## Iteration 19 (2026-07) — Alur Produksi Kain + Celupan (2-tahap), Warehouse 6-jalur, Vendor work orders, Reservasi stok

**Perubahan besar multi-modul:**
- **Produksi Kain** (kain mentah, TANPA warna): field Gramasi (240/280/RIB), Jenis Benang, Mesin (34/36), Jumlah Roll. Aturan dependensi: 240→[DMC/SUNSON/DMC Hitam] (DMC Hitam ⇒ mesin disable), 280→[Pull PE] mesin disable, RIB→[Rib Warna] mesin disable. Kode = `GRAMASI-BENANG[-MESIN]` (mesin dihilangkan bila disable), roll code + `-timestamp-urutan`.
- **Kode benang 3-huruf**: DMC→DMC, SUNSON→SUN, DMC Hitam→DMH, Pull PE→PPE, Rib Warna→RIB. Gramasi codes: 240/280/RIB.
- **Produksi Celupan** (lanjutan): Gramasi, Benang, Warna Kain, Jumlah Roll, Jenis Pekerjaan (Celupan/Garukan), Vendor (dari daftar supplier purchasing). Saat dibuat → **mengunci** N roll kain in-stock yang cocok (gramasi+benang, opsi a) sebagai `reserved`; membuat **dye job** di Purchasing (muncul segera). Roll update/QR/mark-complete (wajib kg per roll) menghasilkan roll celupan (dengan warna). Kode `GRAMASI-BENANG-WARNA`.
- **Model Reservasi/Locking**: buat celupan/sales → roll `reserved` (qty belum berkurang, tak bisa dipakai proses lain). **Warehouse scan-out** (`/shipments`, target celupan→vendor / sales→customer) baru mengubah `reserved`→`shipped` (qty berkurang).
- **Warehouse 6 jalur**: Inbound/Stock/Outbound × Kain/Celupan. Scan-in cek tipe (`expected_type`) — kain tak bisa discan di jalur celupan & sebaliknya. Outbound Kain→Vendor, Outbound Celupan→Customer. Stok menampilkan kolom "Terkunci".
- **Purchasing → Pekerjaan Celupan (dye jobs)**: daftar per vendor, input Harga/kg (Simpan) + Pembayaran (Bayar). Total = total_kg × harga/kg; pembayaran → transaksi `expense`; sisa masuk **Payables** (utang).
- **Sales**: kini me-**reserve** roll celupan (whole-roll), bukan potong kg langsung; deduksi saat Outbound Celupan.
- Roll model: field `type` (kain/celupan), `mesin`, `color` (null utk kain), `reserved_for_type/id`. Backend: `core.make_kain_code`, `GRAMMAGE_YARNS`, `YARN_NO_MESIN`; router baru `/celupan`, `/dye-jobs*`, `/warehouse/outbound`; `/shipments` digeneralisasi (target_type). Seed dibangun ulang untuk model baru.

**Status uji**: Backend diverifikasi menyeluruh via curl (celupan lock, outbound→vendor, validasi gramasi/benang & stok, scan-in type-check, dye pricing+payment, payables, sales reserve, outbound→customer). Frontend diverifikasi via screenshot (Produksi Kain conditional mesin, Celupan form, 6 jalur Warehouse, Purchasing dye jobs) — 0 console error. **testing_agent belum dijalankan** untuk fitur besar ini.


## Iteration 18 (2026-07) — UI polish (barcode cards) + frontend refactor (extract rollLabels)

- **Perbaikan tampilan barcode**: kartu roll di `RollDetailDialog` diubah dari layout horizontal (barcode meluber & teks bertumpuk) menjadi **vertikal rapi** — barcode/QR di atas menyesuaikan lebar kartu (`[&_svg]:w-full`), kode roll + berat + tanggal di bawah, tombol print di pojok kanan atas.
- **Refactor frontend**: fungsi & komponen label/print diekstrak dari `pages/Warehouse.jsx` (701 baris) ke modul baru `components/rollLabels.jsx` (~280 baris): `ROLL_CODE_PATTERN`, `ShipmentStatusPill`, `printRollLabel`, `printAllRolls`, `printSuratJalan`, `RollDetailDialog`. `Warehouse.jsx` turun jadi ~460 baris. `Production.jsx` & `Sales.jsx` kini import dari `components/rollLabels` (bukan lagi re-export dari Warehouse). Import yang tidak terpakai dibersihkan. Perilaku tidak berubah.
- Catatan: refactor backend (core/models/routers) sudah selesai di iterasi 15.
- Verifikasi: webpack compiled successfully; screenshot Warehouse (barcode rapi) & Production (RollDetailDialog dari modul baru, switch QR/Barcode) berfungsi; 0 console error.


## Iteration 17 (2026-07) — Item code now includes yarn type (gramasi-benang-warna-timestamp-urutan)

- **Format kode barang baru**: `GRAMASI-YARN-COLOR` (mis. `280-SUN-HTM5`). Roll code = `GRAMASI-YARN-COLOR-YYYYMMDDHHMM-NN` (mis. `200-JAW-KNG-202607031213-01`).
- **Kode jenis benang (3 huruf)**: Sunson→SUN, DMC→DMC, SuperBTX→SBX, Unico→UNI, Jawa→JAW. Ditambahkan `YARN_CODES`/`YARN_BY_CODE` di `core.py` + `frontend/src/lib/itemCode.js`.
- `make_item_code(gramasi, yarn, color)` (backend) & `makeItemCode(gramasi, yarn, color)` (frontend); `decode_item_code`/`decodeItemCode` parse 3 segmen (backward-compatible dengan 2-segmen lama). `ROLL_CODE_PATTERN` di Warehouse ditambah 1 segmen. Item catalog kini 3 gramasi × 5 benang × 33 warna = **495 kombinasi**. Semua caller diupdate (production create/progress/list, server startup backfill, seed prods/in_stocks/prices/sales).
- Verifikasi: catalog=495; alur produksi→progress→scan-in→sales potong-kg PASS via curl dengan kode 4-segmen; UI preview `280-SUN-HTM5` berubah sesuai benang, tabel produksi menampilkan kode 3-part; 0 console error.


## Iteration 16 (2026-07) — Gramasi replaces fabric type + QR/Barcode print choice

- **Gramasi menggantikan "jenis bahan"**: field Fabric Type diganti menjadi **Gramasi** (Select: 280 / 230 / 200 gsm). `FABRIC_CODES` di `core.py` + `frontend/src/lib/itemCode.js` = `{"280":"280","230":"230","200":"200"}`; item catalog kini 3 gramasi × 33 warna = **99 kombinasi**. Item code contoh `280-HTM5`; `decode_item_code`/roll-code pattern menerima prefix numerik. Seluruh tampilan `{color} {fabric_type}` diubah jadi `{color} · {fabric_type} gsm`. Seed data + kode item (produksi, stok, harga, sales order) diperbarui ke gramasi. Backend field name tetap `fabric_type` (menyimpan nilai gramasi) — tidak ada perubahan skema.
- **Pilihan QR atau Barcode saat print/export**: `RollDetailDialog` (dipakai di Warehouse In-Stock "Lihat Roll" & Production "QR Roll") kini punya switch **Jenis Kode: QR / Barcode** (`data-testid` code-type-switch, btn-codetype-qr, btn-codetype-barcode). Setiap kartu roll me-render QR + Barcode (CODE128 via react-barcode), hanya yang dipilih ditampilkan (keduanya tetap di DOM untuk print). `printRollLabel`/`printAllRolls` menerima `codeType` dan mencetak kode terpilih (grid 3 kolom untuk QR, 2 kolom untuk barcode). Untuk akomodasi scanner yang hanya bisa barcode.
- Verifikasi: catalog=99, semua endpoint 200, alur scan end-to-end dengan prefix gramasi numerik (production create → progress → scan-in → sales partial-kg) PASS via curl; UI gramasi Select + barcode toggle dikonfirmasi via screenshot, 0 console error.


## Iteration 15 (2026-07) — Backend modular refactor + Real-time SSE (replaces 4s polling)

- **Backend split**: monolithic `server.py` (~1340 LOC) → thin entrypoint (~107 LOC, includes routers + startup/shutdown/CORS) plus:
  - `core.py` — env/db, item-code catalog (FABRIC_CODES/COLOR_CODES), helpers, auth deps (`get_current_user`, `require_owner`, `require_roles`, `user_from_token`), SSE broadcaster (`subscribe`/`unsubscribe`/`publish_event`), `add_event` (now also publishes to SSE), `derive_status`, `normalize_sales_order`.
  - `models.py` — all Pydantic models incl `PurchaseOrder`.
  - `routers/` — `auth, users, items, production, warehouse, sales, purchasing, accounting, realtime, seed`. No API path or behavior changed.
- **Real-time via SSE**: new `GET /api/events/stream?token=<JWT>` (StreamingResponse `text/event-stream`, token as query param since EventSource can't set headers; `X-Accel-Buffering: no` for k8s ingress). Emits `event: factory_event` on every backend mutation (driven by `add_event`). Frontend `AppContext` opens an `EventSource` and debounce-refetches on each event; the old 4s `setInterval` poll is now a 20s safety-net fallback. Seed call gated to owner role to avoid 403 noise.
- Verified: iteration_14 test report → **33/33 backend pytest PASS + SSE (401 on bad/missing token, live push verified) + frontend smoke across all 6 roles, zero critical/UI bugs**. Test file: `/app/backend/tests/test_iteration14_refactor_sse.py`.

## Original Problem Statement
Build a modern, responsive ERP web app mockup for a textile manufacturing & retail business. React + Tailwind + Lucide. Dynamic RBAC layout (sidebar + top header with Role Switcher) for 5 roles: Owner, Production, Warehouse, Sales, Accounting. Owner shows live KPI dashboard + Live Factory Feed. Production lets the user input new runs and mark them complete. Warehouse receives those completions in real time (no refresh) and approves them to stock. Sales has a Create Sales Order form + table. Accounting shows a Recent Transactions ledger.

## User Choices (from kickoff)
- Backend persistence: **FastAPI + MongoDB**
- Labels: **Bilingual (English primary + Indonesian subtitle)**
- Theme: **Light/Dark toggle**
- Seed: **Yes, pre-populated textile demo data**

## Architecture
- **Backend** (`/app/backend/server.py`): FastAPI + Motor (Mongo). UUID ids, ISO timestamps. Idempotent `/api/seed`. Collections: `productions`, `stock`, `sales_orders`, `transactions`, `factory_events`.
- **Frontend** (`/app/frontend/src`): React 19 + Tailwind + shadcn/ui + lucide-react + sonner.
  - Single `AppContext` holds role, theme, all entity lists, KPI + polling (4s) for real-time feel.
  - After every mutation we call `refetchAll()` so cross-page sync (Production → Warehouse) is instant.
  - Sidebar links + main content render dynamically by `role`.
- **Design**: Swiss high-contrast (red `#E53935` primary + IBM Plex Mono numerics + Chivo display), sharp 2px radius, 1px borders, no soft shadows, grain-free.

## User Personas
- **Owner / Pemilik** — top-level view, KPI + live feed + cross-module oversight pages.
- **Production / Produksi** — input new runs, mark active runs as complete.
- **Warehouse / Gudang** — approve inbound pending stock, browse in-stock items.
- **Sales / Penjualan** — create sales orders, view orders ledger.
- **Accounting / Akuntansi** — view revenue/expense transactions + summary cards.

## Iteration 14 (2026-07) — Real color palette + Yarn Type replaces Production Line

- **Color options replaced** with the client's real textile palette (33 colors): HITAM 516, MOCA 38, MAROON, NEVY, H. BOTOL, UNGU MD, KUBUS, PUTIH 138, CREAM, PINK DUSTY 15, ARMY, KUNING, PINK BABY, MERAH CABE, DENIM NEW, LAZIO, HIJAU MINT, H. MINT NEW, CREAM NEW74, TARO, COKLAT KOPI, MERAH BATA, MAROON NEW, ABU DENIM 40, BEIGIE 105, OLIVE, BURGUNDY 59, POLRI 24, BIRU PERSIB, OLIVE NEW, DARK GREY, FANTA, NEVY TUA. Each mapped to a unique alnum ≤5-char code (e.g. HITAM 516→HTM5, PUTIH 138→PTH13) in both `backend/server.py` `COLOR_CODES` and `frontend/src/lib/itemCode.js`. Item catalog now = 7 fabrics × 33 colors = 231 codes.
- **"Production Line" → "Yarn Type / Jenis Benang"**: Production form Select now offers Sunson, DMC, SuperBTX, Unico, Jawa (`data-testid="select-yarn-type"`). Stored in existing `operator` field (no schema change); Active Production table column header renamed "Line"→"Benang". Defaults: color "HITAM 516", yarn "Sunson".
- Seed data updated to use new colors + yarn types (force-reseeded). Verified via UI screenshot + backend curl (catalog=231, productions show new colors/yarn/codes). Also fixed a stray `)` syntax error at end of server.py.


## Iteration 13 (2026-07) — Price Database + Customer Database + Scan-only Outbound

- **Price Database (Sales)**: `GET /prices` (union of in-stock item groups + saved prices), `PUT /prices/{item_code}` (sales-only). UI mirrors the in-stock table (Code, Item, Rolls, Total Kg) + editable **Harga/Kg** input, last-update timestamp, Save button at right. Scanning a roll in Create Order **auto-fills the recommended price/kg** (editable).
- **Customer Database (Sales)**: `GET /customers` aggregates purchase history per customer (orders, total value, paid, outstanding, late count, shipment breakdown pending/partial/complete + per-order list). Customers auto-added on order creation (upsert). Create-Order customer field has **datalist autocomplete**; unknown names used as-is.
- **Outbound scan-only**: removed clickable checkbox selection — warehouse must SCAN each roll's QR to select (partial send preserved).
- Fix: sales/price/payment number inputs `step="1000"`→`step="any"` (was blocking non-round prices).
- Test report iteration_13 → **7/7 backend pytest + frontend E2E pass**; the one HIGH UI bug (step) fixed post-report.

## Iteration 12 (2026-07) — Partial-kg sale deducts roll weight + Partial Send restored

- **Partial sale = weight deduction**: selling X kg from a roll no longer consumes the whole roll. `create_sales_order` atomically `$inc weight_kg -X` (guarded `weight_kg >= X`); roll stays `in_stock` with reduced remaining, so In-Stock total kg drops by X and the next scan's max = new remaining. Roll flips to `status=sold` (weight 0) only when fully sold. Rollback restores weight+status on failure.
- **Partial Send restored**: `POST /shipments {order_id, roll_codes?}` — warehouse scans/checkbox-selects a SUBSET of the PO's rolls to ship (partial allowed, multiple batches). Validated against PO membership (`bukan bagian dari PO`) and not-already-shipped (`sudah dikirim`). Order shipment_status flows pending → partial_send → complete; batches get SJ-{order}-01, -02…
- Frontend: OutboundDialog (scan + checkbox partial select), Sales kg default/max = roll remaining. Seed has a partial-shipment demo (SO-1002). Test report iteration_12 → **9/9 backend + frontend E2E, zero issues**.

## Iteration 11 (2026-07) — Sales Roll-Scan (per-kg) + One-Click Outbound + Per-Roll QR Print + Item Master removed

- **Sales reworked**: create order by scanning/typing a roll's unique QR (no fabric/color dropdowns). Only `in_stock` rolls addable. Line qty = **kg** (default = full roll weight, editable, cannot exceed roll weight). Price is **per kg**; order total = Σ(kg×price). Scanned rolls are **committed** to the order (roll status `in_stock→sold`, race-safe per-roll claim). `SalesItemScan{roll_code,kg,unit_price}`.
- **Outbound one-click**: `POST /shipments {order_id}` ships ALL committed (`sold`) rolls of the order in one batch (`sold→shipped`); Surat Jalan lists per-roll weight + total kg. Warehouse button "Buat Surat Jalan".
- **Per-roll QR print**: RollDetailDialog gained "Print Semua QR" (bulk grid print of all roll labels) + per-roll print. Available in Warehouse In-Stock details AND Production ("QR Roll" button on active/completed rows, via `api.listRolls?production_id`).
- **Item Master removed** (menu + page + route).
- Roll lifecycle: `produced → in_stock → sold → shipped`. Test report iteration_11 → **9/9 backend pytest + 5/5 frontend flows, zero issues**.

## Iteration 10 (2026-06) — Per-Roll Weights (kg) + QR per Roll + Roll-based Warehouse

- **Per-roll model**: new `rolls` collection. Each roll = unique QR `FABRIC-COLOR-YYYYMMDDHHMM-NN` (e.g. `COT-NVY-202606251030-03`), weight_kg (2 dp), roll_number, status `produced→in_stock→shipped`, produced_at / received_at / shipped_at.
- **Production**: `PATCH /productions/{id}/progress` now takes `{weights:[float]}` — one weight per NEW roll; creates that many roll docs. ProgressDialog renders N weight inputs + optional "Isi semua (kg)" bulk-fill; count clamped to remaining; history shows batch Kg. "Mark as Complete" opens the same dialog pre-filled with remaining.
- **Warehouse Inbound**: scan each roll QR one-by-one (`POST /warehouse/scan-in {roll_code}`) → records received_at. Pending grouped by item code (count + total kg).
- **Warehouse In-Stock**: `GET /warehouse/stock` grouped by item code (roll_count + total_kg); "Lihat Roll" detail dialog shows each roll's own QR + weight + warehouse-entry time; per-roll QR print label.
- **Outbound / Surat Jalan**: stays qty-based but `create_shipment` auto-allocates in-stock rolls FIFO (oldest received first), stores per-roll weights; Surat Jalan prints item lines with per-roll sub-rows (roll_code + kg) + TOTAL rolls & kg.
- **Branding**: rebranded TEXTILA → TWIN TEXTIL / CV TWIN TEXTIL; emails `@textila.id` → `@twintextil.co.id` (existing users auto-migrated on startup); sidebar logo = infinity-roll icon (`src/assets/twin-logo.png`).
- Seed reset to per-roll data. Test report: iteration_10 → **19/19 backend pytest + frontend e2e all green**.

## Iteration 7 (2026-06) — Partial Production + Warehouse Receive Cap + Custom Scan + Progress Dialog

- **Partial Production Updates**: new `PATCH /api/productions/{id}/progress` accepts an absolute cumulative `rolls_completed` (must be > current, ≤ total). Appends `{at, from, to, delta}` to `updates[]`, sets status `partial_complete`; reaching total flips to `completed`. Response now re-fetches the doc so `updates[]` is echoed back.
- **Progress Dialog (Production.jsx → ProgressDialog)**: replaced the old `window.prompt` with a modal showing a full update timeline — **Jam Input · + Roll · Kumulatif · Durasi** (duration between consecutive updates, first measured from `created_at`). Includes a 'Produksi dimulai' start row and a validated cumulative-roll input. Jam mengikuti waktu input. data-testids: `progress-dialog`, `progress-history-table`, `progress-input`, `progress-submit`, `btn-progress-{id}`.
- **Warehouse over-receive bug fixed**: `POST /api/warehouse/{id}/approve` caps cumulative received qty to `quantity_rolls`; rejects excess with 400. Partial receipt → `partial_received`, full → `in_stock`. Frontend qty input maxed at `quantity_rolls - received_qty`.
- **Custom item-code scan fixed**: InboundScanDialog now matches via regex `/^[A-Z0-9]{2,5}-[A-Z0-9]{2,5}$/` so custom codes (e.g. TEN-SAK, SYN-PUT) are accepted, not just built-in catalog codes.
- Test report: iteration_7 → **7/7 backend tests pass + regression green; frontend dialog verified live via screenshot (history row + timestamp + duration render correctly).**

## Iteration 6 (2026-02) — Custom Fabric/Color + RBAC Hardening + Atomic Shipment

- **Production form accepts free-typed fabric & color** (combobox via `<input list=…>` + `<datalist>` backed by `/api/items/types`). Item code stays deterministic: `Tencel + Sakura Pink → TEN-SAK` every time. Backend now enforces min 3 chars on each to avoid junk codes like `A-B`.
- New endpoint `GET /api/items/types` returns the union of built-in + previously-used custom values. `/api/items/lookup/{code}` falls back to DB lookup so custom codes (e.g. TEN-SAK) resolve correctly.
- **Backend RBAC hardening** with new `require_roles(*roles)` dependency (owner is super-role):
  - `POST /api/seed` → owner-only
  - `POST /api/productions` + `PATCH /api/productions/{id}/complete` → production+owner
  - `POST /api/warehouse/{id}/approve` → warehouse+owner
  - `POST /api/sales-orders` + `/payment` → sales+owner
  - `POST /api/shipments` → warehouse+owner
  - `POST /api/purchase-orders` + `/payment` → purchasing+owner
- **Atomic shipment writes**: `create_shipment()` now uses `$inc` on `items.$[el].shipped_rolls` with `arrayFilters`, then re-reads and rolls back any over-projection (returns HTTP 409 "Race detected"). Verified with 5 concurrent shipments of 3 rolls on a 10-roll PO → over-ship is prevented; `shipped_rolls` never exceeds `quantity_rolls`.
- Test report: iteration_6 → **26/26 backend tests pass + 7/7 iter5 regression green, 100% frontend pass, 0 bugs**.

## Iteration 5 (2026-02) — Item Master + Date Filter Everywhere (H-7 default)

- **Item codes are deterministic per fabric+color** (confirmed): `make_item_code()` is a pure function over the FABRIC_CODES + COLOR_CODES dicts, so every Cotton+Ivory White production yields `COT-IVO` — same code across all batches and dates.
- **New Item Master page** (Warehouse sidebar → "Item Master / Master Barang") makes this explicit: lists all 49 fabric×color codes with a live "In Stock" total per code + a search box that filters by code/fabric/color. Includes a note panel explaining the rule.
- **Shared `useDateRange` hook + DateRangeFilter component** with default range = **today − 7 days → today (H-7)**. Presets H-7 / H-30 / H-90 and an "All" (clear) button. Applied to 11 lists:
  - Owner: Live Feed
  - Production: Completed & Received history
  - Warehouse: Outbound (sales orders to ship)
  - Sales: Orders list · Shipment Status · Pending from Clients
  - Purchasing: PO list · Pending to Suppliers
  - Accounting: Transactions / Ledger · Receivables · Payables
- **Bonus fixes** from testing-agent review:
  - `seed_admin()` now repairs drifted demo-user passwords/roles on force-seed (previously only the owner was repaired).
  - Login page quick-login chips now include `Purchasing` and `Supervisor` (multi-role demo user).
- Test report: iteration_5 → **25/25 backend tests pass (18 iter4 + 7 new iter5), 100% frontend pass on all flows, 0 critical bugs**.

## Iteration 4 (2026-02) — Item Codes · QR/Barcode · Scan-In/Out · Multi-Line PO · Surat Jalan

- **Item codes** auto-generated from fabric + color (e.g. Cotton + Ivory White → `COT-IVO`). Catalog of 7 fabrics × 7 colors = 49 codes. `GET /api/items/catalog` and `GET /api/items/lookup/{code}` for live lookup with current `in_stock` count.
- **Production Floor** now displays the item code on every production row + a **"Print QR/Barcode"** button per row that opens a print-ready label (QR via `qrcode.react` + CODE128 via `react-barcode`).
- **Warehouse Inbound · Scan-In**: the old one-click "Approve to Stock" was replaced by a minimarket-style scan dialog. Warehouse types/scans the item code → details auto-fill on match → then enters the actual received qty (which becomes the stock quantity, can differ from the production qty). Wrong code is rejected server-side with `400 "does not match expected"`.
- **Production / Owner visibility**: the new "Completed & Received" tab on Production shows each completed run's `received_qty`, `received_at`, and a pill (Received / Awaiting Scan).
- **Sales: Multi-line PO** — one sales order can hold many fabric/color combos. `POST /api/sales-orders` accepts `items: [{fabric_type, color, quantity_rolls, unit_price}]`. Each line carries its own `item_code` + `shipped_rolls`. Order rows in the table are expandable to show line items.
- **Warehouse Outbound · Scan-Out**: new menu listing sales orders bucketed by **pending / partial_send / complete**. Clicking a PO opens a dialog where the only allowed scans are item codes present on THAT PO, with qty capped at remaining-per-line. Save creates a Shipment batch with auto-generated `SJ-{order_number}-{batch:02d}` and emits a Surat Jalan event.
- **Surat Jalan (delivery note) export**: printable HTML in a new window with company header, line table, totals, and signature blocks. Multiple batches per PO → multiple Surat Jalan documents.
- **Sales: Shipment Status menu** — three sections (Pending / Partial Send / Complete) showing each PO and its surat-jalan export buttons.
- **Accounting** unchanged in surface; works with multi-line orders via `normalize_sales_order()`.
- Test report: iteration_4 → **18/18 backend tests pass, all frontend flows pass, 0 bugs**.

## Iteration 3 (2026-02) — Multi-Role + Purchasing + Payment Tracking + A/R · A/P

- **Multi-role per user**: User model is now `roles: List[str]` (single-role field migrated on startup). Owner assigns one or more roles via checkboxes in the User Administration dialog. JWT carries the roles array.
- **New `Purchasing` role** (the 6th role) for raw-material procurement. Dedicated sidebar with Create PO, PO List, and "Pending to Suppliers" payables view.
- **Role-switcher returns to the topbar**: appears only when the logged-in user has more than one role. Selected active role is persisted in `localStorage.erp_active_role`. Demo multi-role user: `supervisor@textila.id` (roles: production + warehouse).
- **Sales payment tracking**:
  - Create-order form has a `payment_due_date` (date picker).
  - Each order row shows Paid / Outstanding / Deadline / **Time Left** badge (Late `Nd` red · `≤7 days` yellow · `> 7 days` blue · PAID green).
  - "Update Payment" dialog records cumulative `amount_paid`; backend computes the delta and inserts a revenue transaction + factory event. Status moves pending → partial → paid automatically.
- **Purchasing payment tracking**: same flow for suppliers (PO-####). Each payment delta posts an expense transaction.
- **Accounting consolidation**:
  - 4 summary cards now: Revenue · Expense · **Receivables (Debt)** · **Payables (Credit)**.
  - `GET /api/accounting/receivables` (sales_orders with amount_paid < total — labelled "DEBT / Piutang")
  - `GET /api/accounting/payables` (purchase_orders with amount_paid < total — labelled "CREDIT / Hutang")
  - `GET /api/dashboard/kpi` extended with `total_receivables` and `total_payables`.
- **Delete rules generalised**: a user that HAS `owner` in their roles can be deleted only by themselves; the owner role can be removed from a user only by that user themselves (self-demotion).
- Test report: iteration_3 → **12/12 backend tests pass, all frontend flows pass, 0 bugs**.

## Iteration 2 (2026-02) — Auth + User Administration
- **JWT-based custom auth**: bcrypt-hashed passwords + HS256 24h tokens. Stored in `localStorage` as `erp_token`, sent as `Authorization: Bearer`.
- **Login page** at `/login` with quick-login chips for the 5 default users. All other routes are protected via `ProtectedRoute`.
- **Auto-seeded users** on backend startup:
  - `owner@textila.id` / `Owner@2026` (role: owner)
  - production / warehouse / sales / accounting @ `textila.id` / `Demo@2026`
- **Sidebar is now filtered by the logged-in user's role** (no more mock role-switcher).
- **Header user-menu** replaces the role switcher: avatar + name + role badge + sign-out.
- **Owner-only User Administration page** (`/users` section) with CRUD:
  - Add user (with email, name, role, password)
  - Edit name / role / reset password
  - Delete with rules:
    - Any non-owner user can be deleted by an owner
    - An owner can only be deleted by **themselves** — other owners see a disabled "Locked" button
    - The **last remaining owner** is protected server-side (cannot be deleted or demoted)
    - Self-delete logs the user out and returns them to `/login`
- All ERP endpoints (`/api/productions`, `/api/warehouse/*`, `/api/sales-orders`, `/api/transactions`, `/api/events`, `/api/dashboard/kpi`) now require a Bearer token.
- Test report: iteration_2 → **22/22 backend tests pass, all frontend flows pass, 0 bugs**.

## What's been implemented (2026-02 / first finish)
- Sidebar (dynamic per-role) + Header (role switcher + theme toggle + live indicator).
- Owner: Control Room with KPI cards, Live Factory Feed (polled every 4s), Operational Snapshot, and Production/Warehouse/Finance overview pages.
- Production: input form (Fabric/Color/Qty/Line) + Active Production table with Mark-as-Complete.
- Warehouse: Inbound Pending table with Approve-to-Stock + In Stock list (totals).
- Sales: Create Sales Order form (live total preview) + Sales Orders table.
- Accounting: Summary cards (Revenue/Expense/Net) + Recent Transactions / Ledger.
- Bilingual labels everywhere, Sonner toasts, mobile drawer + responsive grid, light/dark theme persisted in localStorage.
- Idempotent seed: 3 active productions, 2 completed (with pending stock), 3 in-stock items, 3 sales orders + matching revenue transactions, 1 expense, factory events.

## Core Requirements (static)
- /api/{productions, warehouse/stock, sales-orders, transactions, events, dashboard/kpi, seed}
- Production-mark-complete must propagate to Warehouse Inbound Pending without manual reload — implemented via shared context + refetchAll after mutation + 4s background poll.
- All visible interactive elements carry `data-testid` (kpi-*, role-switcher, role-option-*, btn-complete-*, btn-approve-*, btn-create-order, theme-toggle, menu-toggle, etc.).

## Testing
- iteration_1 → **11/11 backend tests pass, all frontend critical flows pass**, 0 bugs.

## Backlog (P1 next)
- Replace polling with WebSocket / SSE for a "true" socket feel (currently polled).
- Auth (JWT-based) so the role switcher becomes a real login.
- Drill-downs: each KPI card opens a filtered table.
- Charts (recharts is installed) — Revenue trend (7/30d), Production by fabric.
- Production progress (% per run) + estimated completion time.
- Filters / search on tables, pagination for >500 rows.
- Export CSV/PDF for Accounting ledger.

## Backlog (P2)
- Multi-warehouse / multi-factory support.
- Customer + Vendor master data screens.
- BOM (raw cotton → fabric) and material consumption tracking.
