# KZ Transit'dan pulni ajratish — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** KZ Transit'dagi pulni yangi "KZ Reys Xarajati" (KRX) va Logistika Settings'ga ko'chirish, Ichki/Tashqi logistika rollaridan pulni hamma joyda yashirish.

**Architecture:** Yangi doctype KRX (KZ Transit'ga 1:1) — tannarx manbasi bo'ladi; sotuv dialogi unga ko'chadi. Pul maydonlari permlevel bilan yopiladi; Order'ning saytdagi Custom DocPerm'iga `ruxsatlar.py` pl1 qatorlarini qo'shadi; pul qaytaradigan API'lar pl1 huquqini tekshiradi. Bitta post_model_sync patch eski ma'lumotni KRX'ga ko'chiradi (Tannarx Harakati manbasini qayta bog'lab, GL'ga tegmasdan).

**Tech Stack:** Frappe/ERPNext v15, Python, Frappe form JS.

**Spec:** `docs/superpowers/specs/2026-12-06-kz-transit-pul-ajratish-design.md`

## Global Constraints

- Server/Client Script yo'q; yangi UI matnlari (label, description, `_()`/`__()`) `logistika/translations/ru.csv` va `zh.csv`'ga — `test_translations` o'tishi shart.
- Testlar: `bench --site logistika_xitoy run-tests --module <m>`; exit code 0 bo'lsa ham "OK" matnini tekshirish; bir vaqtda ikki test jarayoni yo'q. Redis: `cd /Users/abdulloh/frappe-bench/config && redis-server redis_queue.conf --daemonize yes && redis-server redis_cache.conf --daemonize yes`.
- Commit/push'ni foydalanuvchi qiladi — har commit qadamida commit bloki beriladi (oxirida `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`).
- Order pl1: faqat System Manager, Zakaz oluvchi. Order Detail pl1: System Manager (rw), Xitoy Ichki Logistikasi (rw), Buxgalter yordamchisi (r). KRX: System Manager, Buxgalter yordamchisi. LD pl1: System Manager, Buxgalter yordamchisi (Tashqi'dan olinadi). XEH pl2: faqat `summa, chek, valyuta, tolov_hisobi, sales_invoice, payment_entry`; `kim_tolaydi, tolovchi, rad_izohi` pl0.

## Review Focus

1. KRX'siz eski KZ Transit (patch ishlamagan / KRX o'chirilgan) saqlansa — xato bermasin, KRX qayta yaratilsin.
2. Haydovchi valyutasi sug'urta valyutasidan farq qilsa — har qism o'z valyutasida yozilsin (T2 testi).
3. Yetib borgan reys sotilgandan keyin KRX'da haydovchi summasi o'zgarsa — farq hozirgidek "Xarajat" bo'lib yozilsin, sotuv buzilmasin (mavjud `test_tannarx` sotuvdan keyingi tuzatish testlari KRX orqali o'tishi).
4. Zakaz oluvchi deploy'dan keyin Order narxini ko'radi (Custom DocPerm bor saytda) — T5 testi.
5. Logistika roli `umumiy_info`/`ish_stoli` javobida summa olmaydi — T5 testi.

---

### Task 1: Logistika Settings — "KZ reys" maydonlari

**Files:** Modify `doctype/logistika_settings/logistika_settings.json`, `translations/ru.csv`, `zh.csv`. Test: `tests/test_kz_reys_xarajati.py` (yangi).

**Produces:** Settings maydonlari `kz_sugurta_summasi` (Currency, options `kz_sugurta_valyutasi`), `kz_sugurta_valyutasi` (Link Currency), `kz_xarajat_xodimi` (Link User) — "Sug'urta va to'lov" tab'ida, yangi Section "KZ reys".

- [ ] Test `test_settings_has_kz_reys_fields`: `frappe.get_meta("Logistika Settings").has_field(f)` uchta maydon uchun True. RED → JSON → GREEN.
- [ ] Commit bloki (1-commit).

### Task 2: KZ Reys Xarajati doctype, tannarx va sotuv ko'chishi, KZ Transit pul maydonlarisiz

**Files:**
- Create: `doctype/kz_reys_xarajati/{__init__.py, kz_reys_xarajati.json, .py, .js, _list.js}`
- Modify: `tannarx.py` (`sync_kz_transit_costs`, `resync_kz_transits`, `on_kz_transit_update`, `_cost_breakdown`, `on_settings_update`, `on_sales_invoice_cancel`), `doctype/kz_transit/kz_transit.{json,py,js}`, `order_ochirish.py`, `tozalash.py`, `order_tarixi.py`, `patches/v1_1/kurs_xatosi_tuzatish.py` (import buzilmasin), translations.
- Test: `tests/test_kz_reys_xarajati.py`; moslash: `tests/test_tannarx.py` (`_transit` helper), `test_qarz_kontragent.py`, `test_order_ochirish.py`.

