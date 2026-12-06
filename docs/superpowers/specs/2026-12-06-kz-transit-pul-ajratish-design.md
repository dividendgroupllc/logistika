# KZ Transit'dan pulni ajratish va logistika rollaridan pulni yashirish — dizayn

**Sana:** 2026-12-06 · **App:** `logistika` (Frappe/ERPNext v15)
**Asos:** foydalanuvchi TZ'si "2026-12-06-kz-transit-pul-ajratish.md" va 7 ta maket rasm
(01 KZ Transit — Tashqi operator, 02 — Ichki sug'urta yuklash, 03 KZ Reys Xarajati, 04 Sotuv dialogi,
05 Logistika Settings, 06 Mening ishim, 07 pul ruxsatlari jadvali). Bu hujjat TZ'ni to'liq qamraydi va
suhbatda qabul qilingan qarorlarni qo'shadi; TZ bilan farq bo'lsa — shu hujjat ustun.

## 1. Nima uchun

KZ Transit'ni Tashqi operator ("Tashqi logistika bo'limi") yuritadi, lekin unda haydovchi bilan
kelishilgan summa, sug'urta, ovqat puli va "Sotuv" turibdi — operator pulni ko'radi va o'zgartiradi.
Maqsad: logistika xodimlari (Ichki va Tashqi) **hech qayerda** pulni ko'rmasin; pulni alohida xodim
yuritadi.

**Maqsadlar**
- KZ Transit — faqat operativ: fura, haydovchi, holat, yo'lga chiqish, slijeniya, yetib borish, chat.
- Pul KZ Transit'dan yangi **KZ Reys Xarajati** (KRX) doctype'iga va Logistika Settings'ga ko'chadi.
- "Ichki logistika bo'limi" va "Tashqi logistika bo'limi" hech qaysi hujjatda pul ko'rmaydi: formada,
  ro'yxatda, Report view'da, eksportda **va server API javoblarida** (pastda 6-bo'lim).
- Ichki logistika KZ sug'urta hujjatini yuklay oladi, summasini ko'rmaydi.

**Maqsad emas**: yangi rol yaratish; Order/Order Detail tannarx hisob-kitob mantig'ini o'zgartirish;
`delivered_tonnage`, `undo_delivery`, `on_sales_invoice_cancel` mantig'i.

**Anti-maqsadlar** (texnik ishlasa ham muvaffaqiyatsizlik):
- Patch'dan keyin biror Order Detail'ning tannarx yig'indisi o'zgarsa.
- Deploy paytida Zakaz oluvchi / System Manager Order narxini (bir lahza ham) ko'rmay qolsa.
- Maydon yashirilgan, lekin xuddi shu summa API (masalan `umumiy_info`) orqali logistika roliga borsa.

## 2. Cheklovlar

- Server/Client Script yo'q — hammasi ilova kodida. Yangi UI matnlari `translations/ru.csv` va
  `zh.csv`'ga (doctype field description'lari ham) — `test_translations` buni tekshiradi.
- Deploy: `main`'ga push → GitHub Actions avtomatik deploy (`bench migrate`). Commit va push'ni
  foydalanuvchi o'zi qiladi; har bo'lim (7-bo'limdagi tartib) uchun alohida commit bloki beriladi.
- Prod'ga Claude faqat o'qiy oladi — saytdagi ruxsatlarni brauzerda to'g'rilash imkoni yo'q,
  shuning uchun ruxsatlar kod orqali (6.2) qo'yiladi.
- Prod ma'lumoti (2026-12-06, o'qib tekshirildi): 18 ta KZ Transit; `kunlik_ovqat_puli` 9 tasida
  (KZT-00001, 02, 05, 09, 11, 12, 13, 14, 15); `boshqa_harajatlar` hammasida bo'sh; KZT-00011, 13, 14, 15
  da `fakt_yetib_borgan` yo'q, lekin `tannarx_je` bor (2026-12-04 "yetib borganda" qoidasidan oldin
  yozilgan).

## 3. Yondashuv

Ko'rib chiqilganlar:
1. **Yangi doctype + permlevel + migratsiya patch'i (tanlangan)** — TZ'dagi yo'l. Ma'lumot serverda
   yopiladi, Frappe'ning o'z ruxsat tizimi ro'yxat/Report view/eksportni ham yopadi.
