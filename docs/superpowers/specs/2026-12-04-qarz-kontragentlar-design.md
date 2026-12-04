# Xarajatlar — kontragentga qarz (nachisleniya), to'lovchi xodimlar — Logistika Settings'dan

2026-12-04

## Maqsad

Xarajat yozilganda pul hisobidan "to'landi" deb emas, kontragentga **qarz** bo'lib yozilsin
(biz qarzdormiz). Kim kontragent, kim to'laydi, kim xarajat kiritadi — Logistika Settings'da.
To'lov keyin Kassa orqali (Supplier'ga Payment Entry — hozir ishlaydi).

## Qarorlar (foydalanuvchi bilan kelishilgan)

| Xarajat | Kimga qarz | Qachon |
|---|---|---|
| Xitoy fura puli | Xitoy haydovchi (o'zgarmaydi, Purchase Invoice) | Omborga kelganda (o'zgarmaydi) |
| Xitoy sug'urtasi (fura qatori) | Settings: **sug'urta kompaniyasi** (Supplier) | Fura omborga kelganda (fakt_kelish_sanasi) |
| Konteyner (fura qatori) | Fura qatoridagi **konteyner Supplier** (ro'yxat Settings'dagi Supplier guruhi bilan cheklanadi) | Fura omborga kelganda |
| Tushirish / ortish | Settings kontragenti (bor) | O'zgarmaydi |
| LD (tashqi broker) | Settings: **tashqi broker Supplier** — LD'ga o'zi qo'yiladi (qo'lda o'zgartirsa bo'ladi) | O'zgarmaydi |
| KZ Transit: "Haydovchi bilan kelishilgan summa" (eski "Oldindan to'lov" maydoni) | KZ haydovchi (Truck Dispatch'dagi haydovchi Supplier) | **Yetib borganda** |
| KZ Transit: sug'urta | Settings: **sug'urta kompaniyasi** | Yetib borganda |
| KZ Transit: ovqat puli, boshqa xarajatlar | Settings: **KZ kontragenti** (Supplier) | Yetib borganda |
| Eksport hujjati sotuvi | Zavod yoki mijoz (bor); Settings: **daromad hisobi** (yangi), item/summa/valyuta (bor) | O'zgarmaydi |

- Eski yozuvlar **qayta yoziladi** (patch): fura sug'urtasi va KZ Transit xarajatlari — eski
  "to'lov hisobidan" JE teskari, yangi tartibda (kelgan bo'lsa — kontragentga qarz; kelmagan
  bo'lsa — kelganda yoziladi). Prod: 32 fura qatori, 7 KZ Transit (hammasi hali yo'lda).
- KZ Transit'dagi "To'lov hisobi" maydoni yashiriladi (endi ishlatilmaydi).

## To'lovchi va kirituvchi xodimlar (Settings, User)

- To'lovchilar: Xitoy haydovchilar (fura puli), sug'urta kompaniyasi, konteyner Supplier'lari, ombor xizmatlari
  (tushirish/ortish kontragentlari), tashqi broker, KZ (KZ haydovchilar + KZ kontragenti).
- Shu xodimning "Mening ishim"ida **"To'lanishi kerak"**: kontragent, qarz (GL bo'yicha,
  hisob valyutasida), "To'lash" tugmasi → yangi Kassa (Расход, Supplier, kontragent, summa)
  tayyor ochiladi. Kassa ruxsatlari o'zgarmaydi.
- Tushirish va ortish xarajatini kirituvchi xodim: "Mening ishim"da **"Xarajati kiritilmagan"**
  tushirish/ortish hujjatlari (submit qilingan, xarajat qatori yo'q, Settings'da narx yo'q
  bo'lsa). Ruxsat — avvalgidek rol bo'yicha.

## Texnik

- `Tannarx Harakati`ga `kontragent` (Link Supplier) — qator kaliti (`_line_key`) kontragentni
  ham o'z ichiga oladi; JE kredit qatorida party shu qatordan (hujjat darajasidagi `party`
  o'rniga). Bitta hujjatda har xil kontragentlar (KZ: haydovchi, sug'urta, KZ kontragenti)
  shunday ajraladi. Patch: mavjud LD yozuvlariga `kontragent` = LD.kontragent.
- Qarz hisobi: Supplier'ning kreditor hisobi — ERPNext `get_party_account` (`tannarx.supplier_account`).
- Kontragent almashsa (Settings yoki LD) — qarz eski kontragentdan yangisiga o'tkaziladi
  (`_swap_counterparties`), xarajat aktiv/COGS'da joyida qoladi.
- Sana: birinchi yozuv — kelgan / yetib borgan sana; keyingi tuzatishlar — bugungi sana.
- Sotuv ulushi qabul qilingan (kelgan) tonnadan: har sotuv o'z furasi xarajatini oladi.
- Order Detail'li logistika xizmati Sales Invoice'i faqat KZ Transit "Sotuv" orqali submit
  qilinadi (bekor qilinganini Amend qilib bo'lmaydi).
- Settings sozlanmagan bo'lsa — pastdagi "Kontragent tanlanmagan bo'lsa" bo'limi.

## Tashqarida

- Kassa'da cheklov (faqat to'lovchi to'lay oladi) — yo'q (foydalanuvchi "navbat + Kassa"ni
  tanladi).

## Kontragent tanlanmagan bo'lsa

Hujjat to'xtamaydi (omborchi qabulni yakunlay olsin): xarajat eski tartibda to'lov hisobiga
("Xarajatlar to'lanadigan hisob") yoziladi va ogohlantirish chiqadi. Settings'da sug'urta / KZ
kontragenti keyin tanlanganda — saqlashda hamma fura qatorlari va KZ Transit'lar qayta yoziladi
(qarz kontragentga o'tadi). Fura qatorida konteyner Supplier'i keyin tanlansa — Order Detail
saqlanganda qayta yoziladi.
