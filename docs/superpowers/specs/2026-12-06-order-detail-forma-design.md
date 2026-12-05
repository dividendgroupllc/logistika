# Order Detail — yangi forma va "fura darajasidagi holat" (TZ)

Sana: 2026-12-06 · Ilova: `logistika` (Frappe v15 / ERPNext v15) · Modul: `erp_for_logistics`

Dizayn maketi: `2026-12-06-order-detail-forma/rasmlar/` papkasidagi 10 ta rasm (01–10).
Maket faqat ko'rinish uchun: undagi `[SUMMA]`, `[TURI]`, `[SANA]` kabi joylar haqiqiy ma'lumot bilan to'ldiriladi.

> **2026-12-06 tuzatishlar** (kod bilan solishtirish va foydalanuvchi qarorlari) — 9-bo'limda. 4.4 "Xitoy Mashina"
> alohida doctype emas: mavjud haydovchi kartasi (Supplier) kengaytiriladi.

---

## 0. Maqsad

Bitta Order Detail'da 20+ Xitoy furasi bo'ladi, lekin hozir holat (`status`) butun Order Detail uchun bitta. Furalar har xil bosqichda turadi (biri yo'lda, biri omborda, biri KZ'ga ortilgan), status esa buni ko'rsata olmaydi. Fura qatorida 30 dan ortiq maydon bor, jadvalda tahrirlash qiyin. Mashina raqami erkin matn bo'lgani uchun bir xil fura har xil yozilgan (`冀B8318J`, `B7R332/13M`, `装宁D6267`).

Natija bo'lishi kerak:

1. **Holat har bir fura qatorida** (`fura_holati`) va Order Detail'da furalar bo'yicha avtomatik xulosa.
2. **Forma tablarga bo'lingan**: Umumiy · Furalar · Pekin list · Kuzatuv · Xarajatlar · Hujjatlar (rasmlar 01–06).
3. **Xitoy mashina kartasi** (haydovchi Supplier): raqam, viloyat, turi, haydovchi, telefon va kompaniya bitta yozuvda. Raqam bir marta to'g'ri yoziladi.
4. **Yangi Order Detail 4 qadamda kiritiladi** (rasmlar 07–10).

## 1. O'zgartirmaslik kerak bo'lgan narsalar (cheklovlar)

- `Order Detail`, `Order Detail Fura`, `furalar` (child table fieldname) nomlari **o'zgarmaydi**.
- `Order Detail Fura.xitoy_mashina_nomeri` kodda ~250 joyda ishlatiladi (`furalar.py`, `ombor_ledger.py`, `kz_fura.py`, `kz_reja.py`, Warehouse Intake, KZ Truck Loading, Peregruz, LD). U **kalit maydon bo'lib qoladi**.
- Ruscha status matnlari (`Внутринний фура` va boshqalar) 17 faylda kalit sifatida ishlatiladi. **Bu TZ'da status kodlari o'zgarmaydi**, `status` maydoni joyida qoladi. Status kodlariga o'tish alohida TZ bo'ladi.
- Joy (`total_boxes`) — asosiy birlik (2026-12-05, `joy.py`). Dona ixtiyoriy. Warehouse Intake'dagi "joy 0" tekshiruvi allaqachon bor (`warehouse_intake.py`, `validate_received`), uni qayta yozmang.
- Mavjud testlar o'tishi shart. Har bir bosqich alohida commit, ma'lumot o'zgarishi — `patches.txt`'ga yangi patch (`logistika.patches.v1_1.*`).
- Spec va reja `docs/superpowers/specs/` va `docs/superpowers/plans/`ga, loyihadagi odatiy tartib bilan.

---

## 2. Bosqich 1 — tezkor o'zgarishlar

### 2.1 Order Detail sarlavhasi va qidiruv

| Maydon | Turi | Xususiyat | Qiymati |
|---|---|---|---|
| `title` | Data | read_only, `in_list_view` | `"{order} · {kliyent} · {n} fura"` — `validate`'da yangilanadi |
| `fura_raqamlari` | Small Text | hidden, read_only | Barcha `furalar[].xitoy_mashina_nomeri`, vergul bilan — qidiruv uchun |

DocType xususiyatlari: `title_field = "title"`, `show_title_field_in_link = 1`, `search_fields = "order,kliyent,brand,mahsulot_nomi,fura_raqamlari"`.

### 2.2 Mashina raqamini tozalash

