# LD: ED/CMR zavod qatorlarida, CO'siz, broker "Tayyor" + summa — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Qatorli Logistic Documentation'da ED/CMR'ni belgilangan zavod qatorlariga birdan yuklash (paketdek), CO'ni jarayondan olib tashlash, tashqi broker faylsiz "Tayyor" + tur + summa bilan yakunlashi va summa tannarxga (kontragentga qarz JE) tushishi.

**Architecture:** ED qator maydoniga (`LD CO Zavod.ed`) o'tadi; qator amallari `ld_qatorlar.py`da (yangi `attach_selected`, `clear_row_file`). CO — `STEPS`/`EDITABLE`/UI/ish stoli/boshqaruvdan chiqadi, bazadagi ustunlar yashiriladi. `broker_done` endi fayl olmaydi: LD `xarajatlar`iga qator qo'shadi va `tannarx.sync_ld_costs` orqali JE yozadi.

**Tech Stack:** Frappe v15 / ERPNext, Python, vanilla JS (form scripts).

**Spec:** `docs/superpowers/specs/2026-12-09-ld-ed-cmr-broker-design.md`

## Global Constraints

- Ishlash: faqat `main`; commitni foydalanuvchi o'zi qiladi (oxirida bitta commit bloki).
- Yangi UI satrlari — `logistika/translations/ru.csv` va `zh.csv` (test_translations); Python'da `_()` ichida o'zgaruvchi yo'q.
- Doctype JSON o'zgargach: `bench --site logistika_xitoy execute frappe.reload_doc --kwargs "{'module':'erp_for_logistics','dt':'doctype','dn':'<name>','force':True}"` + `frappe.db.commit`. Testlar ishlayotganda JSON yozilmaydi.
- Testlar: `/private/tmp/claude-501/s/938741896375/scratchpad/rt.sh <modullar>`; natijada "OK" tekshiriladi (bench exit 0 beradi).
- Broker ED va peregruzni KO'RMAYDI (form_rows'da yashirin, fayl yuklab olinmaydi).
- Pipeline holati "Документация ED CO для клиента" nomi o'zgarmaydi.
- Bazadagi CO ustunlari o'chirilmaydi — `hidden: 1`.
- `TURLAR = ("Акт перегруза", "Тир карнет")` o'zgarmaydi.

## Review Focus

1. Order'da ED'ni mijoz qiladi (`ed_cmr_bizda = 0`) — ED ustuni yo'q, "ED va CMR tayyor" ED so'ramaydi (Task 1 testi).
2. Keyin ortilgan pekin list (yangi qator) ED/CMR'siz — "tayyor" va brokerga jo'natish to'siladi (Task 1 testi).
3. Broker "Tayyor"ni ikki marta bosadi — ikkinchisi rad, xarajat bitta (Task 3 testi).
4. Ortilmagan (chiqgan) qator belgilangan — yuklash rad (Task 1 testi).
5. Broker qatordagi ED faylini yuklab ololmaydi (Task 1 testi).

---

### Task 1: ED har zavod qatorida + belgilanganlarga yuklash / o'chirish (backend)

**Files:**
- Modify: `logistika/erp_for_logistics/doctype/ld_co_zavod/ld_co_zavod.json` (yangi `ed` Attach, label "ED", `cmr`dan oldin)
- Modify: `logistika/erp_for_logistics/ld_qatorlar.py`
- Modify: `logistika/erp_for_logistics/doctype/logistic_documentation/logistic_documentation.py` (`mark_ed_cmr_ready`)
- Test: `logistika/erp_for_logistics/tests/test_ld_ed_cmr.py` (yangi; `test_ld_qatorlar.JarayonBase` dan)

