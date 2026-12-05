# Joy (qadoq) asosiy birlik + 3D KZ Ortish Rejasi'da — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pekin list'dan ortishgacha hamma miqdor joyda (qadoq) hisoblansin, dona hujjat uchun hosila bo'lsin; 3D sxema KZ Ortish Rejasi'da ko'p mijozli furada ham ishlasin; eski ma'lumot (0-donali qabullar va ularning buxgalteriyasi bilan) avtomatik o'tkazilsin.

**Architecture:** Mavjud miqdor maydonlari (`quantity`, `fakt_qty`, `miqdor`, `ombor_fakt`, `fakt_ortilgan`, `fakt_transload`, `mavjud`, `reja_miqdor`) ma'nosi joyga o'tadi; pekin `total_boxes` — joy manbai. Yangi `joy.py` dona↔joy hisobini bitta joyda saqlaydi. 3D (`load_optimizer.py`) joyni to'g'ridan quti soni deb oladi, rejada keshlanadi. Bir martalik patch tarixni o'tkazadi va ledgerni qayta quradi.

**Tech Stack:** Frappe/ERPNext v15, Python, Frappe desk JS, py3dbp, three.js (mavjud sahifa).

**Spec:** `docs/superpowers/specs/2026-12-05-joy-birlik-3d-reja-design.md`

## Global Constraints

