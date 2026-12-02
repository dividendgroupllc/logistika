# LD va Xitoy eksport: bitta hujjatda zavod (invoice) qatorlari

Sana: 2026-12-03. Tasdiqlangan yo'l: **1 — yig'uvchi hujjat** (XEH'lar ichkarida qoladi).

## Nima uchun
Mix KZ furada (masalan Akbar/Speed way-3, 819ACH/31ACA19) 13 ta zavod ortiladi. Mijoz har zavodga
alohida invoice beradi, har biriga CMR qilinadi; Xitoy eksport deklaratsiyasi ham har zavodga
alohida paket bo'lib broker orqali yuradi. Hozir:
- LD'da peregruz, mijoz invoice'i, ED, CMR — bittadan maydon (13 ta invoice sig'maydi);
- Xitoy eksport hujjati (XEH) — har pekin list uchun alohida hujjat, 13 ta forma ochib yurish kerak.

Foydalanuvchi xohishi: **bitta hujjatda, tepadan pastga har zavod (invoice) qatori**, har qator o'z
bosqichlaridan o'tadi, bajarilgan qator **yashil**.

## Maqsadlar

### A. Logistic Documentation — qatorli rejim
1. LD'da "Zavodlar (invoice bo'yicha)" jadvali (mavjud `co_zavodlar`, child "LD CO Zavod" kengaytiriladi).
   **Qator = shu KZ furaga ortilgan bitta pekin list (Ichki Deklaratsiya)**
   (`ld_zavodlar.truck_declarations`). Ustunlar: zavod, pekin list (havola), pekin raqami,
   peregruz fayli, "jo'natildi" ✓, mijoz invoice'i, CMR, CO.
2. Qator bosqichlari (har qatorning o'z tugmalari formadagi HTML jadvalda):
   1. **Peregruz**: "PDF yasash" (shu pekin list qatorlaridan — `peregruz_pdf.loaded_rows` pekin list
      bo'yicha filtrlanadi) yoki fayl yuklash. Faqat Peregruz xodimi.
   2. **Jo'natish**: shu qator peregruzi mijozga Telegram'da (izohi: "Перегруз данный — {zavod}
      ({pekin raqami})"). "Hammasini jo'natish" — peregruzi bor, jo'natilmagan qatorlar.
   3. **Mijoz invoice'i**: mijoz kabinetdan / botga forward qilib yuklaydi — **qaysi qatorga**
      ekanini tanlaydi (zavod nomi bilan); yoki Peregruz xodimi qatorga o'zi yuklaydi.
   4. **CMR**: ED/CMR xodimi qatorga yuklaydi (shu qator invoice'i kelgandan keyin).
   5. **CO**: ixtiyoriy, CO xodimi (avvalgidek).
   - Qator **yashil** = peregruz jo'natilgan + invoice + CMR bor (CO ta'sir qilmaydi).
3. **ED** — butun KZ fura uchun bitta (sarlavhadagi mavjud `ed` maydoni).
4. LD holati qatorlardan:
   - Qoralama → **Invoice kutilmoqda**: birinchi qator peregruzi jo'natilganda.
   - → **Hujjatlar tayyorlanmoqda**: hamma qatorda invoice bor (ED/CMR/CO xodimlariga xabar).
   - "ED va CMR tayyor": ED + hamma qatorda CMR (mijoz ED/CMR qiladigan Order'da — avvalgidek talab yo'q).
   - Brokerga jo'natish va undan keyingi qadamlar (tashqi broker, tranzit) **o'zgarmaydi**.
5. Tashqi broker qator fayllaridan **invoice va CMR**'ni ochadi (hozirgi `pekin_invoice`, `cmr`
   kabi); peregruz va CO — yopiq.
6. Mijoz kabineti (mini app): "invoice kerak" ro'yxati **qator bo'yicha** (Order · KZ fura · zavod);
   jo'natilgan qator peregruzi va yuklangan invoice "Hujjatlar"da ko'rinadi.
7. Mix bo'lmagan Order'da ham shu ko'rinish (bitta qator).

### B. Xitoy Eksport Paketi (yangi yig'uvchi hujjat)
1. Yangi doctype **"Xitoy Eksport Paketi"**: Order + KZ fura bo'yicha bitta (takror bo'lmaydi).
   Maydonlar: order, kz_truck, kliyent (Order'dan), sana; jadval "Xitoy Eksport Paketi Qator"
   (ichki_deklaratsiya, zavod, pekin_raqami, xitoy_eksport_hujjati, status — hammasi read-only).
2. Paket avtomatik: `xitoy_eksport_hujjati.ensure_for_loading` XEH yaratganda yoki XEH'ga KZ fura
   qo'shganda — shu (Order, KZ fura) paketi yaratiladi/qatori qo'shiladi.
   Patch: mavjud XEH'lar (pekin listli) har `furalar` qatori bo'yicha paketga qo'shiladi.
3. Paket formasi — HTML jadval, har qator bitta XEH:
   `№ · Zavod · Pekin list · Litsenziya (soni) · Holat · Broker hujjati · Kim to'laydi · tugmalar`.
   Tugmalar mavjud XEH endpointlarini o'sha qator XEH'i bilan chaqiradi (holat va rol tekshiruvi
   XEH'da qoladi):
   - Ichki logistika: Litsenziya yuklash (Qoralama), Brokerga (Qoralama), Qo'shimcha hujjat
     yuklash + Qayta yuborish (Qo'shimcha hujjat kerak), Kim to'laydi (To'lov kutilmoqda).
   - Broker: Ichki eksport hujjatini yuklash (yopiq saqlov — avvalgidek), Qo'shimcha hujjat so'rash.
   - Ommaviy (belgilangan qatorlarga): bitta litsenziya faylini yuklash, brokerga yuborish,
     kim to'laydi (bir xil tanlov).
   - Rang: Yakunlandi — yashil, Qo'shimcha hujjat kerak — to'q sariq, Brokerda / To'lov — ko'k.
   - Tepada jami: "13 zavod · 5 yakunlandi · 3 brokerda · …".
4. XEH holati o'zgarganda paket qatorlaridagi `status` yangilanadi (XEH `on_update`).
5. XEH formasida "Paket: {nomi}" havolasi (orqaga qaytish uchun).
6. Ruxsat: Ichki logistika bo'limi — yozish; Broker, Buxgalter yordamchisi — o'qish; System Manager.

## Maqsad emas
- XEH ichki jarayoni (holatlar, yopiq broker fayli, Sales Invoice, kim to'laydi) o'zgarmaydi.
- LD'ning tashqi broker / tranzit qadami, xarajatlar, tannarx o'zgarmaydi.
- Eski (sarlavhada peregruz/invoice bor) LD'lar eski oqimda qoladi.
- Bitta zavodning ikki pekin listi — ikki qator (CO ham qatorga; avval zavodga bitta edi).

## Qarorlar (builder uchun)
- **Rejim**: LD'da yangi `qatorli` Check (read-only). Yangi LD'da 1. Patch: Qoralama'dagi,
  `peregruz_hujjat` va `pekin_invoice` bo'sh LD'larga 1. Qolganlari 0 — sarlavha maydonlari va
  avvalgi tugmalar bilan ishlaydi. `qatorli=1` da sarlavhadagi `peregruz_hujjat`, `pekin_invoice`,
  `cmr`, `co` yashirin.
- **Qator kaliti** `ichki_deklaratsiya` (avval `zavod` edi). Sinxron: yangi ortilgan pekin list —
  yangi qator; ro'yxatdan chiqqan qator fayli bo'lmasa o'chadi, fayli bo'lsa qoladi. Patch: eski
  zavod qatorlariga shu zavodning birinchi pekin listi qo'yiladi.
- **Fayl maydonlari va permlevel**: `peregruz`, `peregruz_sent`, `co` — 2 (brokerga yopiq);
  `invoice`, `cmr` — 0. Qator fayllarini qo'lda tahrirlash taqiqlanadi — faqat whitelisted
  metodlar orqali (qadam egasi tekshiriladi), fayl LD'ga biriktirilgan bo'lishi shart.
- **Telegram**: `deliver_ld_document` qator nomi bilan; yo'riqnoma xabari (PEKIN_LIST_GUIDANCE) LD
  uchun bir marta. Bot forward: tugmalar qator bo'yicha (`inv:{token}:{ld}:{row}`), 10 tadan ko'p
  bo'lsa birinchi 10 ta (avvalgidek). Mini app `upload_pekin_invoice(ld, row=None)`.
- **Order Detail pipeline**: "Перегруз данный" — birinchi jo'natishda; "Ожидания документа Клиент" —
  birinchi invoice kelganda (avvalgidek, bir marta).
- **Ommaviy XEH amallari** — har XEH o'z tranzaksiyasida emas, bitta so'rovda; bittasida xato
  bo'lsa qolganlari bajariladi va xato ro'yxati qaytadi. Bildirishnoma — har XEH'niki (mavjud
  `notify`); ommaviyda bitta umumiy xabar bo'lsa yaxshi (builder ixtiyori).
- Bitta pekin list ikki KZ furaga bo'lingan bo'lsa — bitta XEH ikki paketda; holat umumiy.
- UI satrlari — ru.csv va zh.csv (test_translations).

### Reviewer savollaridan keyin (builder qarorlari, foydalanuvchi tekshiradi)
- **Qator qadamlari qaysi LD holatida**: qator darajasida, LD holati Brokerda/Yakunlandi bo'lmaguncha
  (Qoralama, Invoice kutilmoqda, Tayyorlanmoqda, Yetishmaydi): peregruz — shu qator jo'natilguncha
  yasaladi/almashtiriladi; jo'natish — peregruzi bo'lsa; invoice — qator jo'natilgandan keyin;
  CMR — qator invoice'i bo'lsa. CO — avvalgidek (Brokerda/Yakunlandi'da ham).
- **Keyin ortilgan yangi pekin list**: yangi qator qo'shiladi, LD holati orqaga qaytmaydi.
  Tayyorlanmoqda/Yetishmaydi'da "ED va CMR tayyor" va brokerga jo'natish shu qator to'lmaguncha
  to'siladi. Brokerda/Yakunlandi'da qator ko'rinadi, holatga ta'sir qilmaydi.
- **Ro'yxatdan chiqqan (fayli bor) qator** — kulrang "ortilmagan", hisobga kirmaydi.
- **Invoice almashtirish**: mijoz — faqat birinchi yuklash (avvalgidek). Peregruz xodimi qator
  invoice'ini "ED va CMR tayyor"gacha almashtira oladi. Bot va kabinet tugmasida zavod + pekin
  raqami (bir zavodning ikki pekin listi adashmasin).
- **Eski LD (`qatorli=0`)**: qator sinxroni eskicha (zavod kaliti, CO zavodga) — o'zgarmaydi.
- **Bot tugmalari**: qator bo'yicha hammasi (Telegram chegarasi ichida, 30 tagacha), 10 emas.
- **Izsiz eski ortish qatorlari (PDF)**: (Order Detail, Xitoy fura)da bitta pekin list bo'lsa —
  o'sha qatorga; bir nechta bo'lsa — hamma qatorlarga emas, birinchisiga, xodim oynada tahrirlaydi.

## Builder'ga qoldirilgan
- HTML jadval ko'rinishi (Frappe uslubida), tugmalar joylashuvi.
- Endpoint nomlari va modullarga bo'lish.
