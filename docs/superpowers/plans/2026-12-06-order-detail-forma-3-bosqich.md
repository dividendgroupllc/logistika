# Order Detail forma — Bosqich 3 (forma dizayni) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Order Detail formasi 6 tabga bo'linadi (Umumiy, Furalar, Pekin list, Kuzatuv, Xarajatlar, Hujjatlar); Umumiy tabda kartalar, ogohlantirishlar va fura kartalari; Furalar jadvali/qator formasi rasmdagidek; yetib kelgan qator qulflanadi.

**Architecture:** Ma'lumot bitta server metodidan: `order_detail.umumiy_info(order_detail) -> dict` (kartalar, ogohlantirishlar, furalar, xarajatlar). JS uni `umumiy_html` va `xarajat_html` HTML maydonlariga chizadi. Qulflash: JSON `read_only_depends_on` + `validate_furalar`da server tekshiruvi; tizim maydonlari saqlashda DB'dagi qiymatdan olinadi.

**Tech Stack:** Frappe v15 / ERPNext v15.

**Spec:** `docs/superpowers/specs/2026-12-06-order-detail-forma-design.md` (4-bo'lim, 9-bo'lim "Bosqich 3 qarorlari")

## Global Constraints

- Haydovchi kartasi (Supplier) o'zgarmaydi; "Xitoy Mashina" doctype yo'q (foydalanuvchi qarori).
- JSON o'zgarsa `modified` oshiriladi, `field_order` asl tartibda — faqat qo'shiladi/ko'chiriladi.
- Saqlanadigan matn (`holat_xulosa`) tarjima qilinmaydi; yangi label/JS matnlari ru.csv + zh.csv.
- Prod'da Server/Client Script yo'q — hammasi app kodida.
- Testlar `rt.sh`; bir vaqtda bitta test jarayoni.

## Review Focus

