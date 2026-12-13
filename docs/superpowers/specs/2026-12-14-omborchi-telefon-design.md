# Omborchi — telefon bosh sahifasi (2026-12-14)

## Maqsad
Omborchilar tizimga telefondan kiradi. Frappe v16 da ular Cowork yasagan "Omborchi" oynasiga tushadi:
ichki menyu telefonda tepaga chiqib, asosiy qism pastga suriladi; "+ 新建" kompyuter formasini ochadi.
Telefonda omborchi bitta qulay sahifadan ishlashi kerak: kelayotgan furani tushirish va KZ furaga ortish.

## Tanlangan yo'l (A)
Telefonda omborchining bosh sahifasi — ilovadagi `/desk/omborchi` sahifasi (qadamli tushirish/ortish allaqachon bor).
Rad etilganlar: B — Cowork blokini (bazadagi 55 KB JS) moslash: mantiq bazada qoladi, Cowork o'zgartirsa yana buziladi;
C — Frappe formasini telefonga moslash: katta ish, qadamli sahifadan noqulay.

## Talablar
1. Kirish: faqat Omborchi roli (System Manager emas) va telefon (≤767px) — bosh sahifa (`/desk`, plitkalar),
   istalgan workspace (shu jumladan "Omborchi") ochilsa → `omborchi` sahifasi. v15 va v16 marshrutlari.
   Kompyuterda o'zgarish yo'q.
2. Bosh sahifa (`omborchi.home()` bir so'rovda):
   - salom (foydalanuvchi ismi), sana, yangilash tugmasi;
   - kelayotgan furalar: raqam, mijoz(lar), kelish sanasi (`kelish_sanasi`, bo'lmasa `fakt_chiqish_sanasi`),
     eng yaqini birinchi; qoralama Warehouse Intake bo'lsa "davom ettirish" belgisi. Bosilsa `start_intake`
     (qoralama bo'lsa o'sha ochiladi);
   - ortishga tayyor KZ furalar (`kz_options`), bosilsa `start_loading`;
   - davom etayotganlar va dosmotr — hozirgidek;
   - bugun: tasdiqlangan Warehouse Intake va KZ Truck Loading soni;
   - "Zavod olib kelgan yuk" tugmasi.
3. Qadamlar (tarozi → sonlar/rasmlar → chiqish → tasdiqlash) o'zgarmaydi.
4. Yangi matnlar ru/zh tarjimasi bilan.

## Qilinmaydi
Cowork bloki (bazada) o'zgarmaydi; Warehouse Intake/KZ Truck Loading formasi o'zgarmaydi; yangi doctype yo'q.

## Quruvchiga qoldirilgan
Kartochkalar uslubi mavjud `.omb-*` CSS ichida; furalarning tartibi sana bo'yicha, sanasizlar oxirida.