2. Pulni faqat JS'da yashirish (`toggle_display`) — rad etildi: ma'lumot baribir `frm.doc`, ro'yxat
   va API orqali brauzerga boradi.
3. KZ Transit'da qoldirib, faqat permlevel bilan yopish — rad etildi: TZ alohida xodim, alohida forma,
   alohida "Mening ishim" navbati va sotuvni ko'chirishni talab qiladi.

## 4. Logistika Settings

"Sug'urta va to'lov" ostida yangi blok **"KZ reys"** (maket 05):

| fieldname | turi | label |
|---|---|---|
| `kz_sugurta_summasi` | Currency (options `kz_sugurta_valyutasi`) | KZ sug'urta — bitta fura uchun |
| `kz_sugurta_valyutasi` | Link Currency | KZ sug'urta valyutasi |
| `kz_xarajat_xodimi` | Link User | KZ reys xarajatini kirituvchi |

Summa reysga yaratilganda **nusxa** bo'lib yoziladi; Settings'da summa o'zgarsa eski reyslar
o'zgarmaydi. `on_settings_update` → `resync_kz_transits` faqat `sugurta_kontragenti`/`kz_kontragenti`
almashganda ishlaydi (hozirgidek) va endi KRX'larni qayta sinxronlaydi.

## 5. KZ Reys Xarajati (yangi doctype)

- Modul `Erp For Logistics`, nomlash `KRX-.YYYY.-.#####`, har KZ Transit'ga bittadan
  (`kz_transit` unique). KZ Transit `after_insert`'da avtomatik yaratiladi; `kz_xarajat_xodimi`
  belgilangan bo'lsa unga assign (ToDo) qilinadi.
- Maydonlar va bo'limlar maketdagidek (03): **Reys** (`kz_transit`, `order`, `kz_truck`, `haydovchi`
  — `tannarx.kz_driver()`, `holati`, `fakt_yetib_borgan` — fetch_from/read-only) → **Haydovchi puli**
  (`valyuta`, `tolov_hisobi`, `haydovchi_summasi` — tahrirlanadi) → **Sug'urta** (`sugurta_summa`
  read-only, Settings'dan nusxa; `eski_ovqat_puli` read-only, `depends_on: eval:doc.eski_ovqat_puli`)
  → **Jami va hisob** (`jami`, `tannarx_je`, `sales_invoice` — read-only).
- Valyuta (**quruvchi qarori**): sug'urtaning o'z valyutasi bor — `sugurta_valyutasi` (read-only,
  `kz_sugurta_valyutasi`dan nusxa; eski reyslarda KZ Transit `valyuta`si). `valyuta` (tahrirlanadi)
  faqat haydovchi summasi va ovqat uchun. Xarajat qatorlari har biri o'z valyutasida yoziladi —
  haydovchi valyutasi o'zgarsa sug'urta summasi boshqa valyutada o'qilib qolmasin. `jami` — kompaniya
  valyutasida.
- Settings summasi bo'sh bo'lsa (**quruvchi qarori**): KRX saqlanganda `sugurta_summa` = 0, reys hali
  yetib bormagan va Settings'da summa bor bo'lsa — nusxa o'shanda olinadi. Settings to'ldirilganda
  yetib bormagan, sug'urtasi 0 KRX'lar shu qoida bilan to'ldiriladi. Yetib borgan reysning summasi
  hech qachon avtomatik o'zgarmaydi.
- Indikator: "Haydovchi summasi kiritilmagan" (orange) / "Kiritilgan" (blue) / "Yetib bordi" (green).
- Ruxsat: System Manager (hammasi), Buxgalter yordamchisi (read/write). Logistika rollariga yo'q.
  `kz_xarajat_xodimi`'ga rol berish — foydalanuvchi qarori, kodda rol yaratilmaydi.
- `sales_invoice` — KZ Transit'dagi `sales_invoice`'ning ko'zgusi (sotuv yaratilganda/bekor
  qilinganda ikkalasi birga yangilanadi).

