# Mix zakaz pekin list Implementation Plan

**Goal:** Mix Order'da bitta Loading List'ni qatorma-qator zavodlarga bo'lish va har yuk qatoriga pekin list izini ombordan LD/XEH'gacha olib borish.
**Spec:** docs/superpowers/specs/2026-12-02-mix-zakaz-pekin-list-design.md
**Execution:** native (bitta sessiya).

## Task 1: Iz maydoni va ledger
- `ichki_deklaratsiya` maydoni: Ombor Harakati, Warehouse Intake Item, KZ Ortish Rejasi Item, KZ Load Item, Peregruz Item.
- `get_pekin_rows` → `parent as ichki_deklaratsiya`; WI/plan/peregruz tortishi, ledger yozuvi, `stock_rows`/`_query_balances`/`validate_no_overissue` kaliti, `apply_plan` kaliti (izsiz reja qatori — eski kalit).
- Test: `tests/test_pekin_izi.py::test_trace_flows_intake_to_loading`, `test_overissue_per_pekin_list`.

## Task 2: LD va XEH faqat ortilgan pekin listlar
- `ld_zavodlar.truck_declarations`, `xitoy_eksport_hujjati.ensure_for_loading`, `declaration_kz_trucks`.
- Test: `test_unloaded_factory_not_in_ld_or_xeh` (2 zavod, bittasining qatori ortilmaydi → LD 1 zavod, XEH 1 ta).

## Task 3: Mix zakaz
- Order `mix_zakaz` Check; `pekin_yuklash.mix_info`, `pekin_yuklash.save_mix(order_detail, fura, rows, replace)`; Kimi `supplier` matn maydoni; dialog jadvali.
- Test: `test_pekin_yuklash.test_mix_splits_by_factory_and_number`, `test_mix_requires_factory_per_row`, `test_mix_factory_must_be_in_order`.

## Task 4: Patch + tarjimalar + to'liq suite
- `patches/v1_1/pekin_izi.py` (bir ma'noli bo'lsa iz qo'yadi). Test: `test_patch_backfills_unambiguous`.
- ru/zh tarjimalar; 76+ modul suite.