**Interfaces — Produces:**
- `kz_reys_xarajati.get_or_create(kz_transit: str) -> Document` (KRX; yo'q bo'lsa yaratadi, Settings snapshot, assign).
- KRX maydonlari: `kz_transit, order, kz_truck, haydovchi, holati, fakt_yetib_borgan, valyuta, tolov_hisobi, haydovchi_summasi, eski_ovqat_puli, sugurta_summa, sugurta_valyutasi, jami, tannarx_je, sales_invoice`.
- `tannarx.sync_kz_transit_costs(krx: Document)` — manba = KRX; qismlar: `(haydovchi_summasi, valyuta, kz_driver)`, `(sugurta_summa, sugurta_valyutasi, sugurta_kontragenti)`, `(eski_ovqat_puli, valyuta, kz_kontragenti)`; faqat `fakt_yetib_borgan` bo'lsa; satr valyutasi `line["currency"]`.
- Whitelisted `kz_reys_xarajati.sotuv_malumoti(name)`, `sotuv_yaratish(name, summa, sana=None)` — KRX `write` tekshiradi, `tannarx.sale_preview/create_sale(kz_transit_doc, …)`; `sales_invoice` KRX'ga ko'zgu.
- Test helper `_transit(kz, **kw)`: pul kwarg'lari (`oldindan_tolov`→`haydovchi_summasi`, `sugurta_summa`, `kunlik_ovqat_puli`→`eski_ovqat_puli`, `valyuta`, `tolov_hisobi`) KRX'ga yoziladi; `boshqa_harajatlar` olib tashlanadi (testlardagi summalar `eski_ovqat_puli`ga qo'shiladi).

Steps:
- [ ] Testlar (RED): `test_krx_created_with_transit` (KZT insert → KRX bor, `sugurta_summa` = Settings 50, `sugurta_valyutasi` = Settings), `test_settings_change_keeps_old_snapshot` (Settings 50→70: yetib borgan KRX 50 qoladi; yetib bormagan va 0 bo'lgan KRX 70 oladi), `test_costs_posted_on_arrival_and_reversed` (KZT `fakt_yetib_borgan` → KRX manbali Kirim qatorlari; sana o'chirilsa → net 0), `test_sale_from_krx_and_cancel` (`sotuv_yaratish` → KZT va KRX'da bir xil SI; SI cancel → ikkalasida bo'sh, Chiqim yo'q), `test_insurance_own_currency` (valyuta USD, sug'urta CNY → sug'urta qatori `valyuta`=CNY), `test_kz_transit_has_no_money_fields` (meta'da `oldindan_tolov, sugurta_summa, kunlik_ovqat_puli, boshqa_harajatlar, valyuta, tolov_hisobi, tannarx_je` yo'q), `test_transit_delete_removes_krx`.
- [ ] Implement doctype + tannarx + KZT o'zgarishlari + JS (KZT'dan Sotuv/tannarx HTML olib tashlash; KRX formasi maketdagidek, indikator, "Create → Sotuv" — dialog kodi KZT JS'dan ko'chadi).
- [ ] `_transit` helper va mavjud testlarni moslash; `test_tannarx`, `test_qarz_kontragent`, `test_order_ochirish`, `test_kz_reys_xarajati` — OK.

### Task 3: Migratsiya patch'i

**Files:** Create `patches/v1_1/kz_reys_xarajati_ajratish.py`; Modify `patches.txt` ([post_model_sync] oxiriga). Test: `tests/test_kz_reys_xarajati.py`.

**Consumes:** T2 KRX. Eski ustunlar SQL bilan o'qiladi (`oldindan_tolov, sugurta_summa, kunlik_ovqat_puli, valyuta, tolov_hisobi, tannarx_je` — `tabKZ Transit`da ustun bo'lsa); `tabKZ Other Expense` summa > 0 bo'lsa `frappe.throw`.

Algorithm: har KZT (KRX yo'q bo'lsa): KRX `db_insert` (snapshot eski qiymatlardan, Settings emas; `sugurta_valyutasi` = eski `valyuta`), so'ng `update tabTannarx Harakati set manba_doctype='KZ Reys Xarajati', manba_name=<krx> where manba_doctype='KZ Transit' and manba_name=<kzt> and turi in ('Kirim','Xarajat')`; JE `Journal Entry Account.reference_*`ga tegilmaydi. Oldin/keyin: `select order_detail, turi, sum(summa)` Tannarx Harakati va `select account, sum(debit-credit)` GL — teng bo'lmasa `frappe.throw` (migrate tranzaksiyasi bilan rollback). Oxirida `KZ Other Expense` DocType o'chiriladi (`frappe.delete_doc("DocType", …, force=True)`, faqat boshqa joyda ishlatilmasa).

