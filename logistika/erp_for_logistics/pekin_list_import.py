# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Internal Logistics'dagi "Pekin list" (装箱单) CSV importi qattiq shablonga
# bog'langan (internal_logistics.js::import_pekin_csv_for_order — aniq
# part_name/quantity/... sarlavhali qatorni talab qiladi). Xitoy
# yetkazib beruvchilarning haqiqiy fayllari bundan ko'p farq qiladi (boshqa til,
# boshqa ustun tartibi, sarlavha umuman yo'q va h.k.) — shu holatlarda qattiq
# parser xato beradi, shu yerda Kimi orqali "aqlli" tarzda o'qib olinadi.

import base64
import json
import re
from io import BytesIO

import frappe
from frappe.utils import cint
import xlrd
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from logistika.erp_for_logistics import pekin_jurnal
from logistika.erp_for_logistics.kimi_client import KimiEmptyAnswerError, KimiTimeoutError, vision_model
from logistika.erp_for_logistics.kimi_client import chat as kimi_chat

FIELDS = [
	"part_name",
	"quantity",
	"total_boxes",
	"net_weight",
	"gross_weight",
	"volume_cbm",
	"uzunlik",
	"kenglik",
	"balandlik",
]
NUMERIC_FIELDS = [f for f in FIELDS if f != "part_name"]
# Joy (qadoq) turi (2026-12-05): ombor, reja, ortish va 3D joyda — total_boxes qaysi qadoqda.
QADOQ_TURLARI = ("Karobka", "Pallet", "Qop", "Dona")
# "Mahsulot nomi" — Data (140 belgi); ombor, KZ yuklash, peregruz va ombor jurnaliga ham shunday
# ko'chadi (2026-11-27: 3 tilli ~300 belgilik nom — "Value too big").
PART_NAME_MAX = 140
# Shu maydonlardan hech bo'lmasa bittasi bo'lmasa, qator mazmunsiz deb tashlab
# yuboriladi — mavjud qo'lda parser bilan bir xil qoidaga rioya qilinadi.
SIGNIFICANT_FIELDS = ["quantity", "total_boxes", "volume_cbm"]
# Birlashtirilgan (merged) katakning davomi (2026-11-26, FMND01694: 8 karobka / 7855 kg brutto /
# 6 m³ — 5 mahsulotga bitta katak). Excel'dan o'qishda pastki kataklarga shu belgi qo'yiladi, Kimi
# uni qaytaradi, _spread_shared esa umumiy qiymatni qatorlarga taqsimlaydi.
SHARED = "〃"
# Jami (taqsimlanadigan) va bitta karobkaga tegishli (nusxa olinadigan) maydonlar.
SPLIT_FIELDS = ("total_boxes", "net_weight", "gross_weight", "volume_cbm")
COPY_FIELDS = ("uzunlik", "kenglik", "balandlik")

SYSTEM_PROMPT = """Sen yuk tashish hujjatlaridan (装箱单 / packing list) mahsulot qatorlarini \
JSON'ga o'giruvchi yordamchisan. Foydalanuvchi CSV yoki jadval ko'rinishidagi matn beradi — \
til, ustunlar tartibi va sarlavhalar har xil bo'lishi mumkin (xitoycha, ruscha, o'zbekcha yoki \
umuman sarlavhasiz). Har bir mahsulot qatoridan quyidagi maydonlarni chiqarib ol:

- part_name: mahsulot nomi (matn) — QISQA, 100 belgidan oshmasin: asosiy nomi va model/artikuli. \
Nom bir nechta tilda (inglizcha, ruscha, xitoycha) takrorlangan bo'lsa — tarjimalarni qo'shma, bitta \
tildagisini ol (inglizcha bo'lsa — o'sha, bo'lmasa asl nomi)
- quantity: soni (dona) — faylda alohida dona ustuni bo'lsagina; bo'lmasa tashlab ket
- total_boxes: joy soni — qatordagi TASHQI qadoqlar soni (CTNS / PKGS / PLTS / BAGS / 箱 / 件 / 托 \
/ 袋). Qator karobkada sanalgan bo'lsa — karobka soni, palletda sanalgan bo'lsa — pallet soni
- qadoq_turi: shu qadoq turi, aynan quyidagilardan biri: "Karobka" (CTN, carton, 箱), "Pallet" \
(PLT, pallet, 托), "Qop" (BAG, sack, 袋), "Dona" (qadoqsiz — faylda faqat PCS/dona bo'lsa; shunda \
total_boxes = dona soni). Aniqlab bo'lmasa — tashlab ket
- net_weight: sof/net vazn (kg, 净重 / Net Weight / Нетто), JAMI (bitta emas)
- gross_weight: brutto vazn (kg, 毛重 / Gross Weight / Брутто), JAMI (bitta emas)
- volume_cbm: hajm / CBM (m³), JAMI
- uzunlik, kenglik, balandlik: bitta quti/karobkaning o'lchamlari (sm)
- supplier: Xitoy yetkazib beruvchi (zavod) — sarlavhasida "supplier" / "供应商" / "厂家" / \
"工厂联系人" bo'lgan ustun (masalan "Chinese supplier contact" — ism va telefon), katakdagi matnni \
o'zgartirmay ol (telefonni tizim o'zi olib tashlaydi). Mijoz tomoni ustunlari (Factory, Consignee, \
Contact person) va sarlavhasiz izoh ustunlari supplier EMAS. Bunday ustun bo'lmasa — maydonni \
tashlab ket

Fayl bir nechta bo'limdan iborat bo'lishi mumkin: yuqorida mahsulot nomi/soni bilan asosiy \
jadval, pastroqda esa xuddi shu mahsulotlarning o'lchami/vazni ALOHIDA, boshqa ustun tartibida \
yozilgan bo'lishi mumkin (PDF'dan chiqarilgan matnda ustunlar bir-biridan uzilib, boshqa joyga \
tushib qolishi ham mumkin — bu ham xuddi shu holat). Shunday holatda: pastdagi qo'shimcha \
ma'lumotlarni mahsulotlar asosiy jadvalda RO'YXATDA turgan TARTIBIGA (1-mahsulot, 2-mahsulot, \
...) qarab mos mahsulotga biriktir — uzoq mulohaza qilib o'tirma, shunchaki tartib bo'yicha \
ketma-ket moslashtir.

"Итого"/"总计"/"Total"/"Grand Total" kabi YAKUNIY JAMI qatorlari, shuningdek qadoqlash \
materiali haqidagi eslatmalar (masalan "16 再生木托" — "16 dona qayta ishlangan yog'och \
paletka", tovar emas, qadoqlash uchun ishlatilgan material) uchun ALOHIDA qator YARATMA — bular \
sotiladigan/tashiladigan mahsulot emas. Raqamni FAQAT aniq "soni"/"quantity"/"箱数" kabi o'z \
USTUNIDA yozilgan bo'lsagina miqdor sifatida ol — matn/izoh ichida tasodifan uchragan raqamni \
(masalan mahsulot nomi bilan bitta katakchada yozilgan) miqdor deb OLMA. Xuddi shunday, agar \
hajm (CBM) yoki vazn FAQAT butun jo'natma uchun BITTA umumiy son sifatida ko'rsatilgan bo'lsa \
(har bir mahsulot uchun emas), bu umumiy sonni HAR BIR qatorga nusxalab qo'yma — faqat chindan \
ham shu mahsulotga tegishli, aniq ko'rsatilgan qiymatlarni ol.

Bitta katak bir nechta mahsulot qatoriga UMUMIY bo'lishi mumkin (birlashtirilgan/merged katak — \
masalan 5 ta mahsulotga bitta "8 karobka", "7855 kg brutto", "6 m³"). Jadvalda bunday katakning \
davomi "〃" belgisi bilan ko'rsatiladi. Shunda: guruhning BIRINCHI qatoriga katakdagi qiymatni yoz, \
keyingi qatorlarga shu maydon qiymati sifatida aynan "〃" matnini qaytar (taqsimlashni tizim o'zi \
qiladi, o'zing bo'lma). PDF'da ham shunday holat bo'lsa (qiymat guruhning faqat birinchi qatorida, \
qolganlarida bo'sh) — xuddi shunday "〃" qaytar.

Mahsulot nomi jadval USTIDA bitta umumiy yozuv sifatida berilgan bo'lishi mumkin (masalan \
"品名 PC", "品名：PVC树脂", "DESCRIPTION: PE GRANULES", "Наименование: ..."), qatorning nom katagida esa \
"N/M", "-", "/" yoki bo'sh tursa — shu umumiy nomni o'sha qatorlarning part_name'i qilib ol. Bunday \
qatorlarni nomsiz deb TASHLAB KETMA: soni, vazni va hajmi bor qator — mahsulot qatori.

Agar mahsulot nomi umumiy/bir xil takrorlanib tursa (masalan bir nechta qatorda bir xil nom), \
lekin yonida alohida model/artikul/spec raqami ustuni bo'lsa — ikkalasini birlashtirib \
part_name qil (masalan "nom (model raqami)"), aks holda qatorlar bir-biridan farqlanmay qoladi.

Qatorlardan tashqari hujjatning O'Z raqamini ham ol — hujjat_raqami: packing list yoki invoice \
raqami ("Invoice No", "INV No", "P/L No", "Packing List No", "发票号", "装箱单号", "No." — sarlavha \
qismida). Faqat raqamning o'zini yoz ("INV No:" kabi yorliqsiz). Shartnoma, buyurtma (PO), \
konteyner, bojxona, telefon raqami yoki sana EMAS. Hujjatda bunday raqam bo'lmasa — maydonni \
tashlab ket.

Hujjatda YAKUNIY JAMI qatori ("合计", "总计", "Total", "Grand Total", "Итого") bo'lsa — undagi \
sonlarni alohida "jami" obyektiga yoz: total_boxes (jami joy), net_weight, gross_weight, volume_cbm — \
faqat shu jami qatorida aniq yozilgan sonlarni, o'zing qo'shib hisoblama. Jami qatori bo'lmasa — \
"jami"ni tashlab ket. (Jami qatori uchun rows'da qator yaratilmaydi — yuqoridagidek.)

Faqat FAKTIK matnda bor qiymatlarni chiqar — bo'lmagan maydonni taxmin qilma, shunchaki tashlab \
ket. Javobni FAQAT quyidagi JSON formatida qaytar, boshqa hech qanday matn (izoh, tushuntirish, \
markdown) qo'shma:

{"hujjat_raqami": "...", "rows": [{"part_name": "...", "quantity": 0, "total_boxes": 0, "qadoq_turi": "Karobka", "net_weight": 0, \
"gross_weight": 0, "volume_cbm": 0, "uzunlik": 0, "kenglik": 0, "balandlik": 0, "supplier": "..."}], \
"jami": {"total_boxes": 0, "net_weight": 0, "gross_weight": 0, "volume_cbm": 0}}
"""


