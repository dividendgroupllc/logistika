# "Logistika bosh sahifa" bloki — ilova kodiga ko'chirish va telefonga moslash (2026-12-14)

## Nega
Prodda bitta Custom HTML Block ("Logistika bosh sahifa", ~55 KB JS + 6 KB CSS, Cowork yasagan) 11 ta
workspace'ning bosh sahifasini chizadi. Bazadagi kod nazoratsiz (git'da yo'q) — kelishuv: prodda skript
bo'lmaydi. Telefonda chap menyu tepaga chiqib sahifani bosadi.

## Maqsad
- Blok xatti-harakati (kartalar, ogohlantirishlar, sonlar, hisobotlar, "Zavod olib kelgan yuk") o'zgarmasdan
  ilova kodida: `public/js/logistika_bosh.js` (app_include_js).
- Telefonda (≤767px): chap menyu yashirin, ☰ bilan ochiladi; kartalar bitta ustun, katta tugmalar.
- Migrate'da patch: 11 workspace kontentidan blok olib tashlanadi, blok yozuvi o'chiriladi.

## Yo'llar
- **A (tanlandi):** kod workspace sahifasiga shadow root ichida chizadi (Custom HTML Block muhitining aynan
  o'zi — desk CSS + blok CSS + `root` ga blok skripti), workspace'lar va ularning rollari o'zgarmaydi.
- B: har workspace o'rniga ilova Page — kirish yo'llari o'zgaradi, ish ko'p. Rad etildi.

## Qarorlar
- Mount: `page-change` da route `["Workspaces", <nom>]` va nom blok ro'yxatida bo'lsa — joriy sahifaning
  `.layout-main-section .editor-js-container` boshiga `.lx-host` qo'yiladi (boshqa workspace'ga o'tganda olib tashlanadi).
- Admin menyusidagi "Dizayn bloki" havolasi olib tashlanadi (blok yo'q).
- Kompyuterdagi ko'rinish o'zgarmaydi; Omborchi telefonda avvalgidek telefon sahifasiga o'tadi.

## Quruvchiga qoldirilgan
Telefon CSS tafsilotlari; ko'chirilgan skriptdagi JS metod yo'llari literal qilinadi (whitelist testi).
