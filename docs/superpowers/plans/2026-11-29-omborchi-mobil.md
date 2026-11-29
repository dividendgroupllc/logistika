# Omborchi mobil + Face ID kirish — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Omborchi telefondan tarozi va rasmlar bilan tushirish/ortishni bajaradi; omborchi akkauntiga parol + GPS + selfi + passkey (Face ID) bilan kiriladi, har kirish jurnalga yoziladi.

**Architecture:** Mavjud Warehouse Intake / KZ Truck Loading hujjatlariga tarozi va rasm maydonlari qo'shiladi; `omborchi.py` telefon sahifasi (`/app/omborchi`) uchun qadamli API beradi. Kirish himoyasi: `on_session_creation` sessiyani "tasdiqlanmagan" qiladi, `before_request` uni `/ombor-kirish`ga yo'naltiradi; u yerda GPS + selfi + WebAuthn (o'zimizning `passkey.py`, `cryptography` bilan) tasdiqlanadi.

**Tech Stack:** Frappe v15, Python `cryptography`, brauzer WebAuthn / Geolocation / kamera, Frappe desk page (jQuery).

**Spec:** docs/superpowers/specs/2026-11-29-omborchi-mobil-design.md

## Global Constraints

- Yangi Python kutubxona qo'shilmaydi (`webauthn`, `fido2`, `cbor2` yo'q) — `cryptography` bilan.
- Himoya faqat Logistika Settings `omborchi_kirish_himoyasi = 1` bo'lsa; faqat `Omborchi` roli bor va `System Manager` yo'q foydalanuvchilarga.
- Tarozi/rasm majburiyligi faqat `ombor_tarozi_majburiy = 1` bo'lsa, faqat submit'da.
- Vazn farqi > 10% — ogohlantirish (`frappe.msgprint`), to'xtatmaydi.
- Selfi — yopiq fayl; Omborchi Kirish / Omborchi Passkey faqat System Manager'ga.
- Yangi UI matnlari ru.csv va zh.csv'ga (`test_translations`).
- Server/Client Script yo'q — hammasi ilova kodida.

## Review Focus

1. Tasdiqlanmagan sessiya bilan `/api/method/...` (masalan `frappe.client.get_list`) chaqirilsa — rad etilishi kerak (faqat sahifa emas).
2. Boshqa foydalanuvchining passkey'i bilan tasdiqlash (credential_id boshqa user'niki) — rad.
3. Eski challenge'ni qayta ishlatish (replay) — rad; challenge bir martalik.
4. Tasdiqlashdan keyin sign_count kamaysa (klonlangan kalit) — rad.
5. Himoya o'chiq bo'lganda yoki System Manager uchun — hech narsa o'zgarmaydi.

---

### Task 1: Tarozi va rasmlar sxemasi + tekshiruv