def _extract_json(content):
	text = content.strip()
	text = re.sub(r"^```(?:json)?\s*", "", text)
	text = re.sub(r"\s*```$", "", text)
	start, end = text.find("{"), text.rfind("}")
	if start == -1:
		frappe.throw("Kimi javobidan JSON topilmadi", PekinJsonError)
	if end < start:
		frappe.throw("Kimi javobidagi JSON buzilgan (to'liq kelmagan bo'lishi mumkin)", PekinJsonTruncated)
	try:
		return json.loads(text[start : end + 1])
	except ValueError:
		frappe.throw("Kimi javobidagi JSON buzilgan (to'liq kelmagan bo'lishi mumkin)", PekinJsonTruncated)


PHONE = re.compile(r"\+?\d[\d\s\-()]{5,}\d")
PHONE_LABEL = re.compile(r"(?i)\b(mobile|mob|tel|phone|wechat)\b\s*[:：]?|手机|电话|微信")
# "号: 收货人: ..." (raqam, qabul qiluvchi, aloqa shaxsi) kabi yorliqlar — nom emas (2026-12-04).
NAME_LABEL = re.compile(r"(?i)(号|收货人|联系人|发货人|供应商|厂家|工厂|\b(?:contact|supplier|consignee)\b)\s*[:：]")


def supplier_name(text):
	"""Supplier katagidan zavod nomi: telefon raqamlari va "Mobile:" kabi yorliqlarsiz
	("Allen 15205633388" → "Allen", "139 2324 3252/巴布尔" → "巴布尔")."""
	if _is_shared(text):
		return str(text).strip()
	name = NAME_LABEL.sub(" ", PHONE_LABEL.sub(" ", PHONE.sub(" ", str(text or ""))))
	name = " ".join(name.split()).strip(" /,;:：|-")
	return name[:PART_NAME_MAX]


def _clean_row(raw):
	row = {}
	part_name = " ".join(str(raw.get("part_name") or "").split())
	if len(part_name) > PART_NAME_MAX:
		part_name = part_name[: PART_NAME_MAX - 1].rstrip() + "…"
	if part_name:
		row["part_name"] = part_name
	for field in NUMERIC_FIELDS:
		value = raw.get(field)
		if value in (None, ""):
			continue
		try:
			row[field] = float(str(value).replace(",", "."))
		except (TypeError, ValueError):
			continue
	# Joy — asosiy birlik (2026-12-05); dona faqat hujjat uchun, bo'lmasa bo'sh qoladi. Qadoqsiz yuk
	# (faqat dona bor) — joy = dona, qadoq turi "Dona".
	qadoq = str(raw.get("qadoq_turi") or "").strip().capitalize()
	if qadoq in QADOQ_TURLARI:
		row["qadoq_turi"] = qadoq
	if not row.get("total_boxes") and row.get("quantity"):
		row["total_boxes"] = row["quantity"]
		row["qadoq_turi"] = "Dona"
	# Mix zakaz (2026-12-02): Xitoy supplier — oynada qatorga zavod tanlashda ko'rsatma (saqlanmaydi).
	supplier = supplier_name(raw.get("supplier"))
	if supplier and not _is_shared(supplier):
		row["supplier"] = supplier
	# part_name Internal Logistics Item'da majburiy (reqd) — nomsiz qatorni saqlab
	# qo'ysak, xodim Save bosganda qaysi (ko'pincha o'nlab) qatordan xato chiqqanini
	# bilolmay qoladi, shuning uchun bu yerda oldindan tashlab yuboramiz.
	if "part_name" not in row:
		return None
	if not any(field in row for field in SIGNIFICANT_FIELDS):
		return None
	return row


