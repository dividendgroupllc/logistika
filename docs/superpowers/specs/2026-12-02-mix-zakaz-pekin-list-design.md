# Mix zakaz: bitta Loading List — ko'p zavod; qator darajasida pekin list izi

Sana: 2026-12-02. Tasdiqlangan yo'l: **A**.

## Nima uchun
Mix Xitoy furasi (masalan 宁D92627) bitta Loading List bilan keladi: bitta Order yuki, lekin
o'nlab Xitoy zavodi (supplier). Ombor shu list qatorlari bo'yicha qabul qiladi, KZ ortish
rejasida ba'zi qatorlar ortilmaydi (rasmda qizil qator), ortilgandan keyin LD (invoice, CMR, ED)
va Xitoy eksport hujjati **faqat ortilgan zavodlar** uchun, har zavodga alohida qilinadi.

## Maqsad
1. Order'da **"Mix zakaz"** belgisi.
2. Mix bo'lsa, Order Detail'dagi "📦 Pekin list yuklash" oynasi: fayl Kimi'da o'qiladi, har qator
   yonida Order zavodlari ro'yxati (Select) va pekin list raqami; tizim qatorlarni (zavod, raqam)
   bo'yicha alohida pekin listlarga (Ichki Deklaratsiya) bo'lib saqlaydi. Kimi "supplier"
   ustunini ham o'qiydi (ko'rsatma sifatida) — bir xil supplier'li qatorlarga zavod birdan qo'yiladi.
3. Har yuk qatori o'z pekin listini (Ichki Deklaratsiya) ombor qabuli → ombor harakati → ortish
   rejasi → KZ ortish / Peregruz bo'ylab olib yuradi (`ichki_deklaratsiya` maydoni).
4. LD va Xitoy eksport hujjati: KZ furaga **haqiqatan ortilgan** qatorlari bor pekin listlar.
   Eski qatorlar (izsiz) uchun — avvalgi xatti-harakat (Order Detail + Xitoy fura bo'yicha).
5. Patch: mavjud qatorlarga iz qo'yiladi (fura+Order Detail'da bitta pekin list bo'lsa, yoki
   mahsulot nomi bitta pekin listda bo'lsa).

## Maqsad emas
- Mix bo'lmagan Order oynasi o'zgarmaydi (bitta zavod tanlanadi).
- Peregruz mavjud miqdor hisobi (Order Detail + mahsulot bo'yicha) o'zgarmaydi — iz faqat qatorga
  yoziladi.
- CO — zavodga bitta (avvalgidek).

## Qarorlar (builder uchun)
- Maydon nomi hamma jadvalda `ichki_deklaratsiya` (Link → Ichki Deklaratsiya, yorlig'i
  "Pekin list", read_only).
- Ombor qoldig'i (ombor, Order Detail, mahsulot, Xitoy fura, **pekin list**) bo'yicha; ortiqcha
  chiqim tekshiruvi ham shu kalit bilan.
- Mix oynada raqam ixtiyoriy; bo'sh raqam ham alohida guruh.