**Interfaces:**
- Produces: `ld_qatorlar.attach_selected(name, field, fayl, rows) -> {"ok": True, "rows": int}` (field ∈ `("ed","cmr")`, rows — JSON ro'yxat yoki list); `ld_qatorlar.clear_row_file(name, row, field) -> {"ok": True}`; `ld_qatorlar.ed_needed(doc) -> bool` (= `hujjat_belgisi.bizda(doc.order, hujjat_belgisi.ED)`); `form_rows` har itemda `ed` (brokerga `None`) va `ed_kerak`.
- `ROW_FILES = ("peregruz", "invoice", "ed", "cmr", "co")`, `STEP_OF["ed"] = "ed_cmr"`, `UPLOADABLE = ("peregruz", "invoice", "ed", "cmr")`.

- [ ] **Step 1: Testlarni yozish** (`TestLdEdCmr(JarayonBase)`; `_ready_rows()` = ikkala qatorga send + invoice):
  - `test_ed_to_selected_rows`: `attach_selected(ld, "ed", url, [rows[0], rows[1]])` (edc nomidan) → `{"rows": 2}`, ikkala qatorda `ed == url`.
  - `test_selected_needs_invoice_and_active`: invoice'siz qatorga → `ValidationError`; `frappe.db.set_value` bilan qator `ichki_deklaratsiya`sini yo'q nomga o'zgartirib (chiqgan) → `ValidationError`.
  - `test_clear_and_replace_until_ready`: `clear_row_file(ld, rows[0], "ed")` → `ed` bo'sh; `mark_ed_cmr_ready`dan keyin `clear_row_file` va `attach_selected` → `ValidationError`.
  - `test_ready_needs_row_ed_when_ours`: CMR ikkalasida, ED bittasida → `mark_ed_cmr_ready` `ValidationError`; ikkinchisiga ED → o'tadi, `ed_cmr_tayyor == 1`.
  - `test_ready_without_ed_when_client_does_it`: `frappe.db.set_value("Order", order, "ed_cmr_bizda", 0)`; faqat CMR → `mark_ed_cmr_ready` o'tadi; `form_rows` itemlarida `ed_kerak is False`.
  - `test_broker_cannot_see_row_ed`: brokerga yuborilgan LD; broker nomidan `form_rows` → `ed is None`; `ld_ruxsat.file_permission(File(ed fayli), user=broker) is False`.
  - `test_late_list_blocks_ready_until_ed`: mavjud `TestLdQatorKechOrtish` uslubida uchinchi pekin list ortiladi → yangi qator; `mark_ed_cmr_ready` `ValidationError`.
- [ ] **Step 2: Ishga tushirish** — `rt.sh test_ld_ed_cmr`. Expected: FAIL (`attach_selected` yo'q).
- [ ] **Step 3: Amalga oshirish.**
  - JSON: `ed` maydoni; reload `ld_co_zavod`.
  - `attach_row_file`: `field not in UPLOADABLE` → "Noto'g'ri maydon"; `ed` — invoice talab (CMR kabi); `ed`/`cmr` — `doc.ed_cmr_tayyor` bo'lsa "ED va CMR tayyor — o'zgartirilmaydi".
  - `attach_selected`: `_open_statuses()`, `require_step(doc, "ed_cmr")`, har qator — mavjud, faol (`_require_active`), invoice bor; `ed_cmr_tayyor` bo'lsa rad; fayl LD'ga biriktirilgan (`_require_attached`); `_move(doc)`.
  - `clear_row_file`: field ∈ (ed, cmr), shu shartlar, qiymatni bo'shatadi.
  - `require_rows_ready(doc)`: lacking = invoice ∪ cmr ∪ (ed, agar `ed_needed`); xabar: "Invoice, ED yoki CMR yetishmaydi: {0}".
  - `mark_ed_cmr_ready`: qatorli bo'lsa sarlavhadagi `doc.ed` talab qilinmaydi (faqat `require_rows_ready`); qatorsiz eski hujjatlar — hozirgidek.
  - `form_rows`: `hidden = ("peregruz", "co", "ed")` brokerga; `ed_kerak = ed_needed(doc)`; `yashil` = peregruz_sent ∧ invoice ∧ cmr ∧ (ed ∨ ¬ed_kerak).
- [ ] **Step 4: Ishga tushirish** — `rt.sh test_ld_ed_cmr test_ld_qatorlar`. Expected: OK (test_ld_qatorlar'dagi sarlavha-ED'ga tayangan `test_ed_cmr_ready_needs_every_row_cmr` qator ED'iga moslanadi).

### Task 2: CO'ni jarayondan olib tashlash

**Files:**
- Modify: `logistic_documentation.py` (STEPS, EDITABLE, `mark_co_ready` o'chadi, onload, xabarlar), `logistic_documentation.json` (`co`, `co_tayyor` → hidden; `sec_hujjat` label "ED, CMR")
- Modify: `ld_co_zavod.json` (`co` hidden), `ld_zavodlar.py` (`validate_co_changes` — CO o'zgarishi rad: "CO endi yuritilmaydi"), `ld_qatorlar.py` (`invoice_arrived` xabari faqat ED/CMR xodimiga)
- Modify: `logistika_settings.json` (`ld_co_xodimi` hidden), `order/order.json` (`co_bizda` hidden), `hujjat_belgisi.py` (`ld_steps` — `co` yo'q)
- Modify: `ish_stoli.py` (STEP_FIELDS/LABELS, `co` bo'limi), `boshqaruv.py` + `page/boshqaruv/boshqaruv.js` (CO qatori, tayyorlik tekshiruvidan `ld_co_xodimi`), `yuklar_kuzatuvi.py` + `page/yuklar_kuzatuvi/yuklar_kuzatuvi.js` (CO belgisi)
- Test: `tests/test_ld_ed_cmr.py` (`TestCoOlibTashlandi`), mavjud testlar moslanadi: `test_ld_jarayon.py`, `test_ld_qatorlar.py`, `test_ld_zavodlar.py`, `test_hujjat_kim.py`, `test_mini_app_documents.py`

**Interfaces:**
- Consumes: Task 1 `UPLOADABLE` (co yuklanmaydi).
- Produces: `STEPS` kalitlari = `("peregruz", "ed_cmr", "broker")`.

- [ ] **Step 1: Test** `TestCoOlibTashlandi`:
  - `assertFalse(hasattr(ld_module, "mark_co_ready"))`; `"co" not in ld_module.STEPS`.
  - meta: LD `co`, `co_tayyor`; `LD CO Zavod.co`; Settings `ld_co_xodimi`; Order `co_bizda` — hammasi `hidden`.
  - `attach_row_file(..., "co", url)` → `ValidationError`.
  - `hujjat_belgisi.ld_steps(order)` kalitlari `{"ed", "tranzit"}`.
  - `ish_stoli` LD bo'limi kalitlarida "CO" so'zi yo'q (mavjud `ld_my_steps`/tegishli funksiya natijasi orqali).
- [ ] **Step 2: Ishga tushirish** — Expected: FAIL.
- [ ] **Step 3: Amalga oshirish** (yuqoridagi fayllar; JSON reload: logistic_documentation, ld_co_zavod, logistika_settings, order). Xabar matnlari: "Pekin invoice keldi — ED va CMR tayyorlang", "hamma zavod invoice'lari keldi — ED va CMR tayyorlang".
- [ ] **Step 4: Ishga tushirish** — `rt.sh test_ld_ed_cmr test_ld_jarayon test_ld_qatorlar test_ld_zavodlar test_hujjat_kim test_mini_app_documents test_ish_stoli test_ish_stoli_rollar test_boshqaruv test_yuklar_kuzatuvi`. Expected: hammasi OK (CO'ga tayangan eski testlar o'chiriladi yoki "CO yo'q" tekshiruviga aylantiriladi).

### Task 3: Broker — faylsiz "Tayyor", tur + summa → xarajat va JE

**Files:**
- Modify: `logistika_settings.json` — `tashqi_broker_kontragenti`dan keyin `ld_akt_peregruz_hisobi` (Link Account, label "Akt peregruz xizmati (hisob)") va `ld_tir_karnet_hisobi` (Link Account, label "TIR karnet xizmati (hisob)"), description: "Tashqi broker \"Tayyor\" bosganda summa shu xizmat bilan Dokument xarajatlariga yoziladi".
- Modify: `logistic_documentation.py` — `broker_done(name, turi, summa)`; `prepare_broker_upload` o'chadi.
- Test: `tests/test_ld_ed_cmr.py` (`TestBrokerSumma`), `test_ld_jarayon.py` (broker_done chaqiruvlari yangi imzoga; fayl/holder testlari olib tashlanadi).

**Interfaces:**
- Produces: `broker_done(name: str, turi: str, summa: float) -> {"status": "Yakunlandi"}`; `TUR_HISOB = {"Акт перегруза": "ld_akt_peregruz_hisobi", "Тир карнет": "ld_tir_karnet_hisobi"}`.

- [ ] **Step 1: Test** `TestBrokerSumma(JarayonBase)` (setUp: "dokument" guruhidagi test hisobini ikkala Settings maydoniga, `tashqi_broker_kontragenti` = test Supplier; LD brokerga yuborilgan holatga keltiriladi):
  - `test_done_adds_cost_and_je`: `broker_done(ld, "Тир карнет", 150)` → status "Yakunlandi", `tr_hujjat_turi == "Тир карнет"`, `xarajatlar` = `[(tir_hisob, 150, "Тир карнет")]`, `kontragent == supplier`, `tannarx_je` bor va JE'da `party == supplier`, kredit jami 150.
  - `test_needs_type_amount_and_account`: noto'g'ri tur, `summa=0` → `ValidationError`; Settings `ld_akt_peregruz_hisobi` bo'sh → "Акт перегруза" bilan `ValidationError`.
  - `test_twice_rejected`: ikkinchi `broker_done` → `ValidationError`; `len(xarajatlar) == 1`.
  - `test_only_broker`: edc nomidan → `PermissionError`.
- [ ] **Step 2: Ishga tushirish** — Expected: FAIL (eski imzo fayl kutadi).
- [ ] **Step 3: Amalga oshirish.** `_load(name, (BROKERDA,), "broker")`; tur tekshiruvi; `flt(summa) > 0` ("Summani kiriting"); hisob Settings'dan, bo'sh bo'lsa `_('Logistika Settings\'da "{0}" tanlanmagan').format(_(label))`; `doc.append("xarajatlar", {...})`; `apply_default_kontragent(doc)`; kontragent ham to'lov hisobi ham bo'lmasa — "Logistika Settings'da tashqi broker kontragenti tanlanmagan"; `_move(doc, YAKUN, tr_hujjat_turi=turi)`; so'ng `tannarx.sync_ld_costs(doc)` (status_transition `on_update`dagi sync'ni o'tkazib yuboradi); `_pipeline` va `_notify` — hozirgidek, xabarda summa.
- [ ] **Step 4: Ishga tushirish** — `rt.sh test_ld_ed_cmr test_ld_jarayon test_tannarx test_qarz_kontragent`. Expected: OK.

### Task 4: LD formasi (JS) + tarjimalar + to'liq tekshiruv

**Files:**
- Modify: `logistika/erp_for_logistics/doctype/logistic_documentation/logistic_documentation.js`
- Modify: `logistika/translations/ru.csv`, `zh.csv`
- Test: `tests/test_ld_ed_cmr.py` (`test_form_script_has_bulk_actions`: JS'da `attach_selected`, `clear_row_file` bor, `mark_co_ready` va `prepare_broker_upload` yo'q)

- [ ] **Step 1: Test yozish va FAIL ko'rish.**
- [ ] **Step 2: JS.** Qatorlar jadvali: birinchi ustun ptichka (faqat ED/CMR xodimi, ochiq holat, `ed_cmr_tayyor` emas, qator faol va invoice'li); tepada "Belgilanganlarga: 📄 ED yuklash · 📄 CMR yuklash" (FileUploader → `attach_selected`); ustunlar: №, Zavod, Pekin list, Peregruz, Mijoz invoice, ED (faqat `ed_kerak` va broker emas), CMR, holat; ED/CMR katagida fayl bo'lsa "Almashtirish" (attach_row_file) va "✕" (`clear_row_file`, tasdiq so'rab). CO ustuni, "CO tayyor" tugmasi, `co_open` olib tashlanadi; eski "Bitta CMR — hammasiga" tugmasi olib tashlanadi (belgilash uni almashtiradi). Broker: "Tranzit hujjatini yuklash" → "✅ Tayyor" oynasi: Hujjat turi (Select TURLAR, reqd), Summa (Currency, reqd, label'da valyuta) → `broker_done`. Intro matnlaridan CO olib tashlanadi.
- [ ] **Step 3: Tarjimalar** — barcha yangi `__()`/`_()` satrlari (`tr.py` orqali).
- [ ] **Step 4: To'liq tekshiruv** — `rt.sh test_ld_ed_cmr test_ld_jarayon test_ld_qatorlar test_ld_zavodlar test_hujjat_kim test_mini_app_documents test_mini_app_api test_ish_stoli test_ish_stoli_rollar test_boshqaruv test_yuklar_kuzatuvi test_tannarx test_qarz_kontragent test_documents_pipeline test_bosqich_xabar test_translations`. Expected: hammasi OK.
- [ ] **Step 5: Commit bloki** foydalanuvchiga (git status bilan fayllar ro'yxati).