# Kimi juda katta kontekst oynasiga ega (262k token) — bu chegara xarajat/tezlikni
# cheklash uchun, real fayllar bundan ancha kichik. Baribir kesilib qolsa,
# foydalanuvchiga ogohlantirish beriladi (aks holda oxirgi qatorlar sababsiz tushib
# qolgani sezilmay qolardi).
MAX_FILE_CHARS = 100_000

# Bir nechta bo'limga bo'lingan (masalan mahsulot va uning o'lchamlari alohida
# joylashgan) murakkab fayllarda ~75s gacha vaqt ketishi kuzatildi (sinovda) — default
# 60s'dan ko'proq zahira beramiz. Xodim "freeze" spinner bilan kutadi, shuning uchun
# bu Telegram webhook'dagidek kritik emas.
_CSV_IMPORT_TIMEOUT = 100


# Bitta so'rovga ~30 qator: Kimi javobi (JSON) ~3–4 ming token — 100 s ichida bemalol.
# Katta fayl (masalan 32 sahifa, ~160 qator) bitta so'rovda yuborilsa javob 15 ming tokendan
# oshib, Kimi ham, veb-so'rov ham vaqtga sig'maydi — shuning uchun bo'laklab, fonda o'qiladi.
CHUNK_CHARS = 3000
# Fonda (veb-so'rov chegarasi yo'q): prod'dagi kimi-k2.7-code-highspeed — "o'ylaydigan" model,
# javob vaqti o'zgaruvchan; 2026-11-24 da 3000 belgilik bo'lak 100 s ga sig'madi. Bo'lak uchun
# kattaroq chegara va vaqt tugasa bir marta qayta urinish.
CHUNK_TIMEOUT = 240
CHUNK_TIMEOUT_RETRIES = 1
# Mulohaza (reasoning) va javob tokenlari birga shu chegaraga sig'adi; Kimi o'ylaydigan modellar
# uchun >= 16000 tavsiya qiladi (2026-11-24: 2/3 bo'lakda javob bo'sh/JSON'siz keldi).
CHUNK_MAX_TOKENS = 32768


# Skanerlangan PDF (matn qatlamisiz — 2026-11-25: 3 sahifali 报关资料 "matn chiqarib bo'lmadi"):
# har sahifadagi rasm JPEG'ga o'girilib, rasm o'qiydigan Kimi modeliga yuboriladi. Uzun tomoni
# SCAN_MAX_SIDE dan oshmaydi (Kimi 4K gacha tavsiya qiladi; jadval raqamlari uchun yetarli,
# so'rov ham kichik). Bir so'rovga SCAN_PAGES_PER_CALL sahifa — invoice, pekin list va
# bojxona deklaratsiyasi odatda shu ichida, takror tovarlarni Kimi bir marta oladi.
SCAN_MAX_SIDE = 2048
SCAN_MIN_SIDE = 200  # bundan kichik rasmlar (logo, muhr) — sahifa skani emas
SCAN_PAGES_PER_CALL = 5
SCAN_MAX_PAGES = 40
SCAN_TIMEOUT = 300
SCAN_PROMPT = """Quyidagi rasmlar — skanerlangan hujjat sahifalari. Ular orasida invoice (商业发票), \
packing list (装箱单) va bojxona deklaratsiyasi (报关单) bo'lishi mumkin: bir xil tovar bir necha \
hujjatda takrorlansa, uni FAQAT BIR MARTA ol — raqamlarni packing list'dan (bo'lmasa boshqasidan). \
total_boxes — joy soni: qatordagi tashqi qadoqlar (karobka 箱 / pallet 托 / qop 袋) soni, qadoq_turi — \
shu qadoq ("Karobka", "Pallet", "Qop" yoki qadoqsiz bo'lsa "Dona"). Muhr va imzolarni e'tiborsiz qoldir."""


# Matnli kichik PDF (2026-12-13): bitta PDF 12 marta yuklanib har safar boshqacha o'qilgan (1/3/4/10/14
# qator) — pypdf matnida jadval ustunlari aralashadi. RENDER_MAX_PAGES sahifagacha bo'lsa sahifalar rasmga
# aylantirilib (pypdfium2) matn bilan birga rasm o'qiydigan modelga yuboriladi — model jadvalni ko'radi.
# pypdfium2 o'rnatilmagan bo'lsa yoki rasm bilan o'qib bo'lmasa — oldingidek faqat matn.
RENDER_MAX_PAGES = 5
PAGES_PROMPT = """Quyida hujjat sahifalarining RASMLARI va shu sahifalardan dastur chiqargan MATN berilgan. \
Matnda jadval ustunlari aralashib ketgan bo'lishi mumkin — qatorlar, ustunlar va raqamlarni RASMDAGI \
jadvaldan ol; matndan faqat rasmda xira ko'ringan belgini aniqlashtirish uchun foydalan. Bitta tovar \
invoice va packing list'da takrorlansa — FAQAT BIR MARTA ol (raqamlarni packing list'dan).

Chiqarilgan matn:
"""

# Hujjatdagi JAMI qatori bilan solishtirish (2026-12-13): farq shu chegaradan katta bo'lsa — ogohlantirish.
TOTAL_FIELDS = (
	("total_boxes", "Joy soni", 0.5),
	("gross_weight", "Brutto (kg)", 1),
	("net_weight", "Netto (kg)", 1),
	("volume_cbm", "Hajm (m³)", 0.01),
)
TOTAL_TOLERANCE = 0.005  # hujjatdagi sonning 0.5% i (yaxlitlash)


class PekinJsonError(frappe.ValidationError):
	pass


class PekinJsonTruncated(PekinJsonError):
	"""JSON boshlangan, lekin oxirigacha kelmagan — javob sig'madi (bo'lakni bo'lish kerak)."""
DONE_EVENT = "logistika_pekin_parsed"
PROGRESS_EVENT = "logistika_pekin_progress"


PAGE_BREAK = "\n\f\n"


def split_chunks(text, max_chars=CHUNK_CHARS):
	"""Matnni bo'laklarga bo'ladi. PDF matni (sahifalar PAGE_BREAK bilan) — butun sahifalar
	bo'yicha: PDF'da nomlar ko'pincha sahifa oxirida, qatorlardan alohida turadi, sahifa
	kesilsa nom o'z qatoridan ajraladi. Boshqa matn — qatorlar bo'yicha, har bo'lak boshiga
	birinchi qator (sarlavha) qo'yiladi — Kimi ustunlar ma'nosini har bo'lakda ko'rsin."""
	if "\f" in text:
		header, blocks = None, [b.strip() for b in text.split("\f") if b.strip()]
		joiner = "\n"
	else:
		lines = [line for line in text.splitlines() if line.strip()]
		if not lines:
			return []
		header, blocks, joiner = lines[0], lines[1:], "\n"
	chunks, current, size = [], [], 0
	for block in blocks:
		if current and size + len(block) + 1 > max_chars:
			chunks.append(current)
			current, size = [], 0
		current.append(block)
		size += len(block) + 1
	if current:
		chunks.append(current)
	if header is None:
		return [joiner.join(chunk) for chunk in chunks]
	return [joiner.join([header, *chunk]) for chunk in chunks] or [header]


