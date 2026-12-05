# Order Detail forma — Bosqich 1 (sarlavha, raqam tozalash, indeks) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Order Detail'ga o'qiladigan sarlavha va fura raqami bo'yicha qidiruv; Xitoy mashina raqami haydovchi kartasida bir xil formatda va takrorlanmas; mavjud raqamlar hamma jadvalda tozalanadi.

**Architecture:** `furalar.normalize_plate` — sof funksiya. Raqam kiritiladigan yagona joy — haydovchi Supplier (`xitoy_mashina_nomeri`); Supplier `validate` hook'i uni tozalaydi va guruh ichida takrorni rad etadi. Mavjud ma'lumot `fura_raqam`dagi tarqatish kodi orqali patch bilan tozalanadi. Sarlavha/qidiruv maydonlari Order Detail `validate`'da hisoblanadi.

**Tech Stack:** Frappe v15 / ERPNext v15, Python, `bench run-tests`.

**Spec:** `docs/superpowers/specs/2026-12-06-order-detail-forma-design.md` (2-bo'lim, 9-bo'lim)

## Global Constraints

- `Order Detail`, `Order Detail Fura`, `furalar`, `xitoy_mashina_nomeri` nomlari o'zgarmaydi; `status` va ruscha status matnlari o'zgarmaydi.
- Ma'lumot o'zgarishi — `patches.txt` `[post_model_sync]` oxiriga `logistika.patches.v1_1.*`.
- Har yangi UI satri (`_()` / `__()`) — `translations/ru.csv` va `translations/zh.csv`'da qator (`test_translations` tekshiradi).
- DocType JSON o'zgarsa `modified` oshiriladi (`"2026-12-06 ..."`).
- Testlar: `/private/tmp/claude-501/s/938741896375/scratchpad/rt.sh <modul>`; `bench run-tests` xatoda ham 0 qaytaradi — "OK" matniga qarang. Bir vaqtda ikki test jarayoni ishlatilmaydi.
- Fura qatoriga to'g'ridan yozilgan raqam (testlar, eski ma'lumot) `validate`'da tozalanmaydi — faqat haydovchi kartasi (Ruling, spec 9).

## Review Focus

1. Haydovchi bo'lmagan Supplier (zavod, konteyner, KZ haydovchi) raqami/nomi tozalanmasligi kerak — faqat `haydovchi_supplier_group`.
2. Patch ikki karta bir xil raqamga tushsa (`As1011`/`AS1011`) — birini o'zgartirmaydi, hisobotga yozadi, migrate yiqilmaydi.
3. Haydovchisiz fura qatoridagi eski formatli raqam (`B7R332/13M`, haydovchi bo'sh) ham patchda tozalanadi.
4. Patch qayta ishga tushsa hech narsa o'zgarmaydi; Ombor qoldiqlari (order, part, fura) yig'indisi patchdan oldingi bilan teng.
5. Bo'sh raqamli haydovchi kartalari takror deb rad etilmaydi.

---

### Task 1: `normalize_plate` va uzunlik → Truck Type

**Files:**
- Modify: `logistika/erp_for_logistics/furalar.py`
- Test: `logistika/erp_for_logistics/tests/test_normalize_plate.py` (yangi)

**Interfaces:**
- Produces: `normalize_plate(s: str | None) -> tuple[str, str | None]`; `truck_type_for_length(length: str | None) -> str | None` (Xitoy (`davlat='China'`) Truck Type, `ichki_uzunlik == float(length) * 100`, bo'lmasa None).

- [ ] **Step 1: Failing test** — `test_normalize_plate.py` (`FrappeTestCase`):
  - `"B7R332/13M" → ("B7R332", "13")`, `"装宁D6267" → ("宁D6267", None)`, `" b9s 005 " → ("B9S005", None)`, `"HU6080/13m" → ("HU6080", "13")`, `"AS5158/17.5M" → ("AS5158", "17.5")`, `"D92627/17.5" → ("D92627", "17.5")`, `"B0831L/13" → ("B0831L", "13")`, `"冀B8318J" → ("冀B8318J", None)`, `"As1011" → ("AS1011", None)`, `"B-7R.332" → ("B7R332", None)`, `None → ("", None)`.
  - `truck_type_for_length("13.6")` → mos Xitoy turi (testda `ichki_uzunlik=1360`, `davlat="China"` bilan yaratiladi); `"99"` → None; `None` → None.
- [ ] **Step 2:** `rt.sh test_normalize_plate` → FAIL (ImportError).
- [ ] **Step 3:** Implement. Algoritm: `strip`; boshidagi `装` olib tashlanadi; oxirgi `/` dan keyingi qism `^\d+(\.\d+)?[mM]?$` bo'lsa uzunlik (M'siz); qolgan qismdan bo'shliq, `-`, `.` olib tashlanadi; `.upper()` (CJK'ga ta'sir qilmaydi).
- [ ] **Step 4:** `rt.sh test_normalize_plate` → OK.

### Task 2: Haydovchi kartasida tozalash va takrorni rad etish

**Files:**
- Modify: `logistika/erp_for_logistics/fura_raqam.py` (yangi `normalize_supplier_plate(doc, method=None)`)
- Modify: `logistika/hooks.py` (Supplier `validate` ro'yxati oxiriga)
- Modify: `translations/ru.csv`, `translations/zh.csv`
- Test: `logistika/erp_for_logistics/tests/test_fura_raqam.py`

**Interfaces:**
- Consumes: `furalar.normalize_plate`.
- Produces: haydovchi guruhidagi Supplier `xitoy_mashina_nomeri` har doim tozalangan; `supplier_name` eski raqamga teng bo'lsa u ham tozalangan raqamga o'zgaradi.

- [ ] **Step 1: Failing tests** (`test_fura_raqam.py`, yangi `TestPlateNormalize(FrappeTestCase)`, `setup_logistika_settings()` + savepoint):
  - `test_driver_plate_normalized_on_save`: haydovchi guruhida `ensure_supplier("_T NP1", group, plate="b7r 332/13M")` → `xitoy_mashina_nomeri == "B7R332"`.
  - `test_duplicate_driver_plate_rejected`: ikkinchi haydovchi `plate="B7R-332"` → `frappe.ValidationError`.
  - `test_non_driver_supplier_untouched`: boshqa guruhdagi Supplier `plate="b7 r"` → o'zgarmaydi.
  - `test_empty_plates_not_duplicates`: ikki haydovchi `plate=None` → ikkalasi saqlanadi.
  - Mavjud `test_plate_fix_cascades`dagi `NEW = "_T ZV1-YANGI"` → `"_TZV1YANGI"` (yangi qoida: tire va bo'shliq tushadi).
- [ ] **Step 2:** `rt.sh test_fura_raqam` → yangi testlar FAIL.
- [ ] **Step 3:** Implement `normalize_supplier_plate`: guruh `haydovchi_supplier_group` bo'lmasa — qaytish; `plate, _ = normalize_plate(doc.xitoy_mashina_nomeri)`; `supplier_name` eski raqamga teng bo'lsa — u ham; `plate` bo'lsa va shu guruhda boshqa Supplier'da bor bo'lsa — `frappe.throw(_('"{0}" raqamli mashina allaqachon bor: {1}').format(plate, other))`.
- [ ] **Step 4:** `rt.sh test_fura_raqam test_quick_create test_translations` → OK (quick_create testlari raqam=nom kutsa — ruling bilan test qiymatini tozalangan ko'rinishga keltirish).

### Task 3: `normalize_fura_raqamlari` patchi

**Files:**
- Modify: `logistika/erp_for_logistics/fura_raqam.py` — `rename_plate` ichidan `rename_in_order_details(ods: list[str], old: str, new: str) -> None` ajratiladi (xatti-harakat o'zgarmaydi).
- Create: `logistika/patches/v1_1/normalize_fura_raqamlari.py`
- Modify: `logistika/patches.txt`
- Test: `logistika/erp_for_logistics/tests/test_normalize_patch.py` (yangi)

**Interfaces:**
- Produces: `run() -> dict` kalitlari `suppliers` (`[(name, old, new)]`), `rows` (`[(order_detail, old, new)]`), `clashes` (`[(name, old, new, sabab)]`), `similar` (`[(a, b)]` — viloyat belgisisiz bir xil raqamlar); `execute()` — `run()` + `print` + `frappe.logger("logistika").info`.

- [ ] **Step 1: Failing tests** (`LdQatorBase` asosida, `test_fura_raqam` kabi to'liq zanjir — fura qatori, Ichki Deklaratsiya, Warehouse Intake, Ombor Harakati, KZ Load):
  - `test_patch_normalizes_driver_and_documents`: haydovchi raqamini `db.set_value` bilan `"_T ZV1/13M"` qilib, zanjirni shu raqamga o'tkazib (`rename_plate`), `run()` → hamma jadvalda `"_TZV1"`, eski raqam 0; `report["suppliers"]`da qator bor.
  - `test_patch_keeps_stock_balance`: `stock_rows` (order, part) yig'indisi oldin = keyin.
  - `test_patch_idempotent`: ikkinchi `run()` → `suppliers == rows == []`.
  - `test_patch_clash_reported_not_applied`: ikki haydovchi `"AS1011"` va `"As1011"` (`db.set_value`) → `clashes`da, `"As1011"` o'zgarmagan, xato chiqmaydi.
  - `test_patch_driverless_row`: haydovchisiz qator `"_T X1/13M"` → `"_TX1"` va uning Ichki Deklaratsiyasi ham.
  - `test_similar_plates_reported`: `"宁D92627"` va `"D92627/17.5"` → `similar`da juftlik.
- [ ] **Step 2:** `rt.sh test_normalize_patch` → FAIL.
- [ ] **Step 3:** Implement: (a) haydovchi guruhidagi har Supplier: yangi raqam boshqa kartada bor → `clashes`; aks holda `db.set_value(..., update_modified=False)` (+`supplier_name`), `rename_plate` savepoint ichida (xato → `clashes`); (b) qolgan har fura qatori `(parent, plate)`, tozalangani farq qilsa → `rename_in_order_details([parent], old, new)` savepoint ichida; (c) `similar`. `patches.txt` oxiriga qo'shiladi.
- [ ] **Step 4:** `rt.sh test_normalize_patch test_fura_raqam` → OK.

### Task 4: Sarlavha, qidiruv, indeks

**Files:**
- Modify: `logistika/erp_for_logistics/doctype/order_detail/order_detail.json` (`title`, `fura_raqamlari`, `title_field`, `show_title_field_in_link`, `search_fields`, `modified`)
- Modify: `logistika/erp_for_logistics/doctype/order_detail_fura/order_detail_fura.json` (`fakt_kelish_sanasi.search_index`, `modified`)
- Modify: `logistika/erp_for_logistics/doctype/order_detail/order_detail.py` (`set_title` — `validate`'da `set_plates`dan keyin)
- Create: `logistika/patches/v1_1/order_detail_sarlavha.py`; Modify: `patches.txt` (Task 3 patchidan keyin)
- Modify: translations
- Test: `logistika/erp_for_logistics/tests/test_order_detail_sarlavha.py` (yangi)

**Interfaces:**
- Produces: `Order Detail.title` = `f"{order} · {customer_name or kliyent} · {n} fura"`; `fura_raqamlari` = `", ".join(plates)`.

- [ ] **Step 1: Failing tests:**
  - `test_title_and_plates`: 2 furali OD → `title == f"{order} · _T Mijoz · 2 fura"`, `fura_raqamlari == "粤B1, 粤B2"`.
  - `test_search_by_plate`: `frappe.desk.search.search_link("Order Detail", "粤B2")` (yoki `search_widget`) natijasida OD bor.
  - `test_backfill_patch`: `db.set_value(title=None, fura_raqamlari=None)` → patch `execute()` → qiymatlar tiklanadi.
  - `test_fakt_kelish_index`: `frappe.db.has_index("tabOrder Detail Fura", ...)` yoki meta `search_index == 1`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implement; `bench --site logistika_xitoy migrate` (yoki `reload_doc` force) sxema uchun.
- [ ] **Step 4:** `rt.sh test_order_detail_sarlavha test_translations` → OK; `test_order_detail` moduli (`logistika.erp_for_logistics.doctype.order_detail.test_order_detail`) → OK.

### Task 5: Prod nusxasida patch va to'liq test

- [ ] `bench --site logistika_xitoy migrate` → patch hisoboti: 0 xato; `/13M`, `装` qolmagan (`select ... like '%/%' or like '装%'` — 0); Ombor Balance oldin/keyin teng (patchdan oldin `stock` dump, keyin solishtirish).
- [ ] To'liq suite: `scratchpad/full.sh` → faqat ma'lum eski xatolar (test_kassa, test_logistika_settings ×2, test_xarajat_guruhlari_patch).
