# Omborchi: telefon interfeysi, tarozi va rasmlar, Face ID + selfi + GPS bilan kirish

Sana: 2026-11-29. Holat: tasdiqlash kutilmoqda.

## Nima uchun

- Omborchi ishni telefondan qiladi. Hozirgi ERP formalari (Warehouse Intake, KZ Truck Loading)
  telefonda noqulay, ularda tarozi va rasm uchun joy yo'q.
- Har bir tushirish va ortish **isbot** bilan bo'lsin: fura kirgandagi va chiqqandagi tarozi
  vazni, har bosqich rasmlari.
- Omborchi akkauntiga **faqat omborchining o'zi** kirsin (login/parolni boshqaga berib bo'lmasin)
  va har kirishda **qayerdan kirgani** yozib qolsin.

## Maqsadlar

1. Omborchi uchun telefonga mo'ljallangan sahifa: katta tugmalar, qadam-baqadam.
2. Yuk tushirish (Xitoy fura): fura tanlash → kirish rasmi + kirish vazni (t) → yuk kelgan holati
   rasmlari → fakt sonlar → tushirilgan holati rasmlari → tasdiqlash.
3. KZ furaga ortish: Order + KZ fura tanlash → bo'sh fura tarozisi (vazn + rasm) → ortish
   jarayoni rasmlari → fakt ortilgan → chiqish tarozisi (vazn + rasm) → tasdiqlash.
   Ortilgan yuk vazni = chiqish vazni − bo'sh vazn (avtomatik), hisobdagi tonna bilan farqi ko'rinadi.
4. Omborchi kirishi: parol → GPS (majburiy, faqat yoziladi) → selfi (majburiy) → Face ID (passkey).
   Kirishlar jurnali: kim, qachon, koordinata, aniqlik, selfi, qurilma, natija.

## Maqsad emas

- GPS bo'yicha kirishni to'sish (ombordan uzoqda bo'lsa ham kiradi — faqat yoziladi).
- Yuzni rasm bilan solishtirish (Face ID — telefonning o'z egasini tasdiqlashi).
- Oflayn ishlash, alohida mobil ilova (App Store).
- Xitoy furani chiqishda tortish (so'ralmagan; kerak bo'lsa keyin qo'shiladi).

## Anti-maqsad

- Omborchi kira olmay ish to'xtab qolishi. Shuning uchun: admin (System Manager) passkey'ni
  o'chirib qayta bog'latadi; himoya Logistika Settings'dagi belgi bilan yoqiladi.
- Eski hujjatlar va boshqa yo'llar (desk formasi, testlar) buzilmasin.

## Yondashuvlar (kirish uchun)

- **A) Passkey (Face ID / barmoq izi) — tanlandi.** Akkaunt bog'langan telefonga qulflanadi;
  parolni bilgan boshqa odam boshqa telefondan kira olmaydi.
- B) Faqat qurilmani bog'lash — biometrikasiz, telefon berilsa o'tib ketadi.
- C) Selfi — oldini olmaydi, iz qoldiradi. **A bilan birga qo'shildi.**

## Qarorlar

### 1. Omborchi kirishi

- Kimga: `Omborchi` roli bor, `System Manager` roli yo'q foydalanuvchilar; faqat Logistika
  Settings → "Omborchi kirish himoyasi" yoqilgan bo'lsa.
- Parol bilan kirgandan keyin sessiya "tasdiqlanmagan" bo'ladi (`on_session_creation`). Tasdiqlanmagan
  sessiyada `before_request` faqat tasdiqlash sahifasi (`/ombor-kirish`), uning metodlari, statik
  fayllar va chiqishga ruxsat beradi; qolgani `/ombor-kirish`ga yo'naltiriladi / rad etiladi.