def _supplier_hint():
	"""Foydalanuvchi tanlagan zavod ustuni (mix zakaz, 2026-12-02) — Kimi'ga aniq ko'rsatma."""
	sup = getattr(frappe.local, "pekin_supplier", None) or {}
	title, index = (sup.get("title") or "").strip(), sup.get("index")
	if title:
		label = f'"{title}" ustuni'
	elif index is not None:
		label = f"chapdan {cint(index) + 1}-ustun (sarlavhasiz)"
	else:
		return ""
	samples = [str(s) for s in sup.get("samples") or [] if s][:5]
	example = f" (masalan: {', '.join(samples)})" if samples else ""
	return (
		f"\n\nUSHBU FAYL UCHUN MUHIM: supplier — FAQAT {label}dagi matn{example}. Boshqa ustundan supplier "
		"olma. Shu ustunda katak birlashgan katak davomi bo'lsa (bo'sh yoki \"〃\") — \"〃\" qaytar."
	)


# Kesilgan javob (2026-12-10): bo'lakda qator ko'p bo'lsa Kimi javobi (JSON) oxirigacha kelmaydi — bo'lak
# ikkiga bo'linib qayta o'qiladi (eng ko'pi SPLIT_DEPTH marta), har yarmi kamida SPLIT_MIN_LINES qator.
SPLIT_DEPTH = 3
SPLIT_MIN_LINES = 2


def _halves(text, header=None):
	lines = [line for line in text.splitlines() if line.strip()]
	head = [header] if header and lines and lines[0] == header else []
	body = lines[len(head) :]
	if len(body) < 2 * SPLIT_MIN_LINES:
		return None
	mid = len(body) // 2
	return "\n".join(head + body[:mid]), "\n".join(head + body[mid:])


def _parse_chunk(text, images=None, header=None, depth=0):
	"""Bitta bo'lak (matn yoki sahifa rasmlari): vaqt tugasa, bo'sh yoki JSON'siz javob kelsa —
	bir marta qayta urinadi; oxirgi muvaffaqiyatsiz javobning boshi Error Log'ga yoziladi.
	Matnli bo'lakda JSON kesilsa — qayta urinmasdan ikkiga bo'linadi (`header` — jadval sarlavhasi,
	ikkala yarmiga ham qo'yiladi)."""
	halves = None if images or depth >= SPLIT_DEPTH else _halves(text, header)
	kwargs = {"timeout": CHUNK_TIMEOUT, "max_tokens": CHUNK_MAX_TOKENS}
	user = text
	if images:
		model = vision_model()
		kwargs.update(timeout=SCAN_TIMEOUT, model=model)
		if model.startswith("kimi-k3"):
			kwargs["reasoning_effort"] = "low"  # K3 doim o'ylaydi; jadvalni ko'chirish uchun "low" yetarli
		user = [{"type": "text", "text": text}] + [
			{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}} for image in images
		]
	messages = [{"role": "system", "content": SYSTEM_PROMPT + _supplier_hint()}, {"role": "user", "content": user}]
	for attempt in range(CHUNK_TIMEOUT_RETRIES + 1):
		content = None
		try:
			content = kimi_chat(messages, **kwargs)
			parsed = _extract_json(content)
			break
		except (KimiTimeoutError, KimiEmptyAnswerError, PekinJsonError) as e:
			if halves and (isinstance(e, PekinJsonTruncated) or attempt == CHUNK_TIMEOUT_RETRIES):
				pekin_jurnal.note(f"bo'lak katta ({e}) — ikkiga bo'linib qayta o'qilmoqda")
				frappe.clear_last_message()
				return [row for half in halves for row in _parse_chunk(half, header=header, depth=depth + 1)]
			pekin_jurnal.note(f"{'qayta urinish' if attempt < CHUNK_TIMEOUT_RETRIES else 'urinishlar tugadi'}: {e}")
			if attempt == CHUNK_TIMEOUT_RETRIES:
				if content is not None:
					frappe.log_error(title="Kimi javobi JSON emas", message=f"{e}\n\n{content[:3000]}")
				raise
			frappe.clear_last_message()
	rows = parsed.get("rows") if isinstance(parsed, dict) else parsed
	if isinstance(parsed, dict) and isinstance(parsed.get("jami"), dict):
		if getattr(frappe.local, "pekin_jami", None) is None:
			frappe.local.pekin_jami = []
		frappe.local.pekin_jami.append(parsed["jami"])
	if isinstance(parsed, dict) and not getattr(frappe.local, "pekin_raqami", None):
		frappe.local.pekin_raqami = document_number(parsed.get("hujjat_raqami"))
	if not isinstance(rows, list):
		frappe.throw("Kimi javobi kutilgan formatda emas")
	rows = _spread_shared([r for r in rows if isinstance(r, dict)])
	return [c for c in (_clean_row(r) for r in rows) if c]


# "INV No: 123" — yorliq faqat ajratgichdan (: . # №) oldin turgan bo'lsa olinadi ("NOVA-1" qoladi).
DOC_NUMBER_PREFIX = re.compile(r"^([A-Za-z/\s\u4e00-\u9fff№#]{0,25}?)[.:：#№]\s*(.+)$")
DOC_NUMBER_LABEL = re.compile(
	r"(?:(?:commercial\s+)?invoice|inv|packing\s*list|p\s*/\s*l|pl)?\s*(?:no|nr|number|№|#)?|发票号?|装箱单号?|号",
	re.I,
)
DOC_NUMBER_MAX = 60


def document_number(value):
	"""Kimi bergan pekin list / invoice raqami: yorliqsiz ("INV No:"), bo'shliqlar bitta,
	DOC_NUMBER_MAX belgigacha; harf/raqam bo'lmasa — ""."""
	text = " ".join(str(value or "").split())
	match = DOC_NUMBER_PREFIX.match(text)
	if match and DOC_NUMBER_LABEL.fullmatch(match.group(1).strip()):
		text = match.group(2)
	text = text.strip(" .:：#")
	return text[:DOC_NUMBER_MAX] if any(ch.isalnum() for ch in text) else ""


def _number(value):
	try:
		return float(str(value).replace(",", "."))
	except (TypeError, ValueError):
		return None


def _is_shared(value):
	return isinstance(value, str) and value.strip() in (SHARED, '"', "''")