`furalar.normalize_plate(s)` funksiyasini qo'shing:
- bo'shliq, tire va nuqtalarni olib tashlaydi, lotin harflarni katta harfga o'tkazadi;
- boshidagi ortiqcha belgini (`装`) olib tashlaydi;
- oxiridagi uzunlik qo'shimchasini (`/13M`, `/13m`, `/13`, `/17.5M`) ajratib qaytaradi: `(plate, length)`;
- viloyat belgisi (`冀`, `宁`, `豫`, `吉` va boshqalar) raqamning bir qismi sifatida qoladi.

Raqam qo'lda kiritiladigan joyda (haydovchi kartasi — Supplier, 9-bo'lim) `validate`'da raqam shu funksiyadan o'tadi. Uzunlik `truck_type` bo'sh bo'lsa, mos Truck Type'ga yoziladi.

**Patch** `normalize_fura_raqamlari`: barcha jadvallardagi mavjud raqamlarni bir xil qilib yangilaydi. Kamida quyidagilar:
- `Order Detail Fura.xitoy_mashina_nomeri`
- `Warehouse Intake.fura`
- `Ombor Harakati.fura`
- `Truck Dispatch Fura.china_truck`
- `KZ Load Item.china_truck`
- `KZ Ortish Rejasi Item.china_truck`
- `Peregruz Item` (manba fura)
- `Ichki Deklaratsiya` (fura)
- `Internal Logistics Tracking.fura`

Patch idempotent bo'lsin va o'zgargan raqamlar ro'yxatini log'ga yozsin.

### 2.3 Indekslar

`Order Detail Fura`: `xitoy_mashina_nomeri`, `fakt_kelish_sanasi` — `search_index: 1`. `Order Detail`: `order` — `search_index: 1`.

### 2.4 Qabul mezonlari
- Order Detail ro'yxatida sarlavha `Bagdan-1 · Ulugbek Jihozvent · 3 fura` ko'rinishida chiqadi.
- Qidiruvda `AQ3060` yozilsa, Bagdan-1-1 topiladi.
- Patchdan keyin `/13M` va `装` qo'shimchali raqam qolmaydi. Ombor qoldiqlari (Ombor Balance) patchdan oldingi bilan bir xil.

---

## 3. Bosqich 2 — fura darajasidagi holat

### 3.1 `Order Detail Fura.fura_holati`

Select, read_only, `in_list_view`. Qiymatlari: `Reja`, `Yo'lda`, `Omborda`, `KZ'ga ortildi`, `Bekor`.

Hisoblash: `furalar.fura_holati(row, order_detail)`.

| Shart (yuqoridan pastga, birinchi mos kelgani) | Holat |
|---|---|
| Qator bekor qilingan (agar shunday belgi qo'shilsa — hozircha qo'shilmaydi, 9-bo'lim) | Bekor |
| `fakt_kelish_sanasi` bor, ombor qoldig'i 0 va shu fura KZ Truck Loading yoki Peregruz'da submit qilingan | KZ'ga ortildi |
| `fakt_kelish_sanasi` bor | Omborda |
| `fakt_chiqish_sanasi` bor | Yo'lda |
| aks holda | Reja |

Ombor qoldig'i `ombor_ledger.stock_rows([order_detail], china_truck=plate)` orqali olinadi.

Holat qachon qayta hisoblanadi:
- Order Detail `validate`;
- Warehouse Intake `on_submit` / `on_cancel`;
- KZ Truck Loading va Peregruz `on_submit` / `on_cancel`;
- `send_dispatched` (zavoddan chiqdi).

Boshqa hujjatdan chaqirilganda `frappe.db.set_value` bilan yoziladi (Order Detail'ni to'liq saqlamasdan), keyin 3.2'dagi xulosa yangilanadi.

### 3.2 Order Detail xulosa maydonlari (read_only)

| Maydon | Turi | Ma'nosi |
|---|---|---|
| `fura_soni` | Int | Furalar soni |
| `yolda_soni`, `omborda_soni`, `ortilgan_soni` | Int | Holat bo'yicha soni |
| `reja_tonna`, `fakt_tonna`, `reja_kub`, `fakt_kub` | Float | Furalar yig'indisi (`taxminiy_*` va `fakt_*`) |
| `jami_joy` | Float | Pekin listlardagi joy yig'indisi |
| `holat_xulosa` | Data, `in_list_view` | Masalan `"0 yo'lda · 3 omborda · 0 KZ'ga ortilgan"` |

Patch `fura_holati_hisoblash`: barcha mavjud Order Detail'lar uchun bir marta hisoblaydi.

### 3.3 Ish oynalari
- `ish_stoli.py` va "Logistika bosh sahifa" bloki: "yo'lda", "omborda" sonlari endi `fura_holati` bo'yicha sanaladi (hozir `fakt_kelish_sanasi is null` orqali sanaladi — natija bir xil bo'lishi kerak).

