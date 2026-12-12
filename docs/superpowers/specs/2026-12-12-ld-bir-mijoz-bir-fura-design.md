# LD: bitta mijoz + bitta KZ fura = bitta LD (2026-12-12)

## Nima uchun
Prod 511BYY02/16ATC02: bitta mijozning (Ulugbek Jihozvent) ikki Order'i bitta KZ furada ketdi,
tizim ikkita LD ochdi (LD-2026-00040, LD-2026-00041). Peregruz danniy, CMR, tranzit, Akt peregruz /
TIR karnet bitta fura va bitta qabul qiluvchi uchun qilinadi — ish ikki marta bo'lardi, eng xavflisi
Akt peregruz / TIR summasi ikki LD'da yozilsa tannarxga ikki marta tushardi.

## Qaror (foydalanuvchi tanladi — 1-yo'l)
- Ortish tugaganda LD **mijoz + hujjat sozlamalari (ed_cmr_bizda, tranzit_bizda) + KZ fura** bo'yicha
  bitta ochiladi. Shu furada shu guruhdan LD bo'lsa — yangi Order unga qo'shiladi.
- Mijozlar har xil yoki ED/tranzitni kim qilishi farq qilsa — LD alohida (CMR har qabul qiluvchiga).
- LD'da `order` — asosiy (birinchi) Order, o'zgarmaydi (mijozga bog'liq hamma narsa: Telegram,
  hujjat belgilari, mini ilova shundan ishlaydi — guruh bir mijozniki). Yangi `orderlar` (Small Text,
  ", " bilan, KZ ortish rejasi kabi) — LD'dagi hamma Order'lar; tizim yozadi.
- Yuk, pekin list, zavod qatorlari, peregruz jadvali, ortish rasmlari, Truck Dispatch hujjatlari,
  status siljishi — hamma Order'lar bo'yicha.
- LD xarajati bir marta kiritiladi va Order Detail'larga (ikkala Order) tonna/kub ulushida bo'linadi
  (mavjud allocation_weights).
- Order bo'yicha LD qidiruvi (yuklar kuzatuvi, Order sahifasi, tarix, ish stoli, KZ Transit, tannarx
  qayta yozish, Order o'chirish) `orderlar`ni ham ko'radi. Ko'p Orderli LD'li Order o'chirilmaydi
  (boshqa Order yuki bor — mavjud "umumiy hujjat" to'sig'i kabi).
- Bitta Order ikki LD'da bo'lolmaydi (shu KZ furada); ko'p Orderli LD'da asosiy Order o'zgartirilmaydi.
- Patch: prod'dagi shu holat (bir furada bir guruhning bir nechta LD'si) — ikkinchisi hali boshida va
  bo'sh bo'lsa (fayl, xarajat, yozishma, qator fayli yo'q) birinchisiga qo'shiladi va o'chiriladi;
  aks holda tegilmaydi va log'ga yoziladi.

## Yo'l-yo'lakay tuzatiladi
Ko'p Orderli KZ ortishda sarlavhadagi Order bo'sh — `tannarx.kz_truck_measures` va
`peregruz_pdf.loaded_rows` sarlavha Order'iga qarardi: KZ Transit/LD xarajati og'irligi 0, peregruz
jadvali bo'sh chiqardi. Endi qator (Order Detail) orqali.

## Qolgani quruvchiga
Truck Dispatch va Xitoy eksport paketi har Order uchun alohidaligicha qoladi.