**Tannarx**
- `tannarx.sync_kz_transit_costs` KRX hujjati ustida ishlaydi; manba (`manba_doctype`) = KRX.
  Qismlar: `haydovchi_summasi` → `kz_driver()`; `sugurta_summa` → `sugurta_kontragenti`;
  `eski_ovqat_puli` → `kz_kontragenti`. Kontragent topilmasa — hozirgidek to'lov hisobiga + ogohlantirish.
- Xarajat yuk yetib borganda (KZ Transit `fakt_yetib_borgan`) yoziladi. KZ Transit `on_update` →
  bog'langan KRX qayta sinxronlanadi; sana o'chirilsa xarajat qaytariladi. KRX saqlanganda ham sync.
- KZ Transit o'chirilsa — KRX ham o'chadi (uning xarajatlari bekor bo'ladi).

**Sotuv** (maket 04)
- KZ Transit'dagi "Create → Sotuv" olib tashlanadi; KRX formasiga ko'chadi, dialog mazmuni
  (tannarx, xarajatlar taqsimoti, eksport hujjati, qolayotgan foyda) o'zgarmaydi.
- Whitelisted `sotuv_malumoti` / `sotuv_yaratish` KRX modulida, KRX'ga `write` ruxsatini tekshiradi,
  ichida `tannarx.sale_preview / create_sale(kz_transit_doc, …)` — yetkazish (`Chiqim`) mantig'i
  `manba_doctype = 'KZ Transit'` bilan qanday bo'lsa shunday.
- `_cost_breakdown` (haydovchi summasini ajratish) KRX manba qatorlaridan o'qiydi.

## 6. Pulni yashirish

### 6.1 Permlevel (doctype JSON)

| Doctype | Maydonlar → pl1 | pl1 kimda |
|---|---|---|
| Order | `sec_narx`, `narxlar`, `valyuta` | System Manager (rw), Zakaz oluvchi (rw). **Buxgalter yordamchisi va Xitoy Ichki Logistikasi ham yo'q** (foydalanuvchi qarori) |
| Order Detail | `tab_xarajat`, `xarajat_html`, `sec_xarajat`, `valyuta`, `tannarx_je` | System Manager (rw), Xitoy Ichki Logistikasi (rw — summalarni o'zi kiritadi), Buxgalter yordamchisi (r) |
| Order Detail Fura (child) | `sec_xarajat`, `xitoy_fura_summasi`, `sugurta`, `konteyner_summasi`, `fura_pi`, `tannarx_je` (`sugurta_hujjat` pl0 da qoladi) | ota (Order Detail) ruxsatlari bo'yicha — yuqoridagi qator |
| KZ Transit | `yetkazish_je`, `sales_invoice` — `hidden` + pl1 | System Manager, Buxgalter yordamchisi |
| Logistic Documentation | mavjud pl1 (xarajatlar … tannarx_je) | Tashqi roldan pl1 olinadi; Tashqi'ning pl2 (ED, CMR, CO) qoladi. LD xarajatlarini endi **Buxgalter yordamchisi** kiritadi (pl0 read + pl1 rw) — taklif, foydalanuvchi e'tiroz bildirmadi |
| Xitoy Eksport Hujjati | pl2 da faqat pul: `summa`, `chek`, `valyuta`, `tolov_hisobi`, `sales_invoice`, `payment_entry`. `kim_tolaydi`, `tolovchi`, `rad_izohi` Ichki ko'radigan darajaga (pl0) o'tadi (**foydalanuvchi qarori**: Ichki faqat "Kim to'laydi?"ni tanlaydi — `set_payer` summani Settings'dan olib Sales Invoice'ni o'zi yaratadi; set_payer dialogi/javobida summa ko'rinmasligi tekshiriladi) | Ichki roldan pl2 olinadi; Ichki'ning pl3 qoladi |
| Peregruz | `sec_yuklash_xarajati`, `yuklash_xarajatlari`, `valyuta`, `tolov_hisobi`, `tannarx_je` | Xitoy Ichki Logistikasi (rw), System Manager, Buxgalter yordamchisi |

KZ Transit ruxsati: "Ichki logistika bo'limi" — pl0 faqat read (yangi qator).

### 6.2 Saytdagi Custom DocPerm (qaror: kod qo'shadi)

Prod'da Order uchun Custom DocPerm bor va unda pl1 qatori yo'q — JSON'dagi pl1 ruxsati e'tiborga
olinmaydi, deploy bilan narx hammaga yopilib qoladi. Shuning uchun mavjud `ruxsatlar.py`
(`after_migrate`'da ishlaydi, faqat o'z ro'yxatidagi (doctype, rol) qatorlarini boshqaradi)
permlevel'ni ham qo'llaydigan qilib kengaytiriladi va Order uchun **faqat yangi pl1 qatorlari**
qo'shiladi: System Manager (rw), Zakaz oluvchi (rw). Mavjud pl0 qatorlariga tegilmaydi.
Custom DocPerm'i bor boshqa doctype'lar (yangi ma'lumot bo'yicha faqat Ichki Deklaratsiya — unda
bu ishda o'zgartiriladigan pul maydoni yo'q) ham deploy'dan oldin tekshiriladi.

### 6.3 Server API'lar (permlevel bularni yopmaydi)

Pul qaytaradigan whitelisted funksiyalar foydalanuvchining tegishli doctype'dagi pl1 (o'qish)
huquqini tekshiradi; huquq bo'lmasa summalar javobga **kirmaydi** (blok umuman qaytmaydi):
- `order_detail.umumiy_info` → `order_detail_umumiy.info` (xarajatlar qismi, fura kartalaridagi summalar).
- `ish_stoli._xil()` — fura summasi va sug'urta ustunlari (foydalanuvchida Ichki/Tashqi rol bo'lsa ham
  — Order Detail pl1 huquqi hal qiladi).
- `ish_stoli._ilb()` — KPI "To'lov kutilmoqda" → "Buxgalteriyada" (faqat soni).
- `mini_app/serializers.py` va boshqa pul qaytaradigan API'lar — quruvchi `grep` bilan ro'yxatini
  tuzib, logistika rollari chaqira oladiganlarini shu qoidaga keltiradi.

## 7. KZ Transit — nima qoladi (maket 01, 02)

Asosiy (sana, order, kz_truck, haydovchi_ismi, holati, gps_offline, yolga_chiqqan_vaqt) → KZ sug'urta
hujjati (`sugurta_hujjat`, summasiz) → Kunlik slijeniya → Yakun (fakt_yetib_borgan, kliyent_oldi_hujjat)
→ Mijoz bilan suhbat.

Olib tashlanadi (JSON'dan): `valyuta`, `tolov_hisobi`, `sugurta_summa`, `oldindan_tolov`,
`boshqa_harajatlar`, `jami_boshqa`, `kunlik_ovqat_puli`, `tannarx_je`, `sec_sug`/`sec_boshqa`/`sec_ovqat`.
`KZ Other Expense` boshqa joyda ishlatilmasa — o'chiriladi. JS: "Sotuv", `open_sale_dialog`, tannarx
HTML olib tashlanadi. `SERVER_FIELDS`dan `tannarx_je` chiqadi. `order_ochirish`, `tozalash`,
`order_tarixi`, `boshqaruv`ga KRX qo'shiladi (kerak bo'lgan joyga).

Ichki logistika uchun: whitelisted `kz_transit.sugurta_hujjat_yuklash(name, file_url)` — rol
tekshiruvi (Ichki / Tashqi / System Manager), faqat `sugurta_hujjat` `db_set`, File shu hujjatga
biriktiriladi; formada Ichki rol uchun "Sug'urta hujjatini yuklash" tugmasi va "faqat o'qish" izohi.

## 8. Mening ishim (maket 06)

Yangi bo'lim `_kz_reys_xarajati()` — faqat `kz_xarajat_xodimi`'ga: KPI "Kiritilmagan" va jadval
(KRX, KZ fura, Order, Holat, Yo'lga chiqqan) — yo'lga chiqqan, `haydovchi_summasi` = 0 reyslar.
Qator bosilsa KRX ochiladi, kursor `haydovchi_summasi`da.

## 9. Migratsiya patch'i — `logistika.patches.v1_1.kz_reys_xarajati_ajratish` (post_model_sync)

Bitta deploy: JSON'dan olib tashlangan ustunlar bazada qoladi (Frappe ustun o'chirmaydi), patch ularni
to'g'ridan-to'g'ri SQL bilan o'qiydi.

1. `boshqa_harajatlar`da summali qator bo'lsa — patch to'xtaydi (xato).
2. Har KZ Transit uchun (KRX bo'lsa — o'tkazib yuboriladi, qayta ishga tushirish xavfsiz):
   KRX yaratiladi — `haydovchi_summasi = oldindan_tolov`, `eski_ovqat_puli = kunlik_ovqat_puli`,
   `sugurta_summa` eski qiymatdan (Settings'dan emas), `valyuta`, `tolov_hisobi` ko'chiriladi,
   `sales_invoice` ko'zgusi.
3. Tannarx (**quruvchi qarori**): JE'lar bekor qilinmaydi va qayta yozilmaydi — GL'ga umuman
   tegilmaydi. KZ Transit'ning `Kirim`/`Xarajat` `Tannarx Harakati` qatorlarining manbasi
   (`manba_doctype`/`manba_name`) KRX'ga o'tkaziladi, `tannarx_je` KRX'ga ko'chiriladi. Sabab: bekor
   qilish/teskari yozuv yopilgan davrlarga tushadi va haydovchi/sug'urta to'lovlari (Payment Entry)
   bog'lanishini buzadi. Keyingi sync KRX manbasidagi qatorlar bilan ishlaydi (farqni yozadi).
   Yetib borgan sanasi yo'q, lekin eski xarajati bor 4 ta reys (KZT-00011, 13, 14, 15) — shu yo'l bilan
   **shundayligicha** ko'chadi; keyingi saqlashda yangi qoida bo'yicha ishlaydi (hozirgi xatti-harakat).
   `Chiqim` qatorlari, `yetkazish_je`, `sales_invoice`'ga tegilmaydi.
4. Oxirida: har Order Detail bo'yicha `Tannarx Harakati` neti (turi bo'yicha) va GL hisob qoldiqlari
   patch'dan oldin = keyin; farq bo'lsa — rollback, xato log'ga, patch yiqiladi.
5. `KZ Other Expense` doctype'i o'chiriladi (agar ishlatilmasa).

## 10. Testlar

TZ 6-bo'limidagi hammasi: mavjud KZ Transit pul testlari (`test_qarz_kontragent`, `test_tannarx`,
`test_order_ochirish`) KRX'ga moslanadi; yangi: Settings summasi o'zgarsa eski reys o'zgarmaydi;
yetib borish → xarajat yoziladi, sana o'chirilsa qaytadi; Sotuv KRX'dan, SI bekor → yetkazish qaytadi;
Tashqi foydalanuvchi KZ Transit'da pl1 maydonlarini olmaydi va KRX'ni o'qiy olmaydi; Ichki
`sugurta_hujjat_yuklash` qila oladi, boshqa narsani o'zgartira olmaydi; XEH'da Ichki `summa`ni
ko'rmaydi. Qo'shimcha (shu dizayndan): Xitoy Ichki Logistikasi Order narxini ko'rmaydi, Order Detail
summasini ko'radi va yoza oladi; logistika roli `umumiy_info`'dan summa olmaydi; patch tannarx
tengligi (4 ta "sanasiz" reys holati bilan); `ruxsatlar.apply` Order pl1 qatorlarini qo'shadi va
mavjudlariga tegmaydi. Butun suite (84 modul) o'tishi shart (ma'lum eski `test_xarajat_guruhlari_patch`
dan tashqari).

## 11. Commit tartibi (har biri alohida, foydalanuvchi commit qiladi)

1. Logistika Settings "KZ reys" maydonlari.
2. KZ Reys Xarajati + tannarx/sotuv ko'chishi + patch + KZ Transit pul maydonlari olib tashlanishi
   (bir commit — alohida deploy qilinsa tizim yarim holatda qoladi).
3. KZ Transit: Ichki uchun sug'urta hujjati yuklash.
4. Permlevel'lar (Order, OD, ODF, LD, XEH, Peregruz) + `ruxsatlar.py` + API tekshiruvlari.
5. Mening ishim: KZ reys xarajatlari bo'limi, "Buxgalteriyada" KPI.

## 12. Quruvchiga qoldirilgan

Bo'lim ichidagi maydon joylashuvi (maketga qarab), indikator ranglari, assign matni, test
yordamchilari, KRX list view ustunlari, `order_tarixi`/`boshqaruv`da KRX qanday ko'rinishi.
