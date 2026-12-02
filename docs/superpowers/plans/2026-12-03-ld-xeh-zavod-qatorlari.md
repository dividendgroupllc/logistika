# LD va Xitoy eksport — zavod qatorlari Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** LD'da har pekin list (zavod invoice'i) bitta qator bo'lib o'z bosqichlaridan o'tadi; Xitoy eksport hujjatlari Order + KZ fura bo'yicha bitta "Xitoy Eksport Paketi"da qatorma-qator boshqariladi.
**Architecture:** LD'ning mavjud `co_zavodlar` jadvali (child "LD CO Zavod") qator fayllari bilan kengayadi; qator mantig'i yangi `ld_qatorlar.py` modulida, LD `qatorli` belgisi bo'lmasa eski oqim o'zgarmaydi. XEH'lar o'z holicha qoladi; yangi "Xitoy Eksport Paketi" ularni qator sifatida yig'adi va tugmalar XEH endpointlarini chaqiradi.
**Tech Stack:** Frappe v15, Python, vanilla JS (form HTML), Vue (mini app, faqat matn/argument).
**Spec:** docs/superpowers/specs/2026-12-03-ld-xeh-zavod-qatorlari-design.md

## Global Constraints
- Server/Client Script yo'q — hamma mantiq app kodida.
- Yangi UI satrlari — `logistika/translations/ru.csv` va `zh.csv` (csv.writer, lineterminator="\n").
- Test: `scratchpad/t.sh` / `bench run-tests` — exit code 0 bo'lsa ham "OK" matnini tekshirish; testlar bir vaqtda ikki jarayonda ishga tushmaydi.
- Ishlash — main'da, commit/push'ni foydalanuvchi qiladi (commit qadamlari = commit buyrug'ini taklif qilish).

## Review Focus
- Eski LD (`qatorli=0`) — sarlavha oqimi, `test_ld_jarayon`, `test_ld_zavodlar`, `test_mini_app_documents` o'zgarishsiz o'tadi.
- Bir zavodning ikki pekin listi — ikki qator; bot/kabinet tugmasida pekin raqami bilan farqlanadi.
- Mijoz boshqa mijoz LD qatoriga invoice yuklay olmaydi (PermissionError), qator nomi boshqa LD'niki bo'lsa ham.
- Tashqi broker qator peregruz/CO faylini ochmaydi, invoice/CMR'ni ochadi.
- Bitta XEH ikki KZ furada — ikki paketda bir xil holat.

---

### Task 1: LD qator sxemasi va sinxron

**Files:**
- Modify: `doctype/ld_co_zavod/ld_co_zavod.json` — maydonlar: `ichki_deklaratsiya` (Link Ichki Deklaratsiya, RO), `pekin_raqami` (Data RO), `peregruz` (Attach, permlevel 2), `peregruz_sent` (Check RO, permlevel 2), `invoice` (Attach), `cmr` (Attach); `co` permlevel 2; `zavod` qoladi.
- Modify: `doctype/logistic_documentation/logistic_documentation.json` — `qatorli` (Check, RO, "Qatorli (zavod bo'yicha)"); `co_zavodlar` label "Zavodlar (invoice bo'yicha)".
- Modify: `ld_zavodlar.py` — `sync_co_rows(doc)`: `qatorli` bo'lsa `sync_rows(doc)` ga yo'naltiradi.
- Create: `ld_qatorlar.py` — `sync_rows(doc) -> None`, `ROW_FILES = ("peregruz", "invoice", "cmr", "co")`.
- Modify: `kz_fura.py::ensure_lds` — yangi LD `qatorli=1`.
- Modify: `logistic_documentation.py::validate_manual_changes` — `qatorli` insertdan keyin o'zgarmaydi; `qatorli` bo'lsa qator ro'yxati/fayllari qo'lda o'zgarmaydi (faqat `flags.ld_row_action`).
- Create: `patches/v1_1/ld_qatorli.py` (+ patches.txt): Qoralama, `peregruz_hujjat` va `pekin_invoice` bo'sh LD → `qatorli=1`, `sync_rows`, eski zavod qatoridagi CO shu zavodning birinchi qatoriga.
- Test: `tests/test_ld_qatorlar.py`

**Interfaces:**
- Produces: `ld_qatorlar.sync_rows(doc)`; qator kaliti `row.ichki_deklaratsiya`; `ld_qatorlar.active_rows(doc) -> list` (ortilgan ro'yxatdagi qatorlar; chiqib ketgan fayli bor qatorlar `chiqgan=True` deb hisoblanmaydi).

- [ ] Testlar (setup `test_ld_zavodlar.TestLdZavodlar._load` uslubida, ikki zavod): `test_auto_ld_has_row_per_pekin_list` — `ld.qatorli == 1`, `[(r.zavod, r.ichki_deklaratsiya) for r in ld.co_zavodlar] == [(z1,d1),(z2,d2)]`; `test_two_lists_one_factory_two_rows`; `test_rows_locked_by_hand` (qatorga `invoice` qo'lda → ValidationError); `test_legacy_ld_keeps_factory_rows` (`qatorli=0` LD — avvalgidek zavod bo'yicha); `test_patch_marks_empty_drafts`.
- [ ] RED → kod → GREEN; `test_ld_zavodlar`, `test_ld_jarayon` ham GREEN.

### Task 2: LD qator jarayoni (server)

**Files:**
- Modify: `ld_qatorlar.py`; `logistic_documentation.py` (`mark_ed_cmr_ready`, `send_to_broker`, `resend_to_broker`, `peregruz_rows`) — `qatorli` tarmog'i.
- Modify: `peregruz_pdf.py::loaded_rows(order, kz_truck, decl=None)` — `decl` berilsa: izli qator shu pekin list bo'yicha; izsiz qator (Order Detail, Xitoy fura)da bitta pekin list bo'lsa — o'sha, bir nechta bo'lsa birinchisiga.
- Modify: `ld_telegram.py` — `send_ld_row(ld_name, row)` (navbatga), `deliver_ld_row(ld_name, row)`: izoh "Перегруз данный — {zavod} ({pekin_raqami})", `peregruz_sent=1`, LD Qoralama → Invoice kutilmoqda, pipeline "Перегруз данный"; PEKIN_LIST_GUIDANCE LD uchun bir marta (sarlavha `peregruz_sent` belgisi orqali).
- Test: `tests/test_ld_qatorlar.py`

**Interfaces (hammasi `ld_qatorlar.py`, `@frappe.whitelist()`; `name` — LD, `row` — LD CO Zavod nomi):**
- `row_peregruz_rows(name, row) -> {"rows", "izoh", "saved"}`; `make_row_peregruz_pdf(name, row, rows, izoh=None) -> {"file_url"}` — qator jo'natilmagan bo'lsa (peregruz xodimi).
- `attach_row_file(name, row, field, fayl)` — `field`: `peregruz` (peregruz xodimi, jo'natilmagan), `invoice` (peregruz xodimi; qator jo'natilgan; `ed_cmr_tayyor`gacha almashtiriladi), `cmr` (ED/CMR xodimi; qatorda invoice bor), `co` (CO xodimi; `EDITABLE["co"]` holatlari). Fayl shu LD'ga biriktirilgan bo'lishi shart. LD holati Brokerda/Yakunlandi bo'lsa (CO'dan tashqari) — xato.
- `send_row(name, row) -> {"queued"}`, `send_all(name) -> {"queued": n}`.
- `invoice_arrived(doc)` — hamma faol qatorda invoice bo'lsa va holat Qoralama/Invoice kutilmoqda → Tayyorlanmoqda + `invoice_received(doc)`; birinchi invoice'da pipeline "Ожидания документа Клиент".
- `missing(doc, field) -> list[str]` — faol qatorlar ichida `field` bo'shlari (zavod + raqam).
- `form_rows(name) -> list[dict]` — UI uchun: qator maydonlari + `yashil` (peregruz_sent and invoice and cmr) + `chiqgan`.
- `mark_ed_cmr_ready`: `qatorli` → ED + `missing(doc,"cmr") == []`; `send_to_broker`/`resend`: hamma faol qatorda invoice va CMR (ED/CMR mijozda bo'lsa — talab yo'q).

- [ ] Testlar: `test_send_row_moves_to_invoice_waiting` (deliver mock'lanmagan holda `send_document` patch), `test_invoice_all_rows_moves_to_preparing` (birinchi qator invoice → holat o'zgarmaydi; ikkinchisi → "Hujjatlar tayyorlanmoqda"), `test_cmr_needs_row_invoice`, `test_ed_cmr_ready_needs_every_row_cmr`, `test_late_list_blocks_ready` (Tayyorlanmoqda'da yangi qator → `mark_ed_cmr_ready` ValidationError, holat o'zgarmaydi), `test_row_peregruz_pdf_only_that_list`, `test_only_step_user` (CO xodimi `attach_row_file(..., "cmr")` → PermissionError).
- [ ] RED → kod → GREEN.

### Task 3: Mijoz (bot, kabinet) va broker fayllari

**Files:**
- Modify: `pekin_invoice.py::save_pekin_invoice(ld_name, customers, filename, content, row=None)` — `qatorli` LD'da `row` majburiy: qator shu LD'niki, jo'natilgan, invoice yo'q; fayl `df="invoice"`siz biriktiriladi, qatorga yoziladi, `ld_qatorlar.invoice_arrived`.
- Modify: `mini_app/stages.py::awaiting_pekin_invoice(orders)` — eski LD'lar avvalgidek + qatorli LD'larning har kutilayotgan qatori: `{"name": ld, "row": row, "order", "kz_truck", "zavod", "pekin_raqami"}`.
- Modify: `api/mini_app.py::upload_pekin_invoice(ld, row=None)`; attention elementiga `row`, `zavod`.
- Modify: `mini_app/documents.py` — qatorli LD qator fayllari: `peregruz` (peregruz_sent=1), `invoice`; `file_link` uchun `visible_file_url` qator maydonini ham tan oladi (doctype "LD CO Zavod").
- Modify: `public/js/mini_app/pages/Documents.vue`, `Orders.vue`, `i18n.js` — kutilayotgan element zavod/raqam bilan; yuklashda `row`.
- Modify: `api/telegram_webhook.py` — tugmalar qator bo'yicha (30 tagacha), matn `"{order} · {kz} · {zavod} {raqam}"`, callback `inv:{token}:{ld}:{row}` (row bo'sh — eski LD).
- Modify: `ld_ruxsat.py::file_permission` — broker uchun qator `invoice`, `cmr` ham ochiq.
- Test: `tests/test_ld_qatorlar.py` (yoki `test_mini_app_documents.py`ga qo'shimcha).

- [ ] Testlar: `test_client_uploads_invoice_to_row` (qator to'ladi, private fayl), `test_client_row_of_other_customer_rejected` (PermissionError), `test_client_second_row_invoice_rejected`, `test_awaiting_lists_rows`, `test_bot_buttons_per_row` (`_offer_invoice_targets` — `send_message` patch, 13 qatorda 13 tugma), `test_broker_sees_row_invoice_not_peregruz`, `test_client_sees_sent_row_peregruz`.
- [ ] RED → kod → GREEN; `test_mini_app_*`, `test_telegram` GREEN.

### Task 4: LD formasi (UI)

**Files:**
- Modify: `logistic_documentation.js` — `qatorli` bo'lsa: `co_zavodlar` jadvali yashirin, "Pekin list va haydovchi" ustida HTML qatorlar jadvali (`form_rows`): `№ · Zavod · Pekin list · Peregruz [PDF][📎][Jo'natish] · Invoice [📎] · CMR [📎] · CO [📎]`, yashil qator (`table-success`), chiqgan — kulrang; tugmalar egaga qarab (`is_step`); yuqorida "Hammasini jo'natish"; sarlavha `peregruz_hujjat`, `pekin_invoice`, `cmr`, `co` va eski tugmalar ("Kliyentga jo'natish", "Peregruz PDF", "Pekin invoice yuklash") yashirin. Peregruz PDF oynasi qatorga (`row_peregruz_rows`/`make_row_peregruz_pdf`). Fayl yuklash — `frappe.ui.FileUploader` (LD'ga, private) → `attach_row_file`.
- Modify: `translations/ru.csv`, `zh.csv`.
- [ ] Brauzer tekshiruvi (CDP, lokal): 2 zavodli LD — qatorlar, PDF, yuklash, yashil rang.
- [ ] `test_translations` GREEN.

### Task 5: Xitoy Eksport Paketi (server)

**Files:**
- Create: `doctype/xitoy_eksport_paketi/` (json, py, js, __init__) — maydonlar: `order` (Link Order, RO), `kz_truck` (Data, RO), `kliyent` (Link Customer, fetch_from order.kliyent, RO), `sana` (Date), `qatorlar` (Table "Xitoy Eksport Paketi Qator"), `board_html` (HTML). Naming `XEP-.YYYY.-.#####`. Ruxsat: System Manager, Ichki logistika bo'limi (RW), Broker, Buxgalter yordamchisi (R). Takror (order, kz_truck) — `DuplicateEntryError`.
- Create: `doctype/xitoy_eksport_paketi_qator/` (istable): `ichki_deklaratsiya`, `zavod`, `pekin_raqami`, `xitoy_eksport_hujjati` (Link XEH), `status` (Data) — RO.
- Create: `xeh_paket.py`: `ensure(order, kz_truck, xeh_name) -> str` (paket nomi); `sync_status(xeh_doc)`; whitelisted `board(name) -> list[dict]` (qator + XEH: status, litsenziyalar soni, kim_tolaydi, eksport_hujjat_natija faqat Yakunlandi'da, qaytarish sababi), `add_license(xeh, fayl)` (Qoralama, ichki logistika; fayl XEH'ga yoki paketga biriktirilgan), `add_extra(xeh, fayl)` (Qo'shimcha hujjat kerak), `bulk(name, action, xehs, fayl=None, kim_tolaydi=None) -> {"ok": [...], "xato": [{"xeh","sabab"}]}` — action: `license`, `send`, `payer`.
- Modify: `xitoy_eksport_hujjati.py` — `ensure_for_loading` yaratish/KZ fura qo'shishda `xeh_paket.ensure(...)`; `on_update` → `xeh_paket.sync_status(self)`.
- Create: `patches/v1_1/xeh_paket.py` (+ patches.txt) — pekin listli har XEH × furalar → paket qatori.
- Test: `tests/test_xeh_paket.py`

- [ ] Testlar (setup `test_pekin_izi._setup` uslubida, ikki zavod ortiladi): `test_loading_creates_one_package_with_rows` (`[r.zavod]==[z1,z2]`, har qatorda XEH), `test_status_mirrors_xeh` (send_to_broker → qator "Brokerda"), `test_bulk_license_and_send` (bitta fayl ikki XEH litsenziyasiga; send — ikkalasi Brokerda), `test_bulk_reports_errors` (litsenziyasiz XEH — `xato`da, boshqasi ok), `test_package_unique_per_truck`, `test_patch_links_existing`.
- [ ] RED → kod → GREEN; `test_xitoy_eksport`, `test_xeh_kz_fura`, `test_pekin_izi` GREEN.

### Task 6: Paket formasi (UI) va yakun

**Files:**
- Modify: `doctype/xitoy_eksport_paketi/xitoy_eksport_paketi.js` — `board_html`da jadval: checkbox · № · Zavod · Pekin list · Litsenziya (n) · Holat (rang) · Broker hujjati · Kim to'laydi · tugmalar (rol/holat bo'yicha, XEH endpointlari: `send_to_broker`, `request_documents`, `resend_to_broker`, `prepare_export_upload`+`upload_export_document`, `set_payer`; paket: `add_license`, `add_extra`, `bulk`); qator rangi: Yakunlandi `table-success`, Qo'shimcha `table-warning`, Brokerda/To'lov `table-info`; tepada jami.
- Modify: `xitoy_eksport_hujjati.js` — intro "Paket: {nomi}" havolasi (`frappe.db.get_value` paket qatoridan).
- Modify: ru.csv, zh.csv.
- [ ] Brauzer tekshiruvi (paket: litsenziya ommaviy, brokerga, broker yuklaydi, kim to'laydi — yashil).
- [ ] To'liq suite (78+ modul) — faqat avvaldan bor `kassa` xatosi.
- [ ] Commit buyrug'ini foydalanuvchiga berish.
