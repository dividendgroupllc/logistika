# Order Detail forma — Bosqich 2 (fura darajasidagi holat) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Har fura qatorida avtomatik `fura_holati` (Reja / Yo'lda / Omborda / KZ'ga ortildi) va Order Detail'da furalar bo'yicha xulosa.

**Architecture:** Hisoblash `furalar.py`da: `fura_holati(row, order_detail)` (bitta qator), `holat_summary(order_detail, rows)` (xulosa dict), `refresh_holat(order_details)` (DB'dan o'qib `db.set_value` bilan yozadi). Order Detail `validate` xotirada hisoblaydi; boshqa hujjatlar `refresh_holat` chaqiradi: `mark_arrived`/`unmark_arrived` (Warehouse Intake va Peregruz shular orqali), KZ Truck Loading `on_submit`/`on_cancel`, `send_dispatched`.

**Tech Stack:** Frappe v15 / ERPNext v15.

**Spec:** `docs/superpowers/specs/2026-12-06-order-detail-forma-design.md` (3-bo'lim, 9-bo'lim)

## Global Constraints

- `status` va ruscha status matnlari o'zgarmaydi. "Bekor" Select ro'yxatida bor, lekin hech qayerda qo'yilmaydi (2026-12-06 qaror).
- Saqlanadigan matn (`holat_xulosa`) tarjima qilinmaydi (1-bosqich review saboqi); Select qiymatlari va labellar ru/zh tarjimasi bilan.
- JSON o'zgarsa `modified` oshiriladi, `field_order` asl tartibda saqlanadi (faqat qo'shiladi).
- Patch — `patches.txt` oxiriga `logistika.patches.v1_1.fura_holati_hisoblash`.
- Testlar `rt.sh`; bir vaqtda bitta test jarayoni.

## Review Focus

1. Qisman ortilgan fura (qoldiq > 0) — "Omborda" qoladi.
2. Peregruz orqali to'g'ridan KZ'ga o'tgan fura (ombor yozuvi yo'q, qoldiq 0) — "KZ'ga ortildi".
3. KZ Truck Loading cancel — qoldiq qaytadi, holat "Omborda".
4. Umumiy fura (bir raqam bir nechta Order Detail'da) — har Order Detail o'z qoldig'i bo'yicha.
5. Ish oynalari "yo'lda" sonlari o'zgarmaydi (`Reja` + `Yo'lda` = avvalgi "kelmagan").

---

### Task 1: Maydonlar va hisoblash

**Files:** `order_detail_fura.json` (`fura_holati` Select RO, `in_list_view`), `order_detail.json` (`sec_holat` bo'limi: `fura_soni`, `yolda_soni`, `omborda_soni`, `ortilgan_soni` Int; `reja_tonna`, `fakt_tonna`, `reja_kub`, `fakt_kub`, `jami_joy` Float; `holat_xulosa` Data `in_list_view` — hammasi RO, `no_copy`), `furalar.py`, `order_detail.py` (`validate`'da `set_holat(self)` — `validate_furalar`dan keyin), translations. Test: `tests/test_fura_holati.py`.

**Interfaces — Produces:**
- `fura_holati(row, order_detail: str | None) -> str` — TZ 3.1 jadvali; "KZ'ga ortildi": `fakt_kelish_sanasi` + `stock_rows([od], china_truck=plate)` qoldig'i yig'indisi ≤ 1e-6 + submit qilingan KZ Load Item (`order=od`, `china_truck=plate`) yoki Peregruz Item (`order=od`, `coalesce(nullif(i.china_truck,''), p.manba_china_truck)=plate`).
- `holat_summary(order_detail: str, rows) -> dict` — 3.2 maydonlari; `holat_xulosa = f"{yolda} yo'lda · {omborda} omborda · {ortilgan} KZ'ga ortilgan"`; `jami_joy` — shu Order Detail Ichki Deklaratsiyalaridagi `total_boxes` yig'indisi.
- `refresh_holat(order_details: list[str]) -> None`.

- [ ] Test (`LdQatorBase` zanjiri): `test_status_flow` — Reja → (`send_dispatched`, `telegram_jobs.enqueue` mock) Yo'lda → (`_arrive`) Omborda, xulosa `"0 yo'lda · 1 omborda · 0 KZ'ga ortilgan"` → (KZL to'liq submit) KZ'ga ortildi, `ortilgan_soni == 1` → (KZL cancel) Omborda. `test_partial_loading_stays_in_warehouse`. `test_summary_totals` — `fura_soni`, `jami_joy` (pekin listlar joyi), `reja_tonna`.
- [ ] RED → implement → GREEN.

### Task 2: Chaqiruv nuqtalari

`furalar.mark_arrived`/`unmark_arrived` oxirida `refresh_holat(order_details)`; KZ Truck Loading `on_submit`/`on_cancel` oxirida (`yuklar[].order` bo'yicha); `send_dispatched`da `fakt_chiqish_sanasi` yozilgach. Task 1 testlari shu orqali o'tadi (Task 1 bilan birga bajariladi).

### Task 3: Patch va ish oynalari

- `patches/v1_1/fura_holati_hisoblash.py`: `refresh_holat(hamma Order Detail)`. Test: `test_patch_recomputes` (`db.set_value` bilan tozalab, `execute()` → tiklanadi).
- `ish_stoli.py:63` va `boshqaruv.py:123,230` — "kelmagan" sharti `fura_holati in ('Reja', "Yo'lda")` (ish_stoli SQL) / `r.fura_holati in (...)` (boshqaruv, maydon so'rovga qo'shiladi). Mavjud `test_ish_stoli`, `test_boshqaruv` o'tishi shart.
- Prod nusxasida migrate: Bagdan-1-1 `holat_xulosa == "0 yo'lda · 3 omborda · 0 KZ'ga ortilgan"`, `jami_joy == 1895`. To'liq suite.