def _spread_shared(rows):
	"""Kimi qatorlaridagi SHARED ("〃") — birlashtirilgan katakdagi umumiy qiymat: jami maydonlar
	(karobka, net/brutto, hajm) guruh qatorlariga net vazn bo'yicha (bo'lmasa soni, bo'lmasa teng)
	taqsimlanadi — yig'indisi katakdagi qiymatga teng; karobka o'lchamlari nusxalanadi. Boshsiz
	"〃" tashlanadi."""
	rows = [dict(r) for r in rows]
	for prev, row in zip(rows, rows[1:]):  # matn maydonlari — birlashgan katak davomi: oldingisi
		for field in ("supplier", "part_name"):  # nom ham (2026-12-13, "塑料件" 21 qatorga bitta katak)
			if _is_shared(row.get(field)) and prev.get(field) and not _is_shared(prev.get(field)):
				row[field] = prev.get(field)
	for field in SPLIT_FIELDS + COPY_FIELDS:
		i = 0
		while i < len(rows):
			if _is_shared(rows[i].get(field)):
				rows[i].pop(field)  # boshsiz (oldingi qator yo'q yoki raqam emas)
				i += 1
				continue
			total = _number(rows[i].get(field))
			j = i + 1
			while j < len(rows) and _is_shared(rows[j].get(field)):
				j += 1
			if j - i > 1 and total is not None:
				group = rows[i:j]
				if field in COPY_FIELDS:
					for r in group:
						r[field] = total
				else:
					_split(group, field, total)
			elif j - i > 1:
				for r in rows[i + 1 : j]:
					r.pop(field)
			i = j
	return rows


def _split(group, field, total):
	for basis in ("net_weight", "quantity", None):
		weights = [1.0] * len(group) if basis is None else [_number(r.get(basis)) or 0 for r in group]
		if basis == field or not all(w > 0 for w in weights):
			continue
		break
	digits = 3 if field == "volume_cbm" else 2
	whole = sum(weights)
	shares = [round(total * w / whole, digits) for w in weights]
	shares[-1] = round(total - sum(shares[:-1]), digits)  # yig'indi aniq bo'lsin
	for r, share in zip(group, shares):
		r[field] = share


def total_warnings(rows, totals):
	"""Hujjatdagi JAMI qatori (Kimi bergan `jami`) bilan o'qilgan qatorlar yig'indisi: farqli maydonlar
	uchun ogohlantirish matnlari. Bir nechta jami bo'lsa (sahifa oraliq jamisi) — eng kattasi
	(brutto, bo'lmasa joy bo'yicha) umumiy jami deb olinadi."""
	totals = [t for t in totals or [] if isinstance(t, dict)]
	if not totals:
		return []
	total = max(totals, key=lambda t: (_number(t.get("gross_weight")) or 0, _number(t.get("total_boxes")) or 0))
	out = []
	for field, label, minimum in TOTAL_FIELDS:
		expected = _number(total.get(field))
		if not expected or expected <= 0:
			continue
		got = sum(_number(r.get(field)) or 0 for r in rows)
		if abs(got - expected) > max(minimum, expected * TOTAL_TOLERANCE):
			out.append(
				frappe._("{0}: hujjatdagi jami {1}, o'qilgan qatorlar yig'indisi {2} — qatorlarni hujjat bilan solishtiring").format(
					frappe._(label), _fmt(expected), _fmt(got)
				)
			)
	return out


def _fmt(value):
	return f"{value:,.3f}".rstrip("0").rstrip(".").replace(",", " ")


def _read_twice(read, what):
	"""Qator topilmasa (2026-12-13, Akfalight-5 xls: 2 marta "topilmadi", keyin o'qildi) — bir marta qayta o'qiydi."""
	rows = read()
	if not rows:
		pekin_jurnal.note(f"{what}: qator topilmadi — qayta o'qilmoqda")
		frappe.local.pekin_jami = None
		rows = read()
	return rows


def parse_text(file_content, progress=None):
	"""Fayl matnini bo'laklab Kimi orqali o'qiydi; qatorlar ro'yxati. `progress(i, n)` —
	har bo'lakdan oldin."""
	if not file_content or not file_content.strip():
		frappe.throw("Fayl bo'sh")
	if len(file_content) > MAX_FILE_CHARS:
		frappe.throw(f"Fayl juda katta ({len(file_content):,} belgi) — {MAX_FILE_CHARS:,} belgigacha bo'lishi kerak")
	chunks = split_chunks(file_content)
	# Jadval (PDF emas): birinchi qator — sarlavha, bo'lak bo'linsa ikkala yarmiga ham qo'yiladi.
	header = None if "\f" in file_content else next((line for line in file_content.splitlines() if line.strip()), None)

	def read():
		rows = []
		for index, chunk in enumerate(chunks, 1):
			if progress:
				progress(index, len(chunks))
			rows.extend(_parse_chunk(chunk, header=header))
		return rows

	rows = _read_twice(read, "matn")
	if not rows:
		frappe.throw("Faylda mahsulot qatorlari topilmadi")
	return rows


def parse_images(images, progress=None):
	"""Skanerlangan PDF sahifalari (base64 JPEG) — SCAN_PAGES_PER_CALL tadan Kimi'ga."""
	parts = [images[i : i + SCAN_PAGES_PER_CALL] for i in range(0, len(images), SCAN_PAGES_PER_CALL)]

	def read():
		rows = []
		for index, part in enumerate(parts, 1):
			if progress:
				progress(index, len(parts))
			rows.extend(_parse_chunk(SCAN_PROMPT, images=part))
		return rows

	rows = _read_twice(read, "skan")
	if not rows:
		frappe.throw("Skanerlangan hujjatda mahsulot qatorlari topilmadi")
	return rows


def parse_pages(content, progress=None):
	"""Matnli kichik PDF: sahifa rasmlari + matn bitta so'rovda rasm o'qiydigan modelga. Javob
	kelmasa, JSON buzilsa yoki qator chiqmasa — oldingidek faqat matn bilan (parse_text)."""
	if progress:
		progress(1, 1)
	try:
		rows = _parse_chunk(PAGES_PROMPT + content["text"], images=content["images"])
	except frappe.ValidationError as e:
		frappe.clear_last_message()
		pekin_jurnal.note(f"sahifa rasmi bilan o'qilmadi ({e}) — faqat matn bilan o'qilmoqda")
		rows = []
	if rows:
		return rows
	frappe.local.pekin_jami = None
	return parse_text(content["text"], progress)


def parse_document(content, progress=None):
	"""Matn → parse_text; sahifa rasmlari ro'yxati (skanerlangan PDF) → parse_images;
	{"text", "images"} (matnli kichik PDF) → parse_pages."""
	if isinstance(content, dict):
		return parse_pages(content, progress)
	if isinstance(content, list):
		return parse_images(content, progress)
	return parse_text(content, progress)


@frappe.whitelist()
def smart_parse_pekin_list(file_content):
	"""Qattiq shablonli parser handi bo'lgan (yoki umuman mos kelmagan) fayl matnini
	Kimi orqali o'qib, Internal Logistics Item maydonlariga mos qatorlar ro'yxatini
	qaytaradi (sinxron — kichik fayllar uchun; forma start_pekin_parse'ni ishlatadi)."""
	return parse_text(file_content)