- [ ] Test (RED) `test_patch_moves_money_without_gl_change`: eski uslubda KZT (ustunlarga `frappe.db.set_value`/SQL bilan pul, manba=KZ Transit ledger qatori `db_insert`), KRX o'chirilgan → patch → KRX `haydovchi_summasi`/`eski_ovqat_puli`/`sugurta_summa` eski qiymatlar, ledger manbasi KRX, GL qatorlari soni o'zgarmagan; ikkinchi marta ishga tushirish — o'zgarish yo'q.
- [ ] Implement → GREEN. Commit bloki (2-commit: T2+T3).

### Task 4: KZ Transit — Ichki uchun sug'urta hujjati yuklash

**Files:** `doctype/kz_transit/kz_transit.{py,js,json}` (Ichki pl0 read qatori; `yetkazish_je`, `sales_invoice` hidden+pl1, pl1 — System Manager, Buxgalter yordamchisi), translations. Test: `tests/test_kz_reys_xarajati.py`.

**Produces:** whitelisted `kz_transit.sugurta_hujjat_yuklash(name: str, file_url: str) -> str`.

- [ ] Testlar (RED): `test_ichki_uploads_insurance_doc_only` (Ichki foydalanuvchi: yuklash ishlaydi, `sugurta_hujjat` = url, File `attached_to_name` = KZT; `doc.save()` → PermissionError), `test_other_role_cannot_upload` (Omborchi → PermissionError), `test_tashqi_does_not_get_pl1` (Tashqi: `frappe.get_doc` keyin `apply_fieldlevel_read_permissions` → `sales_invoice` None; `frappe.has_permission("KZ Reys Xarajati")` False).
- [ ] Implement → GREEN. Commit bloki (3-commit).

### Task 5: Permlevel'lar, Custom DocPerm, API tekshiruvlari

**Files:** JSON: `order`, `order_detail`, `order_detail_fura`, `logistic_documentation`, `xitoy_eksport_hujjati`, `peregruz`; `ruxsatlar.py`; `order_detail_umumiy.py`; `ish_stoli.py` (`_xil`, `_ilb`); `mini_app/serializers.py` (agar logistika rollariga pul bersa); XEH JS (pl2'dan chiqqan maydonlar). Test: `tests/test_pul_ruxsatlari.py` (yangi), `tests/test_ruxsatlar.py`.

**Produces:** `ruxsatlar.LEVEL_MATRIX = {"Order": {1: {"System Manager": "rw", "Zakaz oluvchi": "rw"}}}` — `apply()` faqat doctype'da Custom DocPerm bo'lsa shu (doctype, rol, permlevel) qatorlarini yaratadi/yangilaydi. Helper `pul.korinadimi(doctype: str) -> bool` (yangi `erp_for_logistics/pul.py`): `1 in frappe.get_meta(doctype).get_permlevel_access("read")`.

- [ ] Testlar (RED): `test_logistics_roles_see_no_money` — Ichki va Tashqi foydalanuvchi uchun `get_permlevel_access("read")`da 1 yo'q: Order, Order Detail, Peregruz, LD (Tashqi); XEH'da Ichki uchun 2 yo'q, `kim_tolaydi` permlevel 0; `test_xil_sees_od_costs_not_order_price` (XIL: OD 1 read+write bor, Order 1 yo'q), `test_custom_docperm_gets_order_pl1` (Order'ga `setup_custom_perms` → `ruxsatlar.apply()` → Custom DocPerm (Order, Zakaz oluvchi, 1) bor; pl0 qatorlari soni o'zgarmagan), `test_umumiy_info_hides_costs` (Ichki foydalanuvchi `umumiy_info` javobida pul kaliti yo'q, System Manager'da bor), `test_ish_stoli_xil_money_hidden_without_pl1` (XIL+Ichki foydalanuvchi — pl1 bor → ustunlar bor; pl1'siz → "Fura summasi" ustuni yo'q), `test_ilb_kpi_buxgalteriyada`.
- [ ] Implement → GREEN; `test_ruxsatlar`, `test_ish_stoli`, `test_translations` OK. Commit bloki (4-commit).

### Task 6: Mening ishim — KZ reys xarajatlari

**Files:** `ish_stoli.py` (`_kz_reys_xarajati()`, `ish_stoli()`da `_tolov`, `_xarajat_kiritish` qatoriga), translations. Test: `tests/test_ish_stoli.py`.

**Consumes:** T1 `kz_xarajat_xodimi`, T2 KRX.

- [ ] Test (RED) `test_kz_xarajat_xodimi_sees_missing_driver_amounts`: Settings `kz_xarajat_xodimi` = test user; yo'lga chiqqan (holati "Yo'lda") va `haydovchi_summasi`=0 KRX ro'yxatda, summa kiritilgani yo'q; KPI "Kiritilmagan" = 1; route `["Form","KZ Reys Xarajati",name]`; boshqa foydalanuvchida bo'lim yo'q.
- [ ] Implement → GREEN. KRX JS: `frappe.route_options`/`frm` ochilganda summa bo'sh bo'lsa `haydovchi_summasi`ga fokus.
- [ ] To'liq suite (84 modul) — faqat ma'lum `test_xarajat_guruhlari_patch`. Commit bloki (5-commit).
