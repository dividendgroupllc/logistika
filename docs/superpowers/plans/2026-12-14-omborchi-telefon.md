# Omborchi telefon bosh sahifasi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Omborchi telefondan kirsa — qulay bosh sahifa (kelayotgan furalar, KZ ortish, bugun) va qadamli tushirish/ortish.

**Architecture:** Telefon sahifasi Page `omborchi` → `omborchi-telefon` ga ko'chadi (v16'da "Omborchi" workspace slug'i `/desk/omborchi` ni egallaydi — workspace sahifadan ustun). `omborchi.home()` bosh sahifa ma'lumotini bitta so'rovda beradi; `omborchi_mobil.js` telefonda omborchini bosh sahifa/workspace'dan shu sahifaga o'tkazadi.

**Tech Stack:** Frappe v16 (v15 lokal mos), Python, jQuery page.

**Spec:** docs/superpowers/specs/2026-12-14-omborchi-telefon-design.md

## Global Constraints
- Yo'l har joyda `/app/omborchi-telefon` (v16 `/desk/...` ga yo'naltiradi, v15'da ham ishlaydi); JS'da `frappe.set_route("omborchi-telefon")`.
- Yangi UI matnlari ru.csv + zh.csv da; JS metod yo'llari literal.
- Kompyuterdagi Cowork oynasi (bazadagi Custom HTML Block) o'zgarmaydi.

## Review Focus
- Fura bir nechta Order Detail'da (bir nechta mijoz) → bitta qator, mijozlar vergul bilan.
- Kelish sanasi yo'q fura → ro'yxat oxirida, sana bo'sh.
- Omborchida System Manager ham bor → o'tkazilmaydi (kompyuterdagidek).
- Omborchi verifikatsiyadan (ombor_kirish) keyin → yangi sahifaga.
- Eski `omborchi` Page yozuvi bazada qolsa → patch o'chiradi.

---

### Task 1: home() ma'lumoti

**Files:** Modify `logistika/erp_for_logistics/omborchi.py` (`home`), `logistika/erp_for_logistics/furalar.py`; Test `logistika/erp_for_logistics/tests/test_omborchi_api.py`

**Interfaces — Produces:** `furalar.arriving_for_warehouse() -> list[{"fura": str, "kliyent": str, "sana": date|None}]` (on_road + omborga_korinsin, sana = min(kelish_sanasi), sanasizlar oxirida); `omborchi.home()` yangi kalitlar: `arriving` (har biri + `draft`: WI nomi|None), `kz` (= `kz_options()`), `today` `{"intake": int, "loading": int}` (bugun tasdiqlangan WI / KZL), `user` (to'liq ism). `trucks`, `drafts`, `dosmotr` qoladi.

- [ ] Test `test_home_arriving_client_date_draft`: `_od(20)`, fura qatoriga `kelish_sanasi` → `arriving` da PLATE: `kliyent` = Order kliyenti, `sana` = o'sha sana, `draft` None; `start_intake` dan keyin `draft` = nomi.
- [ ] Test `test_arriving_two_clients_one_row_and_undated_last`: bitta plate ikki Order Detail'da → bitta qator, ikkala mijoz; sanasiz fura oxirida.
- [ ] Test `test_home_today_and_kz_keys`: `today.intake == count(WI, docstatus=1, sana=today)`, `kz` == `kz_options()`.
- [ ] Yiqilishini ko'rish → implement → o'tishi.

### Task 2: Sahifa ko'chishi va yo'llar

**Files:** `page/omborchi/` → `page/omborchi_telefon/` (`omborchi_telefon.json` name/page_name `omborchi-telefon`, `omborchi_telefon.js`); `public/js/omborchi_mobil.js`; `ombor_kirish.py` `HOME`; patch `patches/v1_1/omborchi_page_kochirish.py` (eski Page `omborchi` o'chiriladi) + `patches.txt`; testlardagi yo'llar.

- [ ] Test `test_home_route_is_phone_page`: `ombor_kirish.HOME == "/app/omborchi-telefon"`; Page `omborchi-telefon` mavjud; patch eski `omborchi` Page'ni o'chiradi.
- [ ] Mavjud testlardagi `page/omborchi/omborchi.js` yo'llari yangilanadi.
- [ ] `omborchi_mobil.js`: faqat Omborchi (SM emas) + telefon → route bo'sh, `desktop`, yoki `["Workspaces", ...]` bo'lsa `frappe.set_route("omborchi-telefon")`.

### Task 3: Bosh sahifa ko'rinishi

**Files:** `page/omborchi_telefon/omborchi_telefon.js` (`home()`), `public/css/boshqaruv.css` (`.omb-*`), translations.

- [ ] `home()`: salom + sana + 🔄; "Kelayotgan furalar (N)" kartalari (raqam · mijoz · sana, draft belgisi) → `data-fura`; "KZ furaga ortish (N)" → `data-kz`; davom etayotganlar, dosmotr; "Bugun: tushirildi X · ortildi Y"; "🏭 Zavod olib kelgan yuk" tugmasi.
- [ ] `test_translations`, `test_js_methods_whitelisted` o'tadi; v16 da tegishli modullar.