def _excel_rows_to_text(rows):
	"""Excel qatorlarini Kimi tushunadigan jadval-matnga o'giradi — TAB bilan ajratilgan
	(mahsulot nomlarida vergul bo'lishi mumkin, TAB esa katakchalarda deyarli uchramaydi).
	Kimi'ga kichikroq so'rov ketishi uchun: bo'sh qatorlar, butunlay bo'sh ustunlar va qator
	oxiridagi bo'sh kataklar tashlanadi."""
	cells = [["" if cell is None else str(cell).strip() for cell in row] for row in rows]
	cells = [row for row in cells if any(row)]
	if not cells:
		return ""
	width = max(len(row) for row in cells)
	keep = [i for i in range(width) if any(i < len(row) and row[i] for row in cells)]
	lines = []
	for row in cells:
		values = [row[i] if i < len(row) else "" for i in keep]
		while values and not values[-1]:
			values.pop()
		lines.append("\t".join(values))
	return "\n".join(lines)


# Packing list sheet'i: nomi yoki sarlavhasi bo'yicha (2026-11-26: 1-sheet "invoice", 2-"packing").
PACKING_TITLE = re.compile(r"pack|装箱|箱单|упак|pekin|paking", re.I)
PACKING_CONTENT = re.compile(r"packing\s*list|装箱单|箱单|упаковочн", re.I)


def _numeric_cell(rows, r, c):
	"""Birlashgan blokning yuqori-chap katagi raqammi (karobka/vazn/hajm) — faqat shunday bloklar
	qatorlarga umumiy qiymat sifatida belgilanadi."""
	if r >= len(rows) or c >= len(rows[r]):
		return False
	value = rows[r][c]
	return not isinstance(value, bool) and value not in (None, "") and _number(value) is not None


def _xlsx_sheets(file_bytes, text_col=None):
	"""[(nomi, qatorlar)] — ko'rinadigan sheet'lar; birlashgan katakning pastki qatorlari SHARED.
	read_only emas: u merged_cells bermaydi va ayrim (WPS) fayllarda o'lchamni noto'g'ri o'qiydi."""
	wb = load_workbook(filename=BytesIO(file_bytes), data_only=True)
	sheets = []
	for ws in wb.worksheets:
		if ws.sheet_state != "visible":
			continue
		rows = [list(row) for row in ws.iter_rows(values_only=True)]
		for rng in ws.merged_cells.ranges:
			cols = range(rng.min_col, rng.max_col + 1)
			if not _numeric_cell(rows, rng.min_row - 1, rng.min_col - 1):
				# Matnli blok — faqat tanlangan zavod ustunida (mix zakaz, 2026-12-02) tarqatiladi.
				if text_col is None or not rng.min_col - 1 <= text_col <= rng.max_col - 1:
					continue  # sarlavha/manzil kabi matnli blok
				cols = [text_col + 1]
			for r in range(rng.min_row + 1, rng.max_row + 1):
				for c in cols:
					if r <= len(rows) and c <= len(rows[r - 1]):
						rows[r - 1][c - 1] = SHARED
		sheets.append((ws.title, rows))
	return sheets


def _xls_sheets(file_bytes, text_col=None):
	try:
		book = xlrd.open_workbook(file_contents=file_bytes, formatting_info=True)
	except Exception:
		book = xlrd.open_workbook(file_contents=file_bytes)  # merged ma'lumotisiz
	sheets = []
	for sh in book.sheets():
		if getattr(sh, "visibility", 0):
			continue
		rows = [list(sh.row_values(i)) for i in range(sh.nrows)]
		for rlo, rhi, clo, chi in getattr(sh, "merged_cells", None) or []:
			cols = range(clo, chi)
			if not _numeric_cell(rows, rlo, clo):
				if text_col is None or not clo <= text_col < chi:
					continue
				cols = [text_col]
			for r in range(rlo + 1, min(rhi, len(rows))):
				for c in cols:
					if c < len(rows[r]):
						rows[r][c] = SHARED
		sheets.append((sh.name, rows))
	return sheets


def _pick_sheet(sheets):
	"""Packing list sheet'i (nomi, so'ng sarlavhasi bo'yicha); topilmasa — birinchi bo'sh bo'lmagani."""
	return _pick(sheets)[1]


def _pick(sheets):
	"""(qatorlar, matn) — tanlangan sheet."""
	texts = [(rows, _excel_rows_to_text(rows), title) for title, rows in sheets]
	texts = [t for t in texts if t[1]]
	for rows, text, title in texts:
		if PACKING_TITLE.search(title or ""):
			return rows, text
	for rows, text, _title in texts:
		if PACKING_CONTENT.search(text[:2000]):
			return rows, text
	return (texts[0][0], texts[0][1]) if texts else ([], "")


SUPPLIER_TITLE = re.compile(r"supplier|供应商|厂家|工厂", re.I)


def _cell_text(value):
	if value is None or value == SHARED:
		return ""
	if isinstance(value, float) and value.is_integer():
		value = int(value)
	return " ".join(str(value).split())


def _header_row(rows):
	"""Sarlavha qatori — birinchi 15 qatordan 3+ matnli (raqam emas) katagi borining birinchisi."""
	for i, row in enumerate(rows[:15]):
		if sum(1 for v in row if _cell_text(v) and _number(v) is None) >= 3:
			return i
	return 0


@frappe.whitelist()
def excel_columns(content, file_extension="xlsx"):
	"""Mix zakaz (2026-12-02): zavod ustunini tanlash uchun — Excel (packing sheet) ustunlari:
	{"columns": [{"index", "title", "samples"}], "guess": supplier ustuni indeksi yoki None}."""
	ext = (file_extension or "").lower().lstrip(".")
	try:
		sheets = _xls_sheets(_decode(content)) if ext == "xls" else _xlsx_sheets(_decode(content))
	except Exception:
		frappe.throw("Excel faylini o'qib bo'lmadi — fayl buzilgan yoki boshqa formatda bo'lishi mumkin")
	rows, _text = _pick(sheets)
	if not rows:
		return {"columns": [], "guess": None}
	head = _header_row(rows)
	width = max(len(r) for r in rows)
	columns, guess = [], None
	for c in range(width):
		title = _cell_text(rows[head][c]) if c < len(rows[head]) else ""
		samples = []
		for row in rows[head + 1 :]:
			value = _cell_text(row[c]) if c < len(row) else ""
			if value and value not in samples:
				samples.append(value[:60])
			if len(samples) == 3:
				break
		if not title and not samples:
			continue
		columns.append({"index": c, "title": title[:140], "samples": samples})
		if guess is None and SUPPLIER_TITLE.search(title):
			guess = c
	return {"columns": columns, "guess": guess}


def _decode(file_content_base64):
	try:
		return base64.b64decode(file_content_base64)
	except Exception:
		frappe.throw("Fayl mazmunini o'qib bo'lmadi (noto'g'ri fayl formati)")


def _excel_text(file_bytes, file_extension="xlsx", supplier_index=None):
	ext = (file_extension or "").lower().lstrip(".")
	try:
		sheets = _xls_sheets(file_bytes, supplier_index) if ext == "xls" else _xlsx_sheets(file_bytes, supplier_index)
	except Exception:
		frappe.throw("Excel faylini o'qib bo'lmadi — fayl buzilgan yoki boshqa formatda bo'lishi mumkin")
	text = _pick_sheet(sheets)
	if not text:
		frappe.throw("Excel faylida ma'lumot topilmadi")
	return text


