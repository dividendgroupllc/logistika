# Yuklar kuzatuvi: keyingi qadam, necha kun, yangi muammolar (2026-12-14)

**Nima uchun:** rahbar jadvalga qarab kim ushlab turganini va qayerda yuk turib qolganini darhol ko'rishi kerak.

## Qilingan
- **Keyingi qadam · mas'ul** (`row.keyingi = {qadam, masul}`). Mas'ul — rol nomi; LD qadamlarida Logistika Settings
  (asosiy + qo'shimcha LD xodimlari) dagi xodimlar ismi. Yetkazilganda `None`.
- **Bosqich "ortildi"** — KZ furaga ortilgan, hali yo'lga chiqmagan ("Omborda" ikkiga bo'lindi).
- **Necha kun** (`row.kun = {soni, kech}`): Xitoyda yo'lda — chiqqan sanadan, kelish rejasi o'tsa qizil; omborda —
  kelgan sanadan, > 5 kun qizil; ortildi — birinchi ortish sanasidan, > 3 kun qizil; KZ yo'lda — chiqqan sanadan,
  yetkazish sanasi o'tsa qizil.
- **Yangi muammolar:** `yetib_bordi` (joy «Yetib bordi…», KZ Transit yopilmagan), `joy_yoq` (yo'lda, GPS online emas
  va kechadan beri qo'lda joy yo'q), `sana_yoq` (yetkazish sanasi yo'q), `peregruz_kech` (ortilganiga > 3 kun, LD
  «Peregruz qilinyapti»).
- **Sahifa:** bosqichlar bo'yicha ko'rsatkichlar (fura, tonna, o'rtacha kun, kech soni), "Keyingi qadam · mas'ul" va
  "Necha kun" ustunlari, ixcham rejim, "Yangilari / Shoshilinch" saralash (localStorage), «Oxirgi joyi» nomi, "Qachon"
  ustuni o'ngda qotadi, Excel'ga Muammolar / Keyingi qadam / Mas'ul / Necha kun.

## Yo'llar
Hisob serverda (testlanadi), sahifa faqat ko'rsatadi va saralaydi. Muqobil — hammasini JS'da hisoblash — rad etildi:
qoidalar testsiz qoladi va Excel/sahifa bir-biridan farq qilishi mumkin.

## Quruvchiga qoldirilgan
Me'yorlar konstantalarda (`OMBOR_MEYOR = 5`, `ORTILDI_MEYOR = 3`); keyinchalik Settings'ga chiqarish mumkin.
