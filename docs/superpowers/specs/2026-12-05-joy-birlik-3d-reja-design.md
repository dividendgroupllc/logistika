# Asosiy birlik — "joy" (qadoq); 3D yuklash sxemasi KZ Ortish Rejasi'da

2026-12-05

## Nega

2026-12-05: Bagdan-1 KZ furaga ortilmadi ("Bu KZ furaga qo'yilgan mijozlarning omborda yuki
yo'q"). Sabab — pekin listda dona (quantity) 0, faqat karobka soni bor edi; omborga qabul 0 dona
bilan tasdiqlandi, ledgerga kirim yozilmadi, reja/ortish/3D hammasi jim 0 ko'rdi. Prod'da yana
17 ta pekin list (Bagdan-1, Mr.Arash-1, Akbar/Speed way-3) xuddi shunday.

Omborchi omborda amalda **joyni** (karobka, pallet, qop — qadoqni) sanaydi, donani emas; 3D ham
qutilar bilan ishlaydi. Shuning uchun butun ombor zanjiri joyga o'tadi, dona faqat hujjat uchun.

Ikkinchi muammo: 3D sxema faqat ortib bo'lingandan keyin (KZ Truck Loading / Peregruz) va faqat
sarlavhada bitta Order bo'lsa ishlaydi — 2026-12-01 dan beri ko'p mijozli KZ furada umuman
ishlamaydi. Ofis furani ortishdan **oldin**, rejada ko'rishi kerak.

## Maqsadlar

1. Pekin list'dan ortishgacha hamma miqdor **joyda**: pekin list → omborga qabul → ombor qoldig'i
   → KZ Ortish Rejasi → KZ Truck Loading / Peregruz → 3D.
2. Dona — hujjatlar uchun hosila: `joy × (pekin listdagi dona ÷ joy)`.
3. Hech qachon jim 0 bo'lmasin: joy noma'lum/0 bo'lsa — saqlash/tasdiqlashda ko'rinadigan xato.
4. 3D sxema KZ Ortish Rejasi'da, ko'p mijozli furada ham; omborchi KZ Truck Loading'da rejaning
   tayyor sxemasini ko'radi.
5. Eski ma'lumot avtomatik joyga o'tkaziladi; 0-donali qabullarga fakt = pekin listdagi joy.

## Maqsad emas

- Ochilgan yarim karobka (karobkadan bir necha dona olish) — ko'rsatilmaydi.
- Tushirish tartibi (mijozlar bo'yicha zonalab joylash) — foydalanuvchi: ko'p mijozli fura odatda
  bitta joyga boradi. Kerak bo'lsa keyin.
- LD / bojxona shablonlarini qayta loyihalash — faqat Peregruz PDF'ga joy ustuni qo'shiladi.
- Umumiy tizim tekshiruvi (foydalanuvchi so'rovining 3-qismi) — alohida ish.

## Anti-maqsadlar (shunday bo'lsa — muvaffaqiyatsiz)

- Ledgerda bir xil kalit (ombor, Order Detail, mahsulot, fura, pekin list) uchun dona va joy
  aralash yozuvlar.
- Pekin list qatori joysiz saqlanib, keyin qabul/reja/3D jim 0 ko'rsatishi.
- Tannarx (xarajat taqsimoti) proporsiyalari surat va maxraj har xil birlikda bo'lib qolishi.

## Yondashuvlar

1. **Mavjud miqdor maydonlari ma'nosini joyga o'zgartirish, dona — hosila ustun** (tanlandi).
   Har maydon bitta ma'noga ega; sxema o'zgarishi kam. Narxi — bir martalik katta patch (ledger
   va tasdiqlangan hujjatlarning qatorlari birga o'tkaziladi).
2. Har joyda joy va dona uchun ikkita parallel maydon. Tarix tegilmaydi, lekin ikki son
   bir-biridan ajralib qolishi va har funksiya ikki marta saqlanishi xavfi — rad etildi.
3. Dona asosiy qoladi, dona bo'lmasa karobka soni dona deb olinadi (hozirgi `pekin_list_import`
   yamog'i). Foydalanuvchi rad etdi: omborchi donani sanamaydi, bitta karobkada ko'p dona bo'lsa
   xato.

## Qarorlar

### Pekin list (Internal Logistics Item)

- `total_boxes` — **"Joy soni"** (asosiy). Label o'zgaradi. Yangi saqlanayotgan / o'zgargan
  qatorda `total_boxes > 0` majburiy (aniq qator raqami bilan xato).
- Yangi maydon `qadoq_turi` (Select): `Karobka`, `Pallet`, `Qop`, `Dona`. Default `Karobka`.
  Har qatorda alohida (bitta pekin listda aralash bo'lishi mumkin).
- `quantity` — **"Dona (hujjat uchun)"**, ixtiyoriy.
- Qadoqlanmagan yuk: joy = dona, `qadoq_turi = Dona`.
- `pekin_list_import.py:163` dagi teskari yamoq (`quantity = total_boxes`) olib tashlanadi; o'rniga:
  `total_boxes` bo'lmasa va `quantity` bo'lsa → `total_boxes = quantity`, `qadoq_turi = Dona`.
- Kimi prompti (matn va skan): `total_boxes` — har qatordagi tashqi qadoqlar soni (CTNS / PKGS /
  PLTS / BAGS / 箱 / 件 / 托); `qadoq_turi` — shu qadoq turi (CTN→Karobka, PLT/托→Pallet,
  BAG/袋→Qop, faqat PCS bo'lsa→Dona). Skan promptidagi "pallet soni emas" jumlasi o'zgaradi:
  qator pallet bilan sanalgan bo'lsa — pallet.
- Birlashtirilgan katak (bir nechta mahsulotga bitta "8 karobka"): mavjud `_split` taqsimoti
  qoladi, joy kasr bo'lishi mumkin (masalan 1,6). Float qoladi, 2 xona bilan ko'rsatiladi. Bu
  ma'lum cheklov.
- Pekin list dialoglarida (`order_detail.js` bitta zavod va mix) "Qadoq turi" ustuni ko'rinadi va
  tahrirlanadi.

### Omborga qabul (Warehouse Intake)

- `quantity` → **"Reja joy"** (pekin `total_boxes` dan), `fakt_qty` → **"Fakt joy"**, `farq` —
  joyda. Alohida `total_boxes` ustuni yashiriladi (endi `quantity` bilan bir xil).
- `pull_for_warehouse_intake`: `quantity = fakt_qty = row.total_boxes`.
- Proratsiya (`_prorate_kub_tonna`) maxraji — reja joy.
- Tasdiqlash (submit) bloklanadi:
  - qatorda reja joy 0 bo'lsa va fakt 0 bo'lsa (qator raqamlari ro'yxati bilan: "pekin listda
    joy yo'q — fakt joyni kiriting");
  - barcha qatorlarda fakt 0 bo'lsa.

### Ledger va keyingi hujjatlar

- `Ombor Harakati.miqdor` — joy.
- KZ Load Item: `quantity`, `ombor_fakt`, `fakt_ortilgan`, `reja` — joy.
- Peregruz Item: `quantity` (= pekin joy), `mavjud`, `fakt_transload` — joy.
  `peregruz._available_by_part`: pekin `sum(total_boxes)` − qabul `sum(fakt_qty)` − boshqa
  Peregruz `sum(fakt_transload)`.
- KZ Ortish Rejasi Item: `mavjud`, `reja_miqdor` — joy; pekin manbali qator `p.total_boxes` dan.
- Hamma proratsiyalar (ombor_tarozi, tannarx `peregruz_measures`, omborchi `birlik_tonna`,
  peregruz.js / kz_ortish_rejasi.js / warehouse_intake.js) surat va maxraj ikkalasi joy — formula
  o'zgarmaydi, faqat maxraj manbasi (pekin `quantity` → `total_boxes`).
- Xato matnlari va label'lar: "dona" → "joy" (`validate_no_overissue` ikkala joyda, Ombor holati
  dashboard plitkalari, Ombor Balance / Ombor Holati hisobotlari, omborchi mobil, mini app
  "kam" ko'rsatkichi).

### Dona — hujjatlar uchun hosila

- Yagona yordamchi: `dona_per_joy(ichki_deklaratsiya, part_name)` =
  `sum(quantity) / sum(total_boxes)` shu pekin list + mahsulot qatorlari bo'yicha. Pekin list
  bo'lmagan eski qator — `(order_detail, china_truck)` ning birinchi pekin listi
  (`peregruz_pdf._first_decl` kabi). Dona noma'lum (pekin listda dona 0) → `None`.
- KZ Load Item va Peregruz Item'ga yangi `dona` (Float, read only) — validate'da
  `fakt × dona_per_joy`, noma'lum bo'lsa bo'sh.
- Peregruz PDF (`peregruz_pdf.loaded_rows`, LD dialogi): "Мест" (joy) va "Кол-во, шт" (dona,
  noma'lum bo'lsa bo'sh) — ikkita ustun. `peregruz_malumot` JSON'ga `joy` kaliti qo'shiladi;
  eski saqlangan JSON (faqat `soni` = dona) shundayligicha o'qiladi.
- Pekin list jadvallari (LD form_info, mini app packing, yuk kuzatuvi) pekin listdan to'g'ridan
  ko'rsatadi — o'zgarmaydi.

### 3D — KZ Ortish Rejasi'da

- KZ Ortish Rejasi formasida **"3D sxema"** tugmasi (saqlangan hujjat, qoralama ham, tasdiqlangan
  ham) → `load-optimizer` sahifasi `kz_ortish_rejasi` bilan.
- Backend `load_optimizer.get_load_plan_for_reja(name)`:
  - Qutilar — har qatorning `reja_miqdor` joyi to'g'ridan-to'g'ri (dona→karobka nisbati yo'q).
    Kasr joy butunga yaxlitlanadi; 1 dan kichik qoldiq "skipped" ga sabab bilan.
  - O'lcham va bitta joy og'irligi — qatorning o'z pekin list qatori(lari)dan
    (ichki_deklaratsiya + part_name; bir nechta bo'lsa joyi ko'pi), og'irlik = `vazn_kg / joy`.
    O'lcham yo'q — "skipped: o'lcham yo'q".
  - Fura turi — rejaning `truck_dispatch` Truck Type'i (Order talab qilinmaydi).
  - Rang — **mijoz (Order) bo'yicha**, legend mijozlar; mahsulot nomi ro'yxat/tooltip'da.
  - Joylash — eng zich (hozirgi py3dbp, bigger_first). Tushirish tartibi yo'q.
- Natija rejada keshlanadi (`yuklash_sxemasi`, `yuklash_sxemasi_sanasi` + qatorlar imzosi).
  Qatorlar o'zgarsa — sahifada "Reja o'zgardi — qayta hisoblang" ogohlantirishi.
- **"Sig'maganini rejadan olib tashlash"** (faqat qoralamada): har qator `reja_miqdor` idan shu
  qatorning sig'magan qutilar soni ayiriladi, tonna/kub/to'lish qayta hisoblanadi.
- Formada to'lish tonna/kub foizlari yonida 3D'dagi "Hajm ishlatilgan" ham ko'rsatiladi
  (keshdan).

### 3D — KZ Truck Loading va Peregruz'da

- KZ Truck Loading'da `ortish_rejasi` bo'lsa — tugma rejaning keshlangan sxemasini ochadi
  (o'qish uchun, omborchiga "shunday ort" ko'rsatmasi). Kesh yo'q bo'lsa — reja bo'yicha hisoblab
  keshlaydi.
- Reja bo'lmasa (va Peregruz'da) — hozirgidek fakt bo'yicha, lekin:
  - fakt joyi to'g'ridan-to'g'ri quti soni (`_expand_kz_rows` dagi `quantity/total_boxes`
    nisbati olib tashlanadi — aks holda ikki marta bo'linadi);
  - Order talab qilinmaydi: fura turi shu KZ furaning istalgan Truck Dispatch'idan
    (eng so'nggi, Truck Type'i bor).

### Eski ma'lumotni o'tkazish (patch `logistika.patches.v1_1.joy_birlik`)

Tartib muhim — bitta patchda, idempotent (qayta ishlasa ikki marta o'tkazmaydi; masalan
o'tkazilgan qatorlarni belgilash yoki `qadoq_turi` bo'shligini "hali o'tkazilmagan" belgisi
sifatida ishlatish):

1. **Pekin qatorlari:** `total_boxes = 0` va `quantity > 0` → `total_boxes = quantity`,
   `qadoq_turi = Dona`; qolganlari → `qadoq_turi = Karobka`. Ikkalasi 0 bo'lgan qator — tegilmaydi,
   patch oxirida ro'yxati log'ga.
2. Nisbat `r(ichki_deklaratsiya, part_name) = sum(total_boxes) / sum(quantity)` — **1-qadamdan
   keyin** hisoblanadi (Dona deb belgilangan qatorlarda r = 1). Pekin listsiz eski qator —
   birinchi pekin list fallback. `sum(quantity) = 0` bo'lsa r aniqlanmagan.
3. **Warehouse Intake Item** (hamma docstatus): qatorlar pekin qatorlaridan 1:1 tortilgan —
   `(ichki_deklaratsiya, part_name, takrorlanish tartibi)` bo'yicha mos pekin qatorining joyi →
   `quantity`. `fakt_qty`:
   - eski `quantity = 0` va `fakt_qty = 0` (0-donali pekin list) → **fakt = joy** (foydalanuvchi
     qarori: avtomatik);
   - eski `quantity = 0`, lekin omborchi `fakt_qty > 0` kiritgan → fakt **o'zgarmaydi**, joy deb
     olinadi (omborchi sanagan narsa — joy; *bizning qaror*);
   - aks holda `fakt_qty ×` **mos pekin qatorining o'z** `total_boxes / quantity` nisbati
     (3 xona; *bizning qaror* — o'rtacha r bir mahsulot turli qadoqda bo'lsa soxta kamomad
     ko'rsatadi). Mos qator topilmasa — o'rtacha `r`.
   `farq` va `holati` qayta hisoblanadi.
4. **KZ Load Item, Peregruz Item, KZ Ortish Rejasi Item** — barcha miqdor maydonlari `× r`
   (Peregruz Item `quantity` = pekin joy). Yangi `dona` ustuni to'ldiriladi.
5. **Ledger qayta quriladi:** har bir tasdiqlangan Warehouse Intake va KZ Truck Loading uchun
   mavjud `sync_*_ledger` qayta chaqiriladi (o'tkazilgan qatorlardan; overissue tekshiruvisiz).
   0-donali qabullar endi kirim, kub va tonna yozadi.
6. 0-donali qabullar Order Detail'lari uchun `advance_warehouse_intake_status` (faqat oldinga
   siljitadi).
6a. **Yetishmagan buxgalteriya** (foydalanuvchi qarori, A): 0-donali (endi kirim yozilgan) har
   bir tasdiqlangan qabul uchun `tannarx.on_warehouse_intake_submit` bilan bir xil natija —
   fura Purchase Invoice'lari (`create_fura_purchase_invoices`, qatorda tasdiqlangan `fura_pi`
   bo'lsa o'tkazib yuboriladi) va tushirish xarajatlarini taqsimlash (`sync_ombor_costs`).
   Keyin ta'sirlangan Order Detail'lar uchun `tannarx.resync_order_details`.
   - Sana — asl qabul `sana`si; shu sana yopiq davrga tushsa (Accounting Period yopiq yoki
     Company/Accounts Settings'dagi muzlatish sanasidan oldin) — bugungi sana.
   - Idempotent: qayta ishlasa ikkinchi PI/JE yaratilmaydi (mavjud `fura_pi` /
     manba bo'yicha JE tekshiruvi).
   - Prod'da kutilgan natija: Bagdan-1 — J5418, AQ3060, E47656 uchun 3 ta PI (har biri 23 500
     dan ulush). Mr.Arash-1 — fura puli 0, PI yo'q. Akbar/Speed way-3 — PI allaqachon bor.
   - Patch log'iga yaratilgan PI/JE nomlari.
7. Patch oxirida — o'tkazilgan hujjatlar soni, tegilmagan qatorlar ro'yxati va 0-donali
   Order'larni o'z ichiga olgan tasdiqlangan KZ Ortish Rejasi'lar ro'yxati (Error Log emas,
   `print` / log). Rejalar avtomatik qayta yaratilmaydi — ofis kerak bo'lsa Cancel → Amend
   qiladi (*bizning qaror*; prod'da Bagdan-1 KZ furasi uchun reja yo'q).

*Bizning qaror:* 2026-12-02 dan beri import `quantity = total_boxes` qilgan qatorlar
(dona = joy) tegilmaydi — ularni haqiqiy "1 karobkada 1 dona" qatorlardan ajratib bo'lmaydi;
hujjatdagi dona import paytida xodim ko'rgan va saqlagan qiymat.

Patchdan keyin Bagdan-1 KZ Truck Loading'da tortiladi. Omborchi haqiqatda kam kelgan joyni
o'zi tuzatadi (Cancel → Amend).

### Tarjimalar

Har yangi/o'zgargan UI matni — `ru.csv` va `zh.csv` qatori (test majburlaydi).

## Builder'ga qoldirilganlar

- Patchda pekin va qabul qatorlarini moslashtirishning aniq kodi; idempotentlik belgisi.
- 3D sahifasining manba tanlash/kesh ko'rsatish UI tafsilotlari (mavjud sahifa uslubida).
- py3dbp tezligi: ~1000 joyli furada natija ~30 s ichida chiqishi kerak; chiqmasa — bir xil
  o'lchamli qutilarni guruhlash yoki fon job (realtime bilan) — builder o'lchab tanlaydi.
- Test fayllaridagi (~30) fiksturalarni yangi ma'noga moslash.