1. Eski ochiq forma saqlansa `fakt_kelish_sanasi`/`fakt_tonna`/`ichki_deklaratsiya` o'chib ketmasligi.
2. System Manager bo'lmagan foydalanuvchi yetib kelgan qatorda tonna/sana/haydovchini o'zgartira olmasligi; yetib kelmagan qatorda erkin.
3. Truck Dispatch'siz Order — "biriktirilmagan" ogohlantirishi chiqmaydi.
4. Yangi (saqlanmagan) Order Detail — Umumiy tab xato bermaydi.
5. Umumiy fura (bir raqam bir nechta Order Detail'da) — kartalar faqat shu Order Detail qatori bo'yicha.

---

### Task 1: `reja_soni`, `tonna`, holat_xulosa

**Files:** `order_detail.json` (`reja_soni` Int RO no_copy, `sec_holat`da `fura_soni`dan keyin), `order_detail_fura.json` (`tonna` Float RO no_copy), `furalar.py`, `order_detail.py::set_holat`, patches.txt (`logistika.patches.v1_1.fura_holati_hisoblash #2026-12-06b`), `test_fura_holati.py`.

**Produces:** `holat_summary(...)["reja_soni"]`; `holat_xulosa = f"{reja} reja · {yolda} yo'lda · {omborda} omborda · {ortilgan} KZ'ga ortilgan"`; qator `tonna = row_load(row)[0]` (`set_holat` va `refresh_holat`da yoziladi).

- [ ] Test: mavjud xulosa satrlari yangi formatga; `test_status_flow`da `reja_soni` 1 → 0; `test_row_tonna` — fakt bo'lmasa taxminiy, pekin listdan keyin fakt.
- [ ] RED → implement → GREEN.

### Task 2: Qulflash va tizim maydonlarini saqlash

**Files:** `order_detail.py::validate_furalar`, `order_detail_fura.json` (`read_only_depends_on`), test `tests/test_order_detail_umumiy.py`.

- `LOCKED = ("xitoy_haydovchi", "xitoy_mashina_nomeri", "truck_type", "taxminiy_tonna", "taxminiy_kub", "zavoddan_chiqish_sanasi", "kelish_sanasi", "fakt_chiqish_sanasi")` — `old.fakt_kelish_sanasi` bor va foydalanuvchida System Manager roli yo'q bo'lsa, o'zgarsa `frappe.throw(_('{0}: "{1}" omborga kelgan — "{2}"ni faqat System Manager o\'zgartira oladi'))`.
- `SYSTEM = ("fakt_kelish_sanasi", "fakt_tonna", "fakt_kub", "ichki_deklaratsiya", "fura_pi", "tannarx_je", "jonatish_xabari_yuborildi")` — mavjud qatorda `row.set(f, old.get(f))` (validate boshida, boshqa tekshiruvlardan oldin).
- JSON: LOCKED maydonlar `read_only_depends_on: eval:doc.fakt_kelish_sanasi && !frappe.user.has_role('System Manager')`.

- [ ] Testlar: `test_stale_save_keeps_arrival` (db.set_value bilan keldi, eski doc `fakt_kelish_sanasi=None` bilan saqlanadi → DB'da qoladi); `test_arrived_row_locked_for_non_manager` (`frappe.set_user` Logistika foydalanuvchisi → `taxminiy_tonna` o'zgartirish ValidationError); `test_manager_can_edit_arrived_row`; `test_unarrived_row_editable_for_non_manager`.
- [ ] RED → implement → GREEN.

### Task 3: Tablar va `umumiy_info`

**Files:** `order_detail.json` (Tab Break'lar, `umumiy_html`, `xarajat_html`, `sec_pekin`), `order_detail.py::umumiy_info` (whitelist, `frappe.has_permission("Order Detail", "read", doc, throw=True)`), `test_order_detail_umumiy.py`, `test_order_detail` (fields[1] tekshiruvi — tab qo'shilgani uchun "birinchi ma'lumot maydoni").

Tablar: `tab_umumiy` "Umumiy" → `umumiy_html`, `sec_asosiy`…, `sec_holat`…; `tab_furalar` "Furalar" → `sec_fura`, `furalar`; `tab_pekin` "Pekin list" → `sec_pekin`, `pekin_listlar_html`; `tab_kuzatuv` "Kuzatuv" → `sec_kuzatuv`, `kunlik_kuzatuv`; `tab_xarajat` "Xarajatlar" → `xarajat_html`, `sec_xarajat`, `valyuta`, `tannarx_je`; `tab_hujjatlar` "Hujjatlar" `show_dashboard: 1`.

`umumiy_info` qaytaradi:
- `cards`: `fura_soni`, `holat_xulosa`, `fakt_tonna`, `reja_tonna`, `pekin_yuklangan` (ichki_deklaratsiya bor qatorlar), `pekin_qator`, `jami_joy`, `kz_furalar` [{name, mashina_raqami}] (Truck Dispatch, `order` = OD.order, docstatus < 2).
- `warnings` [{level: "orange"|"red", text, plates, doctype?, name?, action?}]: biriktirilmagan (Omborda qator, `Truck Dispatch Fura` (`order_detail`, `china_truck`) yo'q, Order'da TD bor) — orange; pekin list yo'q — red, action "pekin"; joy 0 (shu OD deklaratsiyalarida `total_boxes` 0 qator) — red, doctype Ichki Deklaratsiya; kechikyapti (`kelish_sanasi < today`, `fakt_kelish_sanasi` bo'sh) — red, action "furalar".
- `trucks` [{name, plate, holat, turi, progress, chiqdi, keldi, tonna, joy}]; progress Reja 0, Yo'lda 50, qolgan 100.
- `costs` [{plate, fura_haqi, sugurta, konteyner, jami, fura_pi, pi_holat}] + jami.

- [ ] Testlar: `test_tabs_and_dashboard` (meta: 6 Tab Break tartibda, oxirgisi `show_dashboard`); `test_unassigned_warning` (TD bor, bitta Omborda fura TD'da yo'q → orange, plates); `test_no_dispatch_no_warning`; `test_missing_pekin_and_late_warnings`; `test_trucks_and_costs`.
- [ ] RED → implement → GREEN.

### Task 4: JS, CSS, tarjimalar

**Files:** `order_detail.js` (render `umumiy_html`/`xarajat_html` `refresh`da, `frm.is_new()` bo'lsa bo'sh; karta bosilsa `frm.scroll_to_field("furalar")` + `grid_rows_by_docname[name].show_form()`; `frm.page.set_indicator`), `public/css/order_detail.css`, `hooks.py` `app_include_css`, `translations/ru.csv`, `zh.csv`.

- [ ] `test_translations` o'tadi; `bench build --app logistika`.
- [ ] Prod nusxasida migrate; Bagdan-1-1 `umumiy_info` → "2 fura KZ furaga biriktirilmagan — E47656, J5418". To'liq suite.