- `/ombor-kirish` sahifasi: 1) joylashuv (`navigator.geolocation`, yuqori aniqlik) — bermasa davom
  etmaydi; 2) selfi (old kamera) — majburiy; 3) Face ID: passkey yo'q bo'lsa "Telefonni bog'lash"
  (birinchi marta yoki admin o'chirgandan keyin), bo'lsa tasdiqlash. Muvaffaqiyat → sessiya
  tasdiqlandi → `/app/omborchi`.
- Passkey (WebAuthn) — yangi kutubxonasiz: ro'yxatda `attestation: "none"`, ochiq kalit
  brauzerning `getPublicKey()` (SPKI) dan; tasdiqlashda `cryptography` bilan ES256/RS256 imzo,
  challenge, origin, rpId xeshi, UP/UV bayroqlari, sign_count tekshiriladi.
- Yangi doctype'lar: **Omborchi Passkey** (user, credential_id, public_key, sign_count, qurilma,
  yaratilgan) — admin o'chirsa qayta bog'lanadi; **Omborchi Kirish** (user, vaqt, lat, lng,
  aniqlik, selfi — yopiq fayl, qurilma/user-agent, IP, natija: muvaffaqiyatli / rad etildi + sabab).
  Admin uchun ro'yxat va xaritada ko'rish.

### 2. Omborchi sahifasi (`/app/omborchi`, desk sahifa, telefon uchun)

- Bosh ekran: "📥 Yuk tushirish", "🚛 KZ furaga ortish" va davom etayotgan (qoralama) hujjatlar.
- Har qadam darhol saqlanadi (qoralama) — qo'ng'iroq yoki internet uzilsa davom ettiriladi.
- Tushirish: fura tanlash (yo'ldagi Xitoy furalar, mavjud `china_plates_on_road`) → qoralama
  Warehouse Intake, yuklar pekin list'dan tortiladi (mavjud `pull_for_warehouse_intake`).
- Ortish: Order + KZ fura (Truck Dispatch) → qoralama KZ Truck Loading, yuklar tortiladi
  (mavjud `pull_for_kz_loading`), "Hammasini ortish".
- Rasm: kamera (`capture`), brauzerda ~1600px JPEG'ga kichraytiriladi, yopiq fayl.
- Tasdiqlash — mavjud submit (tannarx, ledger, xabarlar avvalgidek).

### 3. Ma'lumotlar

- **Ombor Rasm** (child): rasm (Attach Image), bosqich (Kirish / Yuk kelgan / Tushirilgan /
  Bo'sh tarozi / Ortish / Chiqish tarozi), vaqt, lat, lng.
- Warehouse Intake: `kirish_vazni` (t), `rasmlar` (Ombor Rasm).
- KZ Truck Loading: `bosh_vazn` (t), `chiqish_vazn` (t), `tarozi_yuk_vazni` (= chiqish − bo'sh,
  faqat o'qish), `rasmlar` (Ombor Rasm).
- Formalarda "Tarozi va rasmlar" bo'limi — rahbarlar ko'radi.

## Mening qarorlarim (tekshiring)

- Tarozi va rasmlar **submit'da majburiy** — faqat Logistika Settings → "Ombor: tarozi va rasmlar
  majburiy" yoqilganda (eski hujjatlar va desk orqali kiritish buzilmasin).
  Majburiylari: tushirishda kirish vazni + kirish rasmi; ortishda bo'sh vazn + chiqish vazni +
  ikkala tarozi rasmi.
- Tarozi bo'yicha vazn va hisobdagi tonna farqi 10% dan oshsa — ogohlantirish (to'xtatmaydi).
- Selfi va kirish jurnali faqat System Manager'ga ko'rinadi.
- Passkey bitta foydalanuvchiga bitta telefon (yangisini bog'lash uchun admin eskisini o'chiradi).

## Builder'ga qoldirilgan

- Sahifa ko'rinishi tafsilotlari, qadamlar ichidagi matnlar, xatolik xabarlari (uz/ru/zh tarjima bilan).