### 3.4 Qabul mezonlari
- Bagdan-1-1: `holat_xulosa = "0 yo'lda · 3 omborda · 0 KZ'ga ortilgan"`, `jami_joy = 1895`.
- AQ3060 KZ Truck Loading'da submit qilingach, uning holati "KZ'ga ortildi" bo'ladi. Ortish cancel qilinsa, "Omborda"ga qaytadi.

---

## 4. Bosqich 3 — forma dizayni (rasmlar 01–06)

### 4.1 Tablar

`Tab Break` maydonlari bilan, ushbu tartibda:

| Tab | Ichida | Rasm |
|---|---|---|
| **Umumiy** | (1) 4 ta xulosa kartasi, (2) ogohlantirishlar, (3) "Asosiy" bloki, (4) fura kartalari | `01-umumiy.png` |
| **Furalar** | `furalar` jadvali; qator ochilganda — bo'limlarga ajratilgan qator formasi | `02-furalar.png` |
| **Pekin list** | Mavjud `pekin_listlar_html` (fura · pekin list · zavod · qatorlar · joy · dona · tonna · kub · holat) | `03-pekin-list.png` |
| **Kuzatuv** | `kunlik_kuzatuv` jadvali (+ "Manba: GPS / Qo'lda" ustuni keyinroq) | `04-kuzatuv.png` |
| **Xarajatlar** | Har fura bo'yicha: fura haqi, sug'urta, konteyner, jami, Purchase Invoice, to'lov. `valyuta`, `tannarx_je` | `05-xarajatlar.png` |
| **Hujjatlar** | Bog'liq hujjatlar: Warehouse Intake, Truck Dispatch, KZ Truck Loading, Peregruz, LD (Frappe "Connections" — `order_detail_dashboard.py` yoki DocType `links`) | `06-hujjatlar.png` |