**Files:**
- Create: `logistika/erp_for_logistics/doctype/ombor_rasm/` (istable: rasm Attach Image reqd, bosqich Select `Kirish\nYuk kelgan\nTushirilgan\nBo'sh tarozi\nOrtish\nChiqish tarozi` reqd, vaqt Datetime, lat Float, lng Float)
- Modify: `warehouse_intake.json` (+ `kirish_vazni` Float "Kirish vazni (t)", `rasmlar` Table Ombor Rasm, bo'lim "Tarozi va rasmlar"), `warehouse_intake.py`
- Modify: `kz_truck_loading.json` (+ `bosh_vazn`, `chiqish_vazn`, `tarozi_yuk_vazni` read_only, `rasmlar`), `kz_truck_loading.py`
- Modify: `logistika_settings.json` (+ `omborchi_kirish_himoyasi` Check, `ombor_tarozi_majburiy` Check, bo'lim "Omborchi")
- Create: `logistika/erp_for_logistics/ombor_tarozi.py`
- Test: `logistika/erp_for_logistics/tests/test_ombor_tarozi.py`

**Interfaces:**
- Produces: `ombor_tarozi.validate_intake(doc)`, `ombor_tarozi.validate_loading(doc)` (validate'dan chaqiriladi; `doc.docstatus == 1` bo'lganda (submit) majburiylik), `ombor_tarozi.has_photo(doc, bosqich) -> bool`

- [ ] Tests: `test_loading_net_weight_computed` (bosh 15, chiqish 35.5 → tarozi_yuk_vazni 20.5); `test_required_on_submit_when_enabled` (flag=1: WI kirish_vazni yo'q → ValidationError; KZL chiqish rasmi yo'q → ValidationError); `test_not_required_when_disabled`; `test_weight_mismatch_warns_not_blocks` (jami_tonna 10, tarozi 12 → msgprint, submit o'tadi).
- [ ] Run → FAIL; implement; reload-doc; run → PASS.

### Task 2: Telefon sahifasi API (`omborchi.py`)

**Files:**
- Create: `logistika/erp_for_logistics/omborchi.py`
- Test: `logistika/erp_for_logistics/tests/test_omborchi_api.py`

**Interfaces:**
- Consumes: Task 1 maydonlari; mavjud `ombor_ledger.pull_for_warehouse_intake(fura)`, `ombor_ledger.pull_for_kz_loading(order, kz_truck, ...)`, `api.china_plates_on_road`.
- Produces (hammasi `@frappe.whitelist()`, rol: Omborchi yoki System Manager):
  - `home() -> {"drafts": [{doctype, name, title, step}], "trucks": [plate...]}`
  - `start_intake(fura) -> name` (qoralama WI, items tortilgan; shu fura uchun qoralama bo'lsa — o'sha)
  - `kz_options() -> [{order, kz_truck}]` (Truck Dispatch, ortilmagan)
  - `start_loading(order, kz_truck) -> name`
  - `get_doc(doctype, name) -> dict` (faqat kerakli maydonlar + rasmlar + qatorlar)
  - `save_values(doctype, name, values)` (ruxsat: kirish_vazni, bosh_vazn, chiqish_vazn, qatorlarning fakt_qty/fakt_ortilgan)
  - `add_photo(doctype, name, bosqich, file_url, lat=None, lng=None)`
  - `submit(doctype, name)`
- [ ] Tests: `test_start_intake_pulls_items_and_reuses_draft`, `test_save_values_whitelist_only` (boshqa maydon — e'tiborsiz), `test_add_photo_requires_own_attached_file`, `test_submit_runs_normal_flow` (WI submit → Ombor Harakati bor), `test_role_required`.
- [ ] Run → FAIL; implement; run → PASS.

### Task 3: `/app/omborchi` sahifasi (UI)

**Files:**
- Create: `logistika/erp_for_logistics/page/omborchi/{__init__.py, omborchi.json, omborchi.js}`; CSS → `public/css/boshqaruv.css` (`.omb-*`)
- Modify: translations

- Bosh ekran (2 tugma + qoralamalar), tushirish qadamlari (fura → kirish vazni+rasm → yuk kelgan rasmlari → fakt sonlar → tushirilgan rasmlari → Tasdiqlash), ortish qadamlari (Order+KZ → bo'sh vazn+rasm → ortish rasmlari → fakt ortilgan / "Hammasini ortish" → chiqish vazn+rasm, farq % → Tasdiqlash). Rasm: `<input type=file accept=image/* capture=environment>`, canvas bilan ≤1600px JPEG, `frappe.FileUploader`siz to'g'ridan `upload_file` (is_private=1, doctype/docname), keyin `add_photo`. GPS — rasm bilan (bo'lsa).
- [ ] `node --check`; `test_translations` PASS. Page roli: Omborchi, System Manager.

### Task 4: Passkey (WebAuthn) tekshiruvi

**Files:**
- Create: `logistika/erp_for_logistics/doctype/omborchi_passkey/` (user Link User, credential_id Data unique, public_key Long Text (SPKI base64url), alg Int, sign_count Int, qurilma Data; ruxsat — System Manager)
- Create: `logistika/erp_for_logistics/passkey.py`
- Test: `logistika/erp_for_logistics/tests/test_passkey.py` (authenticator `cryptography` ec.SECP256R1 bilan soxtalanadi)

**Interfaces:**
- Produces: `registration_options(user) -> dict`, `verify_registration(user, credential: dict) -> passkey_name`, `assertion_options(user) -> dict`, `verify_assertion(user, credential: dict) -> passkey_name`. Challenge cache'da (`passkey:{user}:{purpose}`, 5 daqiqa, bir martalik). rp_id = `frappe.local.request.host` hostname (testda `frappe.local.site` yoki parametr), origin = `frappe.utils.get_url()`.
- [ ] Tests: `test_register_and_assert_ok`, `test_wrong_challenge_rejected`, `test_replay_rejected`, `test_other_users_credential_rejected`, `test_sign_count_regression_rejected`, `test_wrong_origin_rejected`, `test_user_verification_flag_required`.
- [ ] Run → FAIL; implement (authData: rpIdHash(32) | flags(1: UP=0x01, UV=0x04) | signCount(4); imzo = sign(authData + sha256(clientDataJSON)); ES256 (-7) va RS256 (-257)); run → PASS.

### Task 5: Kirish himoyasi + jurnal + `/ombor-kirish`

**Files:**
- Create: `logistika/erp_for_logistics/doctype/omborchi_kirish/` (user, vaqt, lat, lng, aniqlik, selfi Attach Image, qurilma Small Text, ip Data, natija Select `Muvaffaqiyatli\nRad etildi`, sabab Data; faqat System Manager; formada xarita havolasi)
- Create: `logistika/erp_for_logistics/ombor_kirish.py`; `logistika/www/ombor-kirish.html`, `ombor-kirish.py`
- Modify: `hooks.py` (`on_session_creation`, `before_request` ro'yxatiga qo'shish)
- Test: `logistika/erp_for_logistics/tests/test_ombor_kirish.py`

**Interfaces:**
- Consumes: Task 4 `passkey.*`.
- Produces: `ombor_kirish.on_session_creation(login_manager)`, `ombor_kirish.guard_request()`, `is_protected(user) -> bool`, whitelisted: `status()`, `save_location(lat, lng, accuracy)`, `save_selfie(file_url)`, `begin_passkey() -> options` (registratsiya yoki tasdiqlash), `finish_passkey(credential) -> {"ok", "redirect"}`. Sessiya holati cache'da `ombor_kirish:{sid}` = {verified, lat, lng, accuracy, selfie, kirish}.
- [ ] Tests: `test_unprotected_users_untouched` (flag 0 / System Manager), `test_protected_session_blocks_api` (guard → PermissionError `/api/method/frappe.client.get_list`), `test_allowed_paths_pass` (`/ombor-kirish`, `ombor_kirish.*`, `/api/method/logout`, `/assets/...`), `test_full_flow_verifies_and_logs` (lokatsiya → selfi → passkey → verified, Omborchi Kirish "Muvaffaqiyatli" lat/lng/selfi bilan), `test_passkey_without_location_or_selfie_rejected`, `test_failed_assertion_logged`.
- [ ] Run → FAIL; implement; run → PASS.

### Task 6: Yakun

- [ ] Tarjimalar (ru/zh); `bench build --app logistika`; barcha logistika test modullari (`t.sh`); spec'dagi qarorlar bilan solishtirish.