def _jpeg_base64(image):
	image = image.convert("RGB")
	image.thumbnail((SCAN_MAX_SIDE, SCAN_MAX_SIDE))
	buf = BytesIO()
	image.save(buf, format="JPEG", quality=85)
	return base64.b64encode(buf.getvalue()).decode()


def _page_images(reader):
	"""Har sahifadagi skan rasm(lar)i (logo/muhr kabi mayda rasmlarsiz) — base64 JPEG."""
	if len(reader.pages) > SCAN_MAX_PAGES:
		frappe.throw(f"Skanerlangan PDF juda katta ({len(reader.pages)} sahifa) — {SCAN_MAX_PAGES} sahifagacha bo'lishi kerak")
	images = []
	for page in reader.pages:
		try:
			found = [f.image for f in page.images]
		except Exception:
			frappe.log_error(title="Skanerlangan PDF: sahifa rasmi o'qilmadi")
			continue
		images.extend(_jpeg_base64(img) for img in found if img and min(img.size) >= SCAN_MIN_SIDE)
	return images


# Tahrirlangan PDF (2026-11-28, SH26-08251-7): eski raqamlar oq to'rtburchak bilan yopilib, ustiga
# yangilari yozilgan — matn qatlamida ikkalasi bor, Kimi eskisini olardi. Keyin chizilgan matn
# ostida qolgan (bir xil satr, bir xil o'lcham, ustma-ust) boshqa matn — ko'rinmaydi, tashlanadi.
# pypdf'ning layout-mode ichki funksiyalari (frappe pypdf==6.13.3 ni qotiradi); xato bo'lsa — oddiy matn.
def _text_pieces(page):
	"""Sahifadagi har Tj/TJ bo'lagi chizilish tartibida (TextStateParams: text, tx, ty,
	displaced_tx, font_height, font_size)."""
	from pypdf._text_extraction._layout_mode._fixed_width_page import recurse_to_target_op
	from pypdf._text_extraction._layout_mode._text_state_manager import TextStateManager
	from pypdf.generic import ContentStream

	fonts = page._layout_mode_fonts()
	ops = iter(ContentStream(page["/Contents"].get_object(), page.pdf, "bytes").operations)
	state, pieces = TextStateManager(), []
	for operands, op in ops:
		if op in (b"BT", b"q"):
			pieces.extend(recurse_to_target_op(ops, state, b"ET" if op == b"BT" else b"Q", fonts)[1])
		elif op == b"Tf":
			state.set_font(fonts[operands[0]], operands[1])
		elif op == b"cm":
			state.add_cm(*operands)
		else:
			state.set_state_param(op, operands)
	return [p for p in pieces if p.text.strip() and not p.rotated and p.font.interpretable]


def _covers(top, below):
	"""`top` (keyinroq chizilgan) `below`ni yopadimi: bir satrda, o'lchami yaqin, x bo'yicha ustma-ust."""
	h = min(top.font_height, below.font_height)
	if h <= 0 or max(top.font_height, below.font_height) > 1.5 * h or abs(top.ty - below.ty) > 0.5 * h:
		return False
	overlap = min(top.displaced_tx, below.displaced_tx) - max(top.tx, below.tx)
	width = min(top.displaced_tx - top.tx, below.displaced_tx - below.tx)
	return width > 0 and overlap > 0.3 * width and top.text.strip() != below.text.strip()


def _visible_text(page):
	"""Yopilgan matn bo'lsa — ko'rinadigan matn (satrlar yuqoridan pastga); bo'lmasa None."""
	pieces = _text_pieces(page)
	buckets = {}
	for i, p in enumerate(pieces):
		buckets.setdefault(round(p.ty / 4), []).append(i)
	hidden = set()
	for j, top in enumerate(pieces):
		key = round(top.ty / 4)
		for i in (i for k in (key - 1, key, key + 1) for i in buckets.get(k, ()) if i < j):
			if i not in hidden and _covers(top, pieces[i]):
				hidden.add(i)
	if not hidden:
		return None
	lines = []
	for p in sorted((p for i, p in enumerate(pieces) if i not in hidden), key=lambda p: (-p.ty, p.tx)):
		if lines and abs(lines[-1][0].ty - p.ty) <= 0.5 * min(p.font_height, lines[-1][0].font_height):
			lines[-1].append(p)
		else:
			lines.append([p])
	out = []
	for line in lines:
		line.sort(key=lambda p: p.tx)
		text = line[0].text
		for prev, p in zip(line, line[1:], strict=False):
			# Chegaralar — ko'rinadigan balandlik bo'yicha (font_height); font_size — Tf'dagi son, matritsa bilan
			# kichraytirilgan bo'lishi mumkin (2026-12-07, Ilhom aka PL: Tf 201, ko'rinishi 5 pt — bo'shliqlar
			# yo'qolib "11 946 891" → "11946891" bo'lardi).
			gap, size = p.tx - prev.displaced_tx, p.font_height or p.font_size
			text += ("" if gap < 0.15 * size else " " if gap < 1.5 * size else "   ") + p.text
		out.append(text)
	return "\n".join(out)


def _page_text(page):
	try:
		visible = _visible_text(page)
	except Exception:
		visible = None
	return visible if visible is not None else page.extract_text() or ""


# Bitta PDF'da invoys + pekin list (2026-12-07, Ilhom aka PL): sahifalar alohida bo'lakda o'qilib, har
# mahsulot ikki marta kelardi (invoysdagisi — vaznsiz). Pekin list sahifasi bo'lsa, faqat invoys bo'lgan
# sahifa (pekin list belgisi yo'q) tashlanadi. Belgilar bo'shliqsiz katta harfda qidiriladi.
PACKING_MARKS = ("PACKINGLIST", "УПАКОВОЧН", "装箱", "БРУТТО", "GROSSWEIGHT", "G.W", "毛重")
INVOICE_MARKS = ("INVOICE", "ИНВОЙС", "ИНВОИС", "发票", "СЧЕТ-ФАКТУРА", "СЧЁТ-ФАКТУРА")


def _marks(text, marks):
	compact = "".join(text.split()).upper()
	return any(mark in compact for mark in marks)


def _without_invoice_pages(pages):
	packing = [_marks(page, PACKING_MARKS) for page in pages]
	if not any(packing):
		return pages
	return [page for page, is_packing in zip(pages, packing, strict=True) if is_packing or not _marks(page, INVOICE_MARKS)]


def _render_pages(file_bytes, indices):
	"""PDF sahifalari (`indices`) rasmga — base64 JPEG (uzun tomoni SCAN_MAX_SIDE gacha). pypdfium2
	o'rnatilmagan yoki xato bo'lsa — [] (chaqiruvchi faqat matn bilan ishlaydi)."""
	try:
		import pypdfium2 as pdfium
	except ImportError:
		return []
	try:
		pdf = pdfium.PdfDocument(file_bytes)
		images = []
		for i in indices:
			page = pdf[i]
			width, height = page.get_size()
			scale = min(3.0, SCAN_MAX_SIDE / max(width, height, 1))
			images.append(_jpeg_base64(page.render(scale=scale).to_pil()))
		return images
	except Exception:
		frappe.log_error(title="Pekin list: PDF sahifasi rasmga aylanmadi")
		return []