Formaning tepasi (hamma tablarda bir xil, `01-umumiy.png`):
- sarlavha `title`;
- yonida indicator: `"3 / 3 omborda"` (yashil), ogohlantirish bo'lsa sariq;
- tugmalar: "Pekin list yuklash", "Zavoddan chiqdi", "Saqlash" (mavjud tugmalar, joyi o'zgarmaydi).

### 4.2 "Umumiy" tab — `umumiy_html` (HTML maydon, JS'da render)

Ma'lumot uchun bitta server metodi: `order_detail.umumiy_info(order_detail)`. U kartalar, ogohlantirishlar va furalarni qaytaradi.

**Xulosa kartalari (4 ta):**
1. Furalar — soni + `"N yo'lda · N omborda · N KZ'ga ortilgan"`.
2. Tonna (fakt) + `Reja: N`.
3. Pekin list — `"yuklangan / furalar"` + `"N qator · N joy"`.
4. KZ fura — Truck Dispatch'dagi KZ fura(lar) raqami va TD nomi.

**Ogohlantirishlar** (har biri bitta qator, sariq yoki qizil, o'ngda havola):

| Ogohlantirish | Sharti | Rang | Havola |
|---|---|---|---|
| "N fura KZ furaga biriktirilmagan" | Fura `Omborda`, lekin hech bir `Truck Dispatch Fura.china_truck`da yo'q, Order'ga esa Truck Dispatch bor | Sariq | Truck Dispatch |
| "N furaga pekin list yuklanmagan" | Furada `ichki_deklaratsiya` yo'q | Qizil | "Pekin list yuklash" dialogi |
| "Pekin listda joy 0" | Pekin list qatorida `total_boxes` 0 | Qizil | Ichki Deklaratsiya |
| "N fura kechikyapti" | `kelish_sanasi` o'tgan, `fakt_kelish_sanasi` bo'sh | Qizil | Furalar tab |

**"Asosiy" bloki:** order (havola), sana, kliyent, ombor, mahsulot, ortishga ruxsat. Kliyent va mahsulot Order'dan keladi (`fetch_from`, read_only). Bu Frappe'ning oddiy maydonlari bo'lib qoladi.

**Fura kartalari:** grid, 3 ustun. Har kartada:
- raqam;
- holat chipi (`fura_holati` rangi bilan);
- turi;
- progress chizig'i (Reja 0% · Yo'lda 50% · Omborda 100%);
- `Chiqdi <sana> · Keldi <sana>`;
- `<tonna> t` va `<joy> joy`.

Karta bosilganda Furalar tabida shu qator ochiladi.

Uslub: Frappe CSS o'zgaruvchilari (`--card-bg`, `--border-color`, `--text-muted`) va indicator ranglari (`green`, `orange`, `red`, `blue`). CSS — `public/css/order_detail.css`, `hooks.py`'dagi `app_include_css`'ga qo'shiladi.

### 4.3 "Furalar" tab — jadval va qator formasi (`02-furalar.png`)

Jadvalda ko'rinadigan ustunlar (`in_list_view`, kenglik jami 10 dan oshmasin):

| Ustun | Maydon | columns |
|---|---|---|
| Mashina | `xitoy_mashina_nomeri` | 2 |
| Turi | `truck_type` | 1 |
| Reja chiqish | `zavoddan_chiqish_sanasi` | 1 |
| Reja kelish | `kelish_sanasi` | 1 |
| Fakt kelish | `fakt_kelish_sanasi` | 1 |
| Holat | `fura_holati` | 1 |
| Tonna | `fakt_tonna` (yo'q bo'lsa `taxminiy_tonna`) | 1 |
| Fura haqi | `xitoy_fura_summasi` | 2 |

Qator formasi (`Order Detail Fura` JSON'ida Section Break'lar):
1. **Mashina:** `xitoy_haydovchi` ("Xitoy mashina" — haydovchi kartasi, 9-bo'lim), `xitoy_mashina_nomeri` (RO), `truck_type`, `xitoy_fura_telefon`, `ichki_logistika_kompaniyasi`, `mahsulot_nomi`.
2. **Sanalar:** reja chiqish, reja kelish, fakt chiqqan, fakt kelgan.
3. **Xarajat:** `xitoy_fura_summasi`, `sugurta`, `sugurta_hujjat`, `shartnoma`, `nakladnoy`, `fura_pi`, `tannarx_je`.
4. **Konteyner** — `collapsible`, `depends_on: container`.
5. **Pekin list (fakt)** — `ichki_deklaratsiya`, `fakt_tonna`, `fakt_kub`, `omborga_korinsin`, `reys` (RO).

**Qulflash:** `fakt_kelish_sanasi` bor qatorda raqam, tonna, kub, sanalar va pekin list `read_only_depends_on: eval:doc.fakt_kelish_sanasi`. Serverda (`validate_furalar`): System Manager bo'lmagan foydalanuvchi bu maydonlarni o'zgartirsa — `frappe.throw`.

### 4.4 Xitoy mashina kartasi — haydovchi Supplier'ni kengaytirish (2026-12-06 qaror)

Alohida `Xitoy Mashina` doctype **yaratilmaydi**. Mavjud haydovchi kartasi — "Ichki logistika" guruhidagi Supplier (`Logistika Settings.haydovchi_supplier_group`) — mashina kartasi vazifasini bajaradi. U allaqachon raqam (`xitoy_mashina_nomeri`) va telefonni (`xitoy_telefon`) saqlaydi, fura qatoriga `fetch_from` bilan beradi, raqam o'zgarsa `fura_raqam.rename_plate` uni hamma jadvalga tarqatadi, fura Purchase Invoice'lari ham shu Supplier'ga yoziladi.

Supplier'ga qo'shiladigan maxsus maydonlar (`fixtures/custom_field.json`):

| Maydon | Turi | Izoh |
|---|---|---|
| `xitoy_viloyat` | Data, RO | Raqamning birinchi xitoycha belgisi (agar bo'lsa) — `validate`'da |
| `xitoy_truck_type` | Link Truck Type | Uzunlik shu yerda |
| `xitoy_haydovchi_ismi` | Data | Haydovchi ismi (nom raqam bo'lsa) |
| `xitoy_kompaniya` | Link Supplier | Ichki logistika kompaniyasi |
| `traccar_id` | Data | GPS |

`xitoy_mashina_nomeri` — haydovchi guruhida `normalize_plate`'dan o'tadi va guruh ichida **takrorlanmaydi** (Bosqich 1). "Faol" — Supplier'ning standart `disabled` maydoni.

`Order Detail Fura`: `xitoy_haydovchi` tanlanganda `fetch_from` orqali `xitoy_mashina_nomeri`, `xitoy_fura_telefon` (bor) va `truck_type` (bo'sh bo'lsa, `xitoy_truck_type`dan) to'ldiriladi.

Patch `xitoy_mashina_kartasi`: har haydovchi kartasiga `xitoy_viloyat`ni va oxirgi fura qatoridan `xitoy_truck_type`ni yozadi.

"Yangi haydovchi" tugmasi (`order_detail.js`, `__("Fura")` guruhi) dialogi yangi maydonlar bilan kengaytiriladi (`08-yangi-2-furalar.png`, pastki blok).

### 4.5 Qabul mezonlari
- Forma rasmlardagi kabi 6 tabga bo'lingan. Umumiy tabda 4 karta, ogohlantirishlar va fura kartalari chiqadi.
- Bagdan-1-1'da ogohlantirish chiqadi: "2 fura KZ furaga biriktirilmagan — E47656, J5418".
- Yetib kelgan fura qatorida tonnani Xitoy Ichki Logistikasi o'zgartira olmaydi, System Manager esa o'zgartira oladi.
- Interfeys xitoy tilida ochilganda barcha yangi labellar xitoycha chiqadi (`translations/zh.csv`).

---

## 5. Bosqich 4 — yangi Order Detail kiritish (rasmlar 07–10)

Joriy "+ Yangi" (ro'yxat, ish oynasi) oddiy forma o'rniga **4 qadamli dialog** ochadi: `public/js/order_detail_yangi.js`, `frappe.ui.Dialog`; har qadam alohida bo'lim, faqat joriysi ko'rinadi. Saqlash — bitta server metodi: `order_detail.create_with_furalar(order, sana, ombor, furalar)`.

| Qadam | Ekran | Mazmuni |
|---|---|---|
| 1. Buyurtma | `07` | Faqat submit qilingan va hali Order Detail'i yo'q Order'lar (kartalar). Tanlangach kliyent, xizmat o'lchovi, zavodlar Order'dan ko'rsatiladi (RO). Qo'lda: sana (bugun), ombor (Horgos / Dulata / Alashankou, default — `default_ombor()`) |
| 2. Furalar | `08` | Xitoy mashina qidiruvi (`normalize_plate` bilan; topilsa — "Topildi: 冀 B8318J · turi · haydovchi"). Mahsulot, konteyner, reja chiqish va kelish, tonna, kub, fura summasi, sug'urta. "+ Jadvalga qo'shish" — pastdagi jadvalga qo'shiladi. "Ro'yxatda yo'q — yangi mashina" — haydovchi kartasini shu yerda yaratadi |
| 3. Pekin list | `09` | Saqlangandan keyin mavjud "Pekin list yuklash" dialogi ishlatiladi (`open_pekin_dialog`). "Keyinroq yuklayman" — o'tkazib yuborish. Joy 0 qatorlar qizil, saqlanmaydi |
| 4. Tekshirish | `10` | Ro'yxat: Order submit ✓ · kamida 1 fura ✓ · reja kelish > reja chiqish ✓ · joy 0 qatorlar (ogohlantirish). "Saqlash" → Order Detail yaratiladi, natija xabari va formaga havola |

Tekshiruvlar serverda ham takrorlanadi (mavjud `validate_furalar`, `validate_order_submitted`).

**Qabul mezoni:** Xitoy Ichki Logistikasi roli bilan Simon-1 uchun 2 furali Order Detail 4 qadamda yaratiladi. Natijada `title`, `fura_holati = Reja`, xulosa maydonlari to'g'ri chiqadi.

---

## 6. Testlar (`erp_for_logistics/tests/`)

- `test_normalize_plate.py` — `"B7R332/13M" → ("B7R332", "13")`, `"装宁D6267" → ("宁D6267", None)`, `" b9s 005 " → ("B9S005", None)`.
- `test_fura_holati.py` — Reja → Yo'lda → Omborda → KZ'ga ortildi → cancel'da Omborda'ga qaytadi; xulosa maydonlari.
- `test_order_detail_umumiy.py` — ogohlantirishlar (biriktirilmagan fura, pekin list yo'q, kechikish).
- `test_xitoy_mashina.py` — patch kartalarni to'ldiradi, `fetch_from` ishlaydi, dublikat raqam rad etiladi.
- `test_create_with_furalar.py` — 4-qadam metodi, ruxsatlar (Xitoy Ichki Logistikasi).

## 7. Serverga chiqarish

Har bosqichdan keyin:

```
git pull
bench --site horgos-litellla.erpcontrol.uz migrate
bench build --app logistika
bench --site horgos-litellla.erpcontrol.uz clear-cache
bench restart
```

## 8. Ochiq savollar

1. ~~To'lov haydovchiga (Supplier) qilinadimi yoki ichki logistika kompaniyasiga?~~ Hozir fura Purchase Invoice'lari haydovchi Supplier'ga yoziladi (prod nusxasi: 21/21); kompaniya kartada ma'lumot sifatida saqlanadi (`xitoy_kompaniya`). To'lovni kompaniyaga o'tkazish — alohida qaror.
2. ~~`fura_holati`ni qo'lda o'zgartirishga ruxsat kerakmi (masalan, "Bekor")?~~ Hozircha kerak emas (2026-12-06).
3. Status kodlariga o'tish va Traccar'dan avtomatik kuzatuv — keyingi TZ.

## 9. Kod bilan solishtirish va qarorlar (2026-12-06)

**Foydalanuvchi qarorlari:**
- 4.4: "Xitoy Mashina" doctype o'rniga mavjud haydovchi Supplier kengaytiriladi.
- 3.1: "Bekor" belgisi hozircha qo'shilmaydi; Select qiymati ro'yxatda qoladi.

**Kodda topilgan va TZ'ga ta'sir qiladigan narsalar:**
- Raqam faqat bitta joyda qo'lda kiritiladi — haydovchi kartasida (Supplier `xitoy_mashina_nomeri`; "Yangi haydovchi" dialogi `quick_create.create_cn_supplier`). Fura qatoridagi raqam undan `fetch_from` bilan keladi (RO). Shuning uchun `normalize_plate` Supplier `validate`'ida chaqiriladi (haydovchi guruhi uchun); fura qatoridagi `set_plates` ham undan o'tkazadi.
- `fura_raqam.rename_plate(driver, old, new)` raqamni 12 joyga tarqatadi: Order Detail Fura, Internal Logistics Tracking, Ichki Deklaratsiya, Order Item Status Log, Ombor Harakati, KZ Load Item (+ KZ Truck Loading.manba_china_truck), Peregruz Item (+ Peregruz.manba_china_truck), KZ Ortish Rejasi Item, Warehouse Intake, Truck Dispatch Fura va Truck Dispatch sarlavhasi. `normalize_fura_raqamlari` patchi shu funksiyani qayta ishlatadi.
- Prod (2026-12-06, faqat o'qish): 76 haydovchi kartasi, 18 tasini tozalash kerak (`/13M`, `/17.5M`, `/13`, `/17.5`, `As1011`, `装宁D6267`). `D92627/17.5` → `D92627` va `宁D92627` alohida karta bo'lib qoladi (viloyat belgisi raqamning qismi): ehtimol bir xil fura — patch hisobotida "o'xshash raqamlar" ro'yxati chiqadi, birlashtirish qo'lda.
- Prod nusxasida uzunlik qo'shimchali hamma qatorda `truck_type` allaqachon to'ldirilgan, uzunligi 13 m / 17.5 m bo'lgan Xitoy Truck Type yo'q — "uzunlik → Truck Type" faqat aniq mos (`ichki_uzunlik == uzunlik × 100`) Xitoy turi bo'lsa ishlaydi. Eski→yangi raqam ro'yxati patch log'ida qoladi.
- `Order Detail.order` va `Order Detail Fura.xitoy_mashina_nomeri` indeksi bor; faqat `fakt_kelish_sanasi` qo'shiladi.
- Raqamni o'zgartirishni qulflash (Ichki Deklaratsiya / PI / kelish sanasi bor qatorda) va jadvalda takror raqam tekshiruvi `validate_furalar`'da bor — 4.3 qulflash ular ustiga qo'shiladi.
- Supplier hujjat nomi (`name`) o'zgartirilmaydi (`rename_doc` — GL/PI'lar bilan og'ir): raqam tozalanadi, `supplier_name` raqamga teng bo'lsa u ham yangilanadi. Haydovchi havolasida eski nom ko'rinishi mumkin.