- Ish faqat `main` branch'da; **commit qilmang** — foydalanuvchi o'zi commit/push qiladi (oxirida buyruqlar bloki beriladi).
- Prod'da Server/Client Script yo'q — hamma mantiq app kodida.
- Har yangi/o'zgargan UI matni — `logistika/translations/ru.csv` va `zh.csv` qatori (`test_translations` majburlaydi).
- Test buyrug'i: `cd /Users/abdulloh/frappe-bench && bench --site logistika_xitoy run-tests --module logistika.erp_for_logistics.tests.<modul>`. Exit kod 0 bo'lsa ham — natija `OK` qatori bilan tekshiriladi. Ikki test jarayonini bir bazada parallel ishlatmang.
- Ma'lum eski xatolar (bizniki emas): test_kassa (Litella LTD), test_logistika_settings `test_patch_fills_from_legacy_names` ×2, test_xarajat_guruhlari_patch.
- `qadoq_turi` qiymatlari aynan: `Karobka`, `Pallet`, `Qop`, `Dona`; default `Karobka`.
- UI matnlarida "dona" → "joy" (miqdor ombor/reja/ortishga tegishli bo'lsa).

## Review Focus

1. Birlashtirilgan katakdan kelgan kasr joy (masalan reja 1,6, omborchi fakt 2 kiritadi) — qabul tasdiqlanadi, farq ko'rinadi (Task 2 testi).
2. Eski pekin listni qayta saqlash: tegilmagan eski qatorda joy 0 bo'lsa ham saqlash bloklanmaydi (Task 1 testi).
3. Hamma qatori `Dona` qadoqli, `quantity` bo'sh pekin list — `dona_per_joy` = 1 (Task 2 testi).
4. Patch: qabul qatorining pekin qatori topilmasa / nisbat aniqlanmasa — fakt o'zgarmaydi, log'ga yoziladi (Task 7 testi).
5. Patchdan keyin o'tkazilgan KZ Truck Loading bekor qilinsa — ombor qoldig'i joyda to'g'ri qaytadi (Task 7 testi).

---

### Task 1: Pekin list — joy majburiy, qadoq turi, Kimi

**Files:**
- Modify: `logistika/erp_for_logistics/doctype/internal_logistics_item/internal_logistics_item.json` (yangi `qadoq_turi` Select, default `Karobka`, `total_boxes` yonida; label'lar: `total_boxes` → "Joy soni", `quantity` → "Dona (hujjat uchun)")
- Modify: `logistika/erp_for_logistics/doctype/ichki_deklaratsiya/ichki_deklaratsiya.py` (`validate` ga `validate_joy`)
- Modify: `logistika/erp_for_logistics/pekin_list_import.py` (`FIELDS` + `qadoq_turi`; `SYSTEM_PROMPT`, `SCAN_PROMPT`; `_clean_row` 163-qator yamog'i)
- Modify: `logistika/public/js/pekin_list_import.js`, `logistika/erp_for_logistics/doctype/order_detail/order_detail.js` (dialoglarda "Qadoq turi" ustuni, tahrirlanadi)
- Test: `logistika/erp_for_logistics/tests/test_pekin_joy.py` (yangi)

**Interfaces:**
- Produces: `QADOQ_TURLARI = ("Karobka", "Pallet", "Qop", "Dona")` in `pekin_list_import.py`; `IchkiDeklaratsiya.validate_joy()`.

- [ ] **Step 1: Failing testlar** (`TestPekinJoy(FrappeTestCase)`, savepoint/rollback, `make_order_detail(..., pekin_list=[...])`):
  - `test_new_row_without_joy_rejected`: qator `{"part_name": "A", "quantity": 5, "total_boxes": 0}` → `frappe.ValidationError`, xabarda `"1"` (qator raqami).
  - `test_untouched_legacy_row_without_joy_allowed`: qatorni `frappe.db.set_value("Internal Logistics Item", name, "total_boxes", 0)` bilan buzib, boshqa maydonni (masalan `pekin_raqami`) o'zgartirib saqlash — xato yo'q.
  - `test_qadoq_turi_defaults_karobka`: saqlangan qatorda `qadoq_turi == "Karobka"`.
  - `test_clean_row_pieces_only_becomes_dona`: `_clean_row({"part_name": "A", "quantity": 5})` → `total_boxes == 5`, `qadoq_turi == "Dona"`, `quantity == 5`.
  - `test_clean_row_boxes_only_keeps_pieces_empty`: `_clean_row({"part_name": "A", "total_boxes": 8})` → `total_boxes == 8`, `"quantity" not in row`.
  - `test_clean_row_qadoq_turi_validated`: `"qadoq_turi": "Pallet"` saqlanadi; `"qadoq_turi": "xyz"` tushib qoladi.
  - `test_prompt_asks_for_qadoq_turi`: `"qadoq_turi" in SYSTEM_PROMPT` va `"pallet soni emas" not in SCAN_PROMPT`.
- [ ] **Step 2:** `bench ... --module logistika.erp_for_logistics.tests.test_pekin_joy` → FAIL (`qadoq_turi` maydoni yo'q / assert).
- [ ] **Step 3:** JSON maydoni + `validate_joy`: yangi qator (`doc_before_save` da nomi yo'q) yoki `total_boxes` o'zgargan qator `total_boxes <= 0` bo'lsa — `_("{0}-qator: joy soni (karobka/pallet/qop) kiritilmagan")`. `_clean_row`: `total_boxes` yo'q va `quantity` bor → `total_boxes = quantity`, `qadoq_turi = "Dona"`; eski teskari yamoq olib tashlanadi; `qadoq_turi` faqat `QADOQ_TURLARI` dan. Promptlar spec'dagi "Kimi prompti" bandidagi qoidalar bilan. JS dialoglariga ustun.
- [ ] **Step 4:** test_pekin_joy → OK; regressiya: `test_kimi_pekin`, `test_pekin_yuklash`, `test_pekin_sheet`, `test_pekin_skan`, `test_zavod_ustuni`, `test_pekin_tahrir` → OK.

### Task 2: `joy.py` + omborga qabul joyda

**Files:**
- Create: `logistika/erp_for_logistics/joy.py`
- Modify: `logistika/erp_for_logistics/ombor_ledger.py` (`pull_for_warehouse_intake`: `quantity = fakt_qty = row.total_boxes`)
- Modify: `logistika/erp_for_logistics/doctype/warehouse_intake/warehouse_intake.py` (`before_submit` → `validate_received`)
- Modify: `doctype/warehouse_intake_item/warehouse_intake_item.json` (label "Reja joy", "Fakt joy"; `total_boxes` hidden), `warehouse_intake.js` (label/xabarlar)
- Test: `logistika/erp_for_logistics/tests/test_joy_birlik.py` (yangi)

**Interfaces:**
- Produces: `joy.dona_per_joy(ichki_deklaratsiya: str|None, part_name: str, order_detail: str|None = None, china_truck: str|None = None) -> float|None` — `sum(quantity)/sum(total_boxes)` shu pekin list + mahsulot; hamma qatori `Dona` qadoqli bo'lsa 1.0; `sum(quantity) == 0` → `None`; `ichki_deklaratsiya` bo'sh bo'lsa `(order_detail, china_truck)` ning eng eski pekin listi (`peregruz_pdf._first_decl` mantiqi — `joy.first_decl` ga ko'chiriladi va `peregruz_pdf` undan foydalanadi).
- Produces: `joy.dona(joy_qty: float, ichki_deklaratsiya, part_name, order_detail=None, china_truck=None) -> float|None` — `flt(joy_qty × dona_per_joy, 3)` yoki `None`.

- [ ] **Step 1: Failing testlar:**
  - `test_dona_per_joy_aggregates`: pekin qatorlari (P, 10 dona, 2 joy) + (P, 30 dona, 2 joy) → `10.0`.
  - `test_dona_per_joy_none_when_no_pieces`: (P, 0 dona, 81 joy) → `None`.
  - `test_dona_per_joy_all_dona_packaging_is_one`: (P, quantity 0, 5 joy, `qadoq_turi="Dona"`) → `1.0`.
  - `test_dona_per_joy_fallback_first_decl`: `ichki_deklaratsiya=None`, `order_detail`+`china_truck` berilgan → birinchi pekin list nisbati.
  - `test_intake_pull_uses_joy`: pekin (P, 100 dona, 10 joy) → `pull_for_warehouse_intake(plate)` qatorida `quantity == 10`, `fakt_qty == 10`.
  - `test_submit_blocked_row_without_joy_and_fakt`: qatorlar (reja 0, fakt 0) va (reja 5, fakt 5) → submit `ValidationError`, xabarda `"1"`.
  - `test_submit_blocked_all_fakt_zero`: hamma qatorda reja 5, fakt 0 → `ValidationError`.
  - `test_fractional_plan_submits`: reja 1.6, fakt 2 → submit bo'ladi, `farq == 0.4`, ledger `miqdor == 2`.
- [ ] **Step 2:** test_joy_birlik → FAIL (`joy` moduli yo'q).
- [ ] **Step 3:** `joy.py`, `pull_for_warehouse_intake`, `WarehouseIntake.before_submit()` → `validate_received()` (xabarlar: `_("{0}-qator: pekin listda joy yo'q — fakt joyni kiriting")`, `_("Hech qanday yuk qabul qilinmadi — fakt joylarni kiriting")`). JSON label'lar, JS.
- [ ] **Step 4:** test_joy_birlik → OK; regressiya `test_warehouse_chain`, `test_wi_jami`, `test_ombor_tarozi`, `test_omborchi_api`, `test_brutto_tonna` → OK.

### Task 3: Peregruz, reja va ortish joyda; qatorlarda `dona`

**Files:**
- Modify: `logistika/erp_for_logistics/peregruz.py` (`_available_by_part`/`_planned_qty`: pekin `sum(total_boxes)`; `pull_for_peregruz`: `quantity` = pekin joy; xato matni "joy")
- Modify: `logistika/erp_for_logistics/kz_reja.py:84` (pekin manba: `p.total_boxes`)
- Modify: `doctype/kz_load_item/kz_load_item.json`, `doctype/peregruz_item/peregruz_item.json` (yangi `dona` Float, read only, label "Dona (hujjat uchun)"); `kz_truck_loading.py` va `peregruz.py` (doctype) `validate` da har qatorga `row.dona = joy.dona(fakt, ...) or 0`
- Modify: `ombor_ledger.validate_no_overissue` va `peregruz.validate_no_overissue` xato matnlari "dona" → "joy"
- Test: `tests/test_joy_birlik.py` (davomi)

**Interfaces:**
- Consumes: `joy.dona` (Task 2).

- [ ] **Step 1: Failing testlar:**
  - `test_peregruz_available_in_joy`: pekin (P, 80 dona, 8 joy), qabul fakt 3 → Peregruz `mavjud == 5`.
  - `test_reja_pekin_source_uses_joy`: hali kelmagan fura, pekin (P, 80 dona, 8 joy) → `kz_reja.plan_rows(kz_truck=...)` qatorida `mavjud == 8`, `manba == "Pekin list"`.
  - `test_loading_row_dona_derived`: pekin (P, 100 dona, 10 joy), KZ Truck Loading fakt 4 → `row.dona == 40`; pekin donasiz bo'lsa `row.dona == 0`.
  - `test_overissue_message_says_joy`: ortiqcha fakt → xabarda `"joy"`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** O'zgarishlar yuqoridagicha.
- [ ] **Step 4:** test_joy_birlik → OK; regressiya `test_kz_yuklash`, `test_kz_kop_mijoz`, `test_kz_reja`, `test_tannarx`, `test_umumiy_fura`, `test_truck_dispatch_v2` → OK.

### Task 4: Peregruz PDF — "Мест" va "Кол-во, шт"

**Files:**
- Modify: `logistika/erp_for_logistics/peregruz_pdf.py` (`FIELDS` + `"joy"`; `loaded_rows`: `joy = fakt`, `soni = joy.dona(...)` yoki bo'sh; `clean_rows` `joy` ni qabul qiladi; `render_html`: ustunlar `Мест / Pkgs` va `Кол-во, шт / Qty, pcs`, jami ikkalasiga; `_first_decl` → `joy.first_decl`)
- Modify: `doctype/logistic_documentation/logistic_documentation.js` (`peregruz_pdf_dialog`: `joy` ustuni)
- Test: `tests/test_joy_birlik.py` (davomi)

- [ ] **Step 1: Failing testlar:**
  - `test_loaded_rows_have_joy_and_dona`: ortilgan fakt 4, pekin 10 joy/100 dona → qatorda `joy == 4`, `soni == 40`.
  - `test_loaded_rows_dona_unknown_blank`: pekin donasiz → `soni` `None`/0, `joy == 4`.
  - `test_render_old_json_without_joy`: `render_html(doc, clean_rows([{"part_name": "A", "soni": 5, "vazn_kg": 1, "kub": 1}]))` xatosiz, HTML'da `"Мест"`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** test_joy_birlik, `test_ld_qatorlar`, `test_ld_zavodlar`, `test_ld_jarayon` → OK.

### Task 5: Label va ko'rsatkichlar "joy"

**Files:**
- Modify: `page/ombor_holati_dashboard/ombor_holati_dashboard.py` (5 ta `"suffix": "dona"` → `"joy"`), `report/ombor_balance/ombor_balance.py`, `report/ombor_holati/ombor_holati.py` (label/izoh), `page/omborchi/omborchi.js` (label'lar), `mini_app/serializers.py` + mini app UI (`kam` — joyda, label), `doctype/kz_load_item`, `peregruz_item`, `kz_ortish_rejasi_item` JSON label'lari (joy), `kz_truck_loading.js`, `peregruz.js`, `kz_ortish_rejasi.js` xabarlari
- Modify: `logistika/translations/ru.csv`, `zh.csv` (Tasks 1–5 dagi barcha yangi matnlar)
- Test: `tests/test_translations.py` (mavjud), `tests/test_joy_birlik.py`

- [ ] **Step 1: Failing test** `test_dashboard_suffix_joy`: `ombor_holati_dashboard` plitkalari (`get_data` yoki mavjud funksiya) hech birida `suffix == "dona"` yo'q, kamida bittasida `"joy"`.
- [ ] **Step 2:** FAIL. **Step 3:** Label sweep + tarjimalar. Mini app bundle o'zgarsa — `bench build --app logistika`.
- [ ] **Step 4:** test_joy_birlik, test_translations, `test_mini_app_api`, `test_mini_app_stages` → OK.

### Task 6: 3D — joy to'g'ridan, KZ Ortish Rejasi'da, ko'p mijozli

**Files:**
- Modify: `logistika/erp_for_logistics/load_optimizer.py`
- Modify: `doctype/kz_ortish_rejasi/kz_ortish_rejasi.json` (yangi: `yuklash_sxemasi` Long Text hidden, `yuklash_sxemasi_sanasi` Datetime read only, `yuklash_sxemasi_imzo` Data hidden, `hajm_ishlatilgan` Percent read only "3D: hajm ishlatilgan"; hammasi `allow_on_submit`)
- Modify: `doctype/kz_ortish_rejasi/kz_ortish_rejasi.js` ("3D sxema" tugmasi), `doctype/kz_truck_loading/kz_truck_loading.js` (tugma rejani ochadi), `page/load_optimizer/load_optimizer.js` + `.py` (manba `kz_ortish_rejasi`; "Reja o'zgardi — qayta hisoblang" banneri; rejada qoralama bo'lsa "Sig'maganini rejadan olib tashlash" tugmasi; legend — mijoz; subtitle'dagi "karobka soni taxminiy" matni olib tashlanadi)
- Test: `logistika/erp_for_logistics/tests/test_3d_reja.py` (yangi); `tests/test_brutto_tonna.py` (`_expand_kz_rows` chaqiruvi yangi imzoga)

**Interfaces:**
- Produces (`load_optimizer.py`):
  - `resolve_truck_type(kz_truck: str, truck_dispatch: str|None = None) -> str|None` — berilgan TD yoki shu `mashina_raqami` li eng so'nggi, Truck Type'i bor TD (Order talab qilinmaydi). Eski `resolve_truck_type_for_kz_truck` o'rnini bosadi.
  - `_expand_rows(rows: list, qty_fieldname: str) -> (boxes, skipped)` — qator joyi `round()` butun qism = quti soni; butun qism 0 bo'lsa `skipped` `reason="fraction"`; o'lcham `_resolve_box_dimensions(part_name, order_detail, ichki_deklaratsiya)` (pekin list berilsa — shu pekin listdan); topilmasa `reason="no_matching_product"`; og'irlik `vazn_kg(dims)/dims.total_boxes`; `color_key = row.order`.
  - `rows_signature(rows) -> str` — `(order, ichki_deklaratsiya, china_truck, part_name, reja_miqdor)` lardan md5.
  - `@frappe.whitelist() get_load_plan_for_reja(kz_ortish_rejasi: str, recompute: int = 0) -> dict` — kesh imzosi mos va `recompute` 0 bo'lsa keshni qaytaradi; aks holda hisoblab `yuklash_sxemasi*`, `hajm_ishlatilgan` ni `db_set` qiladi. Natijada `stale: bool` (kesh bor, imzo mos emas).
  - `@frappe.whitelist() trim_unfitted(kz_ortish_rejasi: str) -> dict` — faqat docstatus 0; har qator `reja_miqdor -= sig'magan qutilar soni` (0 dan kam emas), tonna/kub/to'lish qayta hisoblanadi (`kz_reja.validate` orqali saqlab), keyin 3D qayta hisoblanadi.
  - `get_load_plan_for_kz_truck_loading(name)`: `ortish_rejasi` bo'lsa — `get_load_plan_for_reja(ortish_rejasi)` natijasi (`source` KZL ga ishora qiladi); bo'lmasa fakt bo'yicha, `_validate_order_and_kz_truck` o'rniga faqat `kz_truck` talab.
  - `get_load_plan_for_peregruz(name)`: Order talab qilinmaydi.

- [ ] **Step 1: Failing testlar** (`TestReja3D`; Truck Type ichki o'lchamlari 1360×245×270 sm; pekin qatorlari o'lchamli):
  - `test_reja_boxes_equal_joy`: reja qatori 3 joy → `summary.boxes_total == 3`.
  - `test_reja_multi_client_without_order`: ikki Order, reja sarlavhasida `order` bo'sh → natija bor, `{p["color_key"] for p in placed} == {od1, od2}`.
  - `test_fractional_joy`: 2.4 → 2 quti; 0.4 → `skipped[0]["reason"] == "fraction"`.
  - `test_missing_dims_skipped`: o'lchamsiz pekin → `reason == "no_matching_product"`.
  - `test_cache_and_stale`: birinchi chaqiruv keshlaydi; `reja_miqdor` o'zgargach (db) chaqiruv `stale is True`; `recompute=1` → `stale is False`.
  - `test_trim_unfitted_reduces_plan`: fura sig'imidan katta reja → `trim_unfitted` dan keyin `boxes_unfitted == 0`, reja yig'indisi kamaygan; tasdiqlangan rejada `frappe.ValidationError`.
  - `test_kzl_with_plan_shows_plan`: `ortish_rejasi` li KZL → natija rejanikiga teng (`boxes_total`).
  - `test_kzl_without_plan_uses_fakt_directly`: fakt 5, pekin 10 dona/2 joy → 5 quti (nisbatsiz).
  - `test_peregruz_multi_client`: `order` bo'sh Peregruz → xato yo'q.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implement. Tezlik: 1000 joyli (bir xil o'lchamli) rejani bir marta o'lchang; 30 s dan oshsa — bir xil o'lchamli qutilarni guruhlash yoki fon job; tanlovni `Ruling:` qilib yozing.
- [ ] **Step 4:** test_3d_reja, test_brutto_tonna → OK. Brauzerda: rejadan "3D sxema" → sahifa, legend mijozlar, "Sig'maganini…" tugmasi; KZL tugmasi rejani ochadi.

### Task 7: Patch `joy_birlik`

**Files:**
- Create: `logistika/patches/v1_1/joy_birlik.py`; Modify: `logistika/patches.txt` (oxiriga `logistika.patches.v1_1.joy_birlik`)
- Test: `logistika/erp_for_logistics/tests/test_joy_patch.py` (yangi)

**Interfaces:**
- Produces: `joy_birlik.run() -> dict` (`execute()` uni chaqiradi): kalitlar `pekin_dona`, `intakes`, `loadings`, `peregruz`, `plans`, `purchase_invoices` (nomlar), `skipped_rows` (sabab bilan), `plans_with_zero_dona_orders`. Idempotentlik — `frappe.db.get_default("logistika_joy_birlik")` belgisi (oxirida o'rnatiladi; bor bo'lsa `run()` darhol `{"already": True}`).
- Produces: `joy_birlik.posting_date(sana) -> date` — `sana` Accounts Settings `acc_frozen_upto` dan oldin yoki yopiq Accounting Period (shu kompaniya, `Purchase Invoice`/`Journal Entry` yopilgan) ichida bo'lsa — `today()`, aks holda `sana`.
- Consumes: `ombor_ledger.sync_warehouse_intake_ledger`, `sync_kz_truck_loading_ledger`, `advance_warehouse_intake_status`, `tannarx.create_fura_purchase_invoices(source_doc, order_details, plate)`, `tannarx.sync_ombor_costs(doc)`, `tannarx.resync_order_details(names)`, `tannarx._ledger_measures`, `joy.dona`.

Algoritm spec'dagi 1–7 qadamlar (6a bilan) tartibida. PI sanasi: `create_fura_purchase_invoices` `source_doc.get("sana")` ni oladi — xotiradagi hujjatda `sana = posting_date(doc.sana)` qilib (saqlamasdan) uzating.

- [ ] **Step 1: Failing testlar:**
  - `test_pekin_rows_without_boxes_become_dona`: (quantity 5, total_boxes 0) → `total_boxes == 5`, `qadoq_turi == "Dona"`; boshqasi → `"Karobka"`.
  - `test_zero_dona_intake_gets_fakt_and_ledger`: pekin (P, 0 dona, 81 joy), tasdiqlangan qabul (reja 0, fakt 0; `raw` SQL bilan) → `quantity == fakt_qty == 81`, ledger Kirim `miqdor == 81`, tonna > 0; `pull_for_kz_loading` qatorni qaytaradi.
  - `test_manual_fakt_kept_when_pekin_had_no_pieces`: reja 0, fakt 70 → `fakt_qty == 70`, `quantity == 81`.
  - `test_fakt_converted_by_own_row_ratio`: bir mahsulot ikki pekin qatorida (100 dona/10 joy, 50 dona/1 joy), qabul qatorlari to'liq (100, 50) → fakt 10 va 1, `holati == "To'liq"`.
  - `test_loading_rows_converted_and_ledger_rebuilt`: KZL fakt 40 dona (nisbat 0.1) → `fakt_ortilgan == 4`, ledger Chiqim `miqdor == 4`, `row.dona == 40`.
  - `test_unmatched_row_left_and_logged`: pekin listi o'chirilgan qabul qatori → fakt o'zgarmagan, `skipped_rows` da.
  - `test_cancel_after_patch_restores_stock_in_joy`: o'tkazilgan KZL cancel → qoldiq joyda (qabul joyi).
  - `test_missing_truck_pi_created_with_intake_date`: fura summasi 23500, `fura_pi` bo'sh → bitta tasdiqlangan PI, `posting_date == intake.sana`.
  - `test_closed_period_uses_today`: `acc_frozen_upto` intake sanasidan keyin → PI `posting_date == today()`.
  - `test_idempotent`: `run()` ikki marta → ikkinchisi `{"already": True}`, PI soni 1, raqamlar o'zgarmagan.
  - `test_reports_plans_with_zero_dona_orders`: 0-donali Order'li tasdiqlangan reja → `plans_with_zero_dona_orders` da.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. **Step 4:** test_joy_patch → OK.

### Task 8: Yakuniy tekshiruv

- [ ] To'liq suite (bash loop, har modul ketma-ket, `OK` qatorlarini sanash); faqat Global Constraints'dagi ma'lum eski xatolar qolishi kerak.
- [ ] `bench build --app logistika`; brauzerda: pekin dialogida "Qadoq turi", qabulda "Reja joy/Fakt joy" va 0-joyli qator bloki, rejada 3D, KZL'da reja sxemasi, Peregruz PDF ikki ustun.
- [ ] Foydalanuvchiga: commit bloki; prod'da `bench migrate` (patch), `bench build --app logistika`, restart; patch log'idagi yaratilgan PI'lar va tegilmagan qatorlar ro'yxatini ko'rib chiqish.
