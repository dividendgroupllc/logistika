# LD: ED/CMR zavod qatorlarida (paketdek), CO'siz, broker faqat "Tayyor" + summa — dizayn

Sana: 2026-12-09. Foydalanuvchi A variantini tanladi.

## Maqsad
Logistic Documentation (qatorli) jarayonini soddalashtirish:
peregruz danniy (ulangan kontakt orqali mijozga) → mijoz invoice'i → ED va CMR (zavod qatorlarida,
belgilanganlarga birdan) → tashqi broker: fayl yuklamaydi, "Tayyor" bosadi, Akt peregruz / TIR karnet
tanlaydi va summa yozadi → summa tannarxga (Settings'dagi tashqi broker kontragentiga qarz, JE).

## Nima o'zgaradi
1. **ED har zavod qatorida.** "LD CO Zavod" qatoriga `ed` (Attach) qo'shiladi. Qatorlar jadvalida
   ptichka ustuni; tepada "Belgilanganlarga: 📄 ED yuklash · 📄 CMR yuklash" — bitta fayl (zip ham —
   fayl sifatida biriktiriladi) belgilangan qatorlarga. Har qatorda ED/CMR yonida "Almashtirish" va
   "✕ O'chirish" — "ED va CMR tayyor" bosilgunga qadar. Shart: qatorda mijoz invoice'i bo'lishi kerak
   (hozirgi CMR qoidasi kabi). Order'da "ED'ni mijoz qiladi" bo'lsa ED ustuni ko'rinmaydi va talab
   qilinmaydi.
2. **"ED va CMR tayyor"** — hamma faol qatorda CMR (va ED biz qilsak — ED) bo'lishi kerak.
   Sarlavhadagi eski bitta `ed` maydoni eski (qatorsiz) hujjatlar uchun qoladi.
3. **CO olib tashlanadi** (UI va jarayondan): LD formasi (CO maydonlari, CO ustuni, "CO tayyor"),
   Settings'dagi "CO xodimi", Order'dagi "CO'ni biz qilamiz", Ish stoli "CO — mening navbatim",
   Boshqaruv va Yuklar kuzatuvidagi CO, xabarlardagi "CO". Bazadagi ustunlar yashiriladi (eski
   ma'lumot o'chmaydi). Pipeline holati nomi "Документация ED CO для клиента" o'zgarmaydi (bazadagi
   qiymat, tarix va mijoz ilovasi unga bog'langan).
4. **Peregruz danniy** — hozirgidek: qatorda "Jo'natish" mijozning ulangan kontaktlariga (Telegram)
   yuboradi; o'zgarish yo'q, faqat CO'siz ketma-ketlik.
5. **Tashqi broker** tranzit hujjatini yuklamaydi. Ko'rish huquqi hozirgidek: invoice va CMR ochiq,
   ED (qatordagi ham) va peregruz brokerga YOPIQ (foydalanuvchi qarori, 2026-12-09). "Tayyor" oynasi: Hujjat turi (Акт перегруза / Тир карнет) + Summa (LD valyutasida,
   bo'sh bo'lsa kompaniya valyutasi). Bosilganda: LD "Yakunlandi", `tr_hujjat_turi` yoziladi,
   "Dokument xarajatlari"ga qator qo'shiladi (xizmat hisobi — Settings'da tur bo'yicha, summa, izoh =
   tur), kontragent bo'sh bo'lsa Settings'dagi "Tashqi broker (Supplier)", va tannarx JE darhol
   yoziladi (`tannarx.sync_ld_costs`).
6. **Settings**: "Akt peregruz xizmati (hisob)" va "TIR karnet xizmati (hisob)" — "dokument" guruhidagi
   Account. Tanlanmagan bo'lsa broker "Tayyor" bosganda aniq xato.

## Approaches (ko'rib chiqilgan)
- A (tanlandi): ED/CMR zavod qatorlarida, belgilanganlarga birdan — kechagi eksport paketi kabi.
- B: ED/CMR — LD'ning turli hujjatlar ro'yxati (zavodga bog'lanmagan). Rad etildi: paketdagi
  ish uslubidan farq qiladi, qaysi zavodga qaysi ED/CMR ekani ko'rinmaydi.
- Broker summasi uchun alohida JE (LD xarajatlaridan tashqari) — rad etildi: LD xarajatlari
  allaqachon kontragentga qarz + tannarx taqsimotini qiladi; ikkinchi yo'l ikki marta hisoblash xavfi.

## Foydalanuvchi qarorlari
- Broker ED'ni ko'rmaydi — hozirgidek yopiq.

## Mening qarorlarim (foydalanuvchi tekshirsin)
- Mijoz invoice qadami qoladi (ED/CMR invoice bo'yicha tayyorlanadi).
- Zip ochilmaydi — ED/CMR maydoniga bitta fayl sifatida biriktiriladi.
- Broker summasi qayta "Tayyor"da emas, bir marta; keyin o'zgartirish — "Dokument xarajatlari"da
  ichki xodim tomonidan (hozirgi tartib).

## Tegmaymiz
Eski qatorsiz LD'lar jarayoni (faqat CO tugmalari yashiriladi), Xitoy eksport paketi, Telegram
yuborish mexanizmi.