def _pdf_content(file_bytes):
	"""PDF matni; matn qatlami bo'lmasa (skanerlangan) — sahifa rasmlari ro'yxati.
	PDF'dan chiqarilgan matn ko'pincha buzilgan/tartibsiz bo'ladi (ustunlar uzilib, boshqa
	joyga tushib qolishi mumkin) — SYSTEM_PROMPT'dagi "fayl bir nechta bo'limdan iborat,
	tartib bo'yicha mosla" ko'rsatmasi buni hisobga oladi."""
	try:
		reader = PdfReader(BytesIO(file_bytes))
		pages = [_page_text(page) for page in reader.pages]
		kept = _without_invoice_pages(pages)
		text = PAGE_BREAK.join(kept)
		if len(kept) < len(pages):  # sahifa bo'yicha bo'laklash qolsin (bitta sahifa qolsa ham — bo'linmaydi)
			text += PAGE_BREAK
	except Exception:
		frappe.throw("PDF faylini o'qib bo'lmadi — fayl buzilgan yoki himoyalangan bo'lishi mumkin")
	if text.strip():
		if len(kept) <= RENDER_MAX_PAGES:
			kept_ids = set(map(id, kept))
			indices = [i for i, page in enumerate(pages) if id(page) in kept_ids]
			images = _render_pages(file_bytes, indices)
			if images:
				return {"text": text, "images": images}
		return text
	images = _page_images(reader)
	if not images:
		frappe.throw("PDF faylida na matn, na skanerlangan sahifa rasmi topildi")
	return images


def _to_text(kind, content, file_extension=None):
	if kind == "pdf":
		return _pdf_content(_decode(content))
	if kind == "excel":
		sup = getattr(frappe.local, "pekin_supplier", None) or {}
		index = sup.get("index")
		return _excel_text(_decode(content), file_extension, cint(index) if index is not None else None)
	return content


@frappe.whitelist()
def smart_parse_pekin_list_excel(file_content_base64, file_extension="xlsx"):
	return parse_text(_to_text("excel", file_content_base64, file_extension))


@frappe.whitelist()
def smart_parse_pekin_list_pdf(file_content_base64):
	return parse_document(_to_text("pdf", file_content_base64))


def _supplier_column(value):
	"""Brauzerdan kelgan zavod ustuni: {"index": int|None, "title": str, "samples": [str]} yoki None."""
	if isinstance(value, str):
		# Ustun tanlanmasa brauzer null yuboradi — Frappe uni "" qilib keltiradi (2026-12-04).
		try:
			value = frappe.parse_json(value) if value.strip() else None
		except ValueError:
			value = None
	if not isinstance(value, dict):
		return None
	index = value.get("index")
	out = {
		"index": cint(index) if index not in (None, "") else None,
		"title": " ".join(str(value.get("title") or "").split())[:140],
		"samples": [" ".join(str(x).split())[:60] for x in (value.get("samples") or [])[:5] if x],
	}
	return out if out["title"] or out["index"] is not None else None


@frappe.whitelist()
def start_pekin_parse(kind, content, file_extension=None, token=None, supplier_column=None):
	"""Fon vazifasi: fayl (kind: "pdf" | "excel" | "text") bo'laklab o'qiladi; jarayon va
	natija foydalanuvchiga realtime (PROGRESS_EVENT, DONE_EVENT) bilan keladi."""
	if kind not in ("pdf", "excel", "text"):
		frappe.throw("Fayl turi noma'lum")
	# Token brauzerdan (tinglovchi so'rovdan oldin ulanadi); yo'q yoki noto'g'ri bo'lsa — yangisi.
	if not (token and re.fullmatch(r"[A-Za-z0-9]{8,40}", token)):
		token = frappe.generate_hash(length=12)
	pekin_jurnal.queued(token, frappe.session.user, kind, file_extension)  # jurnal (2026-12-02)
	frappe.enqueue(
		"logistika.erp_for_logistics.pekin_list_import.run_pekin_parse",
		queue="long",
		timeout=3600,
		now=bool(frappe.flags.in_test),
		token=token,
		user=frappe.session.user,
		kind=kind,
		content=content,
		file_extension=file_extension,
		supplier_column=_supplier_column(supplier_column),
	)
	return {"token": token}


def run_pekin_parse(token, user, kind, content, file_extension=None, supplier_column=None):
	def publish(event, data):
		frappe.publish_realtime(event, {"token": token, **data}, user=user)

	state = {"chars": None, "chunk": 0, "chunks": 0}

	jurnal = pekin_jurnal.Jurnal(token)
	frappe.local.pekin_jurnal = jurnal
	frappe.local.pekin_supplier = supplier_column  # mix zakaz: foydalanuvchi tanlagan zavod ustuni
	frappe.local.pekin_raqami = None  # fayldagi pekin list / invoice raqami (2026-12-05)
	frappe.local.pekin_jami = None  # hujjatdagi JAMI qatori (2026-12-13)
	jurnal.start()

	def progress(i, n):
		state.update(chunk=i, chunks=n)
		jurnal.chunk(i, n)
		publish(PROGRESS_EVENT, {"chunk": i, "chunks": n})

	try:
		text = _to_text(kind, content, file_extension)
		if isinstance(text, dict):
			state["chars"] = f"{len(text['text'])} belgi + {len(text['images'])} sahifa rasmi"
		else:
			state["chars"] = f"{len(text)} sahifa rasmi" if isinstance(text, list) else len(text or "")
		jurnal.size(state["chars"] if isinstance(text, list | dict) else f"{state['chars']} belgi")
		rows = parse_document(text, progress=progress)
	except frappe.ValidationError as e:
		frappe.clear_messages()
		jurnal.fail(e)
		frappe.local.pekin_jurnal = frappe.local.pekin_supplier = None
		# Foydalanuvchi ko'rgan xato Error Log'da ham bo'lsin — sababini keyin aniqlash uchun.
		frappe.log_error(
			title="Pekin list o'qilmadi",
			message=(
				f"Xato: {e}\nFoydalanuvchi: {user}\nTur: {kind} ({file_extension or '-'})\n"
				f"Matn: {state['chars'] if state['chars'] is not None else '-'} belgi\n"
				f"Bo'lak: {state['chunk']}/{state['chunks']}"
			),
		)
		publish(DONE_EVENT, {"error": str(e)})
		return
	except Exception:
		frappe.log_error(title="Pekin list fon o'qish xatosi")
		jurnal.fail(frappe.get_traceback().strip().splitlines()[-1])
		frappe.local.pekin_jurnal = frappe.local.pekin_supplier = None
		publish(DONE_EVENT, {"error": "Pekin list'ni o'qishda kutilmagan xato — Error Log'ga yozildi"})
		return
	warnings = total_warnings(rows, frappe.local.pekin_jami)
	for w in warnings:
		jurnal.note(f"jami farqi: {w}")
	jurnal.done(len(rows))
	raqam = frappe.local.pekin_raqami or ""
	frappe.local.pekin_jurnal = frappe.local.pekin_supplier = frappe.local.pekin_raqami = frappe.local.pekin_jami = None
	publish(DONE_EVENT, {"rows": rows, "raqam": raqam, "ogohlantirish": warnings})
