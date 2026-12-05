# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Logistic Documentation — qatorli rejim (2026-12-03, spec
# docs/superpowers/specs/2026-12-03-ld-xeh-zavod-qatorlari-design.md): shu KZ furaga ortilgan har
# pekin list (zavod invoice'i) — "co_zavodlar" jadvalida bitta qator, o'z fayllari bilan:
# peregruz → mijozga jo'natish → mijoz invoice'i → CMR → CO (ixtiyoriy). ED — sarlavhada, bitta.

import frappe
from frappe import _

from logistika.erp_for_logistics import ld_zavodlar

TABLE = "co_zavodlar"
ROW_FILES = ("peregruz", "invoice", "cmr", "co")
ROW_FIELDS = ("ichki_deklaratsiya", "zavod", "pekin_raqami", "peregruz_sent", *ROW_FILES)


def _key(row):
	return tuple(row.get(f) or None for f in ROW_FIELDS)


def sync_rows(doc):
	"""Qatorlar — shu KZ furaga ortilgan pekin listlar (tartib bilan). Ro'yxatdan chiqqan qator
	fayli bo'lmasa o'chadi, fayli bo'lsa qoladi (kulrang, hisobga kirmaydi)."""
	declarations = ld_zavodlar.truck_declarations(doc.order, doc.kz_truck)
	current = list(doc.get(TABLE) or [])
	before = [_key(r) for r in current]
	by_decl = {r.ichki_deklaratsiya: r for r in current if r.ichki_deklaratsiya}
	rows = []
	for d in declarations:
		values = {"ichki_deklaratsiya": d.name, "zavod": d.xitoy_postavshik, "pekin_raqami": d.pekin_raqami}
		row = by_decl.pop(d.name, None)
		if row:
			row.update(values)
			rows.append(row)
		else:
			rows.append(values)
	kept = {id(r) for r in rows}
	rows += [r for r in current if id(r) not in kept and any(r.get(f) for f in ROW_FILES)]
	after = [_key(r) for r in rows]  # dict ham .get() qiladi
	if before != after:
		doc.set(TABLE, rows)


def active_names(doc):
	"""Hozir shu KZ furaga ortilgan pekin listlar (qator kaliti)."""
	return {d.name for d in ld_zavodlar.truck_declarations(doc.order, doc.kz_truck)}


def active_rows(doc):
	names = active_names(doc)
	return [r for r in doc.get(TABLE) or [] if r.ichki_deklaratsiya in names]


def validate_manual(doc, before):
	"""Qatorli LD: qatorlar va ularning fayllari faqat tugmalar (whitelisted metodlar) orqali."""
	if int(doc.get("qatorli") or 0) != int(before.get("qatorli") or 0):
		frappe.throw(_("\"{0}\" maydoni qo'lda o'zgartirilmaydi").format(_("Qatorli (zavod bo'yicha)")))
	if not doc.get("qatorli"):
		return
	if [_key(r) for r in doc.get(TABLE) or []] != [_key(r) for r in before.get(TABLE) or []]:
		frappe.throw(_("Zavod qatorlari va ularning fayllari faqat qatordagi tugmalar orqali o'zgaradi"))


# ---------------------------------------------------------------- qator jarayoni ---------

LD = "Logistic Documentation"
ROW = "LD CO Zavod"
STEP_OF = {"peregruz": "peregruz", "invoice": "peregruz", "cmr": "ed_cmr", "co": "co"}


def _ld():
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation

	return logistic_documentation


def _open_statuses():
	m = _ld()
	return (m.QORALAMA, m.INVOICE, m.TAYYORLASH, m.YETISHMAYDI)


def row_label(zavod, pekin_raqami=None, ichki_deklaratsiya=None):
	"""Zavod + pekin raqami; raqam bo'lmasa pekin list tartib raqami (bir zavodning ikki listi
	adashmasin)."""
	tag = pekin_raqami or (f"#{ichki_deklaratsiya.rsplit('-', 1)[-1]}" if ichki_deklaratsiya else "")
	return f"{zavod or '-'}{' (' + tag + ')' if tag else ''}"


def _label(row):
	return row_label(row.get("zavod"), row.get("pekin_raqami"), row.get("ichki_deklaratsiya"))


def _load(name, row, statuses, step):
	m = _ld()
	doc = frappe.get_doc(LD, name, for_update=True)
	if not doc.get("qatorli"):
		frappe.throw(_("Bu hujjat qatorli emas"))
	r = next((x for x in doc.get(TABLE) or [] if x.name == row), None)
	if not r:
		frappe.throw(_("Qator topilmadi"))
	if doc.status not in statuses:
		frappe.throw(_("Hujjat holati: {0}").format(_(doc.status)))
	m.require_step(doc, step)
	return doc, r


def _require_active(doc, r):
	if r.ichki_deklaratsiya not in active_names(doc):
		frappe.throw(_("{0} — bu pekin list shu KZ furaga ortilmagan").format(_label(r)))


@frappe.whitelist()
def attach_row_file(name, row, field, fayl):
	"""Qatorga fayl: peregruz (jo'natilguncha), invoice (jo'natilgandan keyin; almashtirish —
	"ED va CMR tayyor"gacha), CMR (invoice bo'lsa), CO (avvalgi CO holatlarida)."""
	m = _ld()
	if field not in ROW_FILES:
		frappe.throw(_("Noto'g'ri maydon"))
	statuses = m.EDITABLE["co"][1] if field == "co" else _open_statuses()
	doc, r = _load(name, row, statuses, STEP_OF[field])
	if field != "co":
		_require_active(doc, r)
	if field == "peregruz" and r.peregruz_sent:
		frappe.throw(_("{0}: peregruz mijozga jo'natilgan — almashtirilmaydi").format(_label(r)))
	if field == "invoice":
		# Mijozda Telegram bo'lmasa ham (jo'natib bo'lmaydi) xodim invoice'ni yuklay oladi — peregruz bo'lsa.
		if not r.peregruz:
			frappe.throw(_("{0}: avval peregruzni yuklang yoki PDF yasang").format(_label(r)))
		if r.invoice and doc.ed_cmr_tayyor:
			frappe.throw(_("{0}: ED va CMR tayyor — invoice almashtirilmaydi").format(_label(r)))
	if field == "cmr" and not r.invoice:
		frappe.throw(_("{0}: avval mijoz invoice'i kerak").format(_label(r)))
	m._require_attached(fayl, LD, doc.name)
	if field == "peregruz":
		fayl = _as_pdf(doc, r, fayl)  # mijozga PDF ketadi (2026-12-03)
	r.set(field, fayl)
	m._move(doc)
	if field == "invoice":
		invoice_arrived(doc)
	return {"ok": True}


IMAGE_TYPES = ("jpg", "jpeg", "png", "webp", "bmp")
OFFICE_TYPES = ("doc", "docx", "xls", "xlsx", "odt", "ods", "rtf")


def _office_to_pdf(content, ext):
	"""Word/Excel → PDF (serverda LibreOffice bo'lsa); bo'lmasa yoki xato — None."""
	import os
	import shutil
	import subprocess
	import tempfile

	binary = shutil.which("soffice") or shutil.which("libreoffice")
	if not binary:
		return None
	with tempfile.TemporaryDirectory() as tmp:
		source = os.path.join(tmp, f"peregruz.{ext}")
		with open(source, "wb") as f:
			f.write(content)
		try:
			subprocess.run(
				[binary, "--headless", "--convert-to", "pdf", "--outdir", tmp, source],
				check=True, timeout=120, capture_output=True, env={**os.environ, "HOME": tmp},
			)
		except Exception:
			frappe.log_error(title="Peregruz PDF'ga aylantirilmadi", message=frappe.get_traceback())
			return None
		target = os.path.join(tmp, "peregruz.pdf")
		if not os.path.exists(target):
			return None
		with open(target, "rb") as f:
			return f.read()


def _as_pdf(doc, row, url):
	"""Mijozga PDF ketadi (2026-12-03): rasm — PDF'ga aylantiriladi; Word/Excel — serverda LibreOffice
	bo'lsa PDF'ga, bo'lmasa fayl o'z holicha; PDF — o'zi."""
	import io

	from logistika.erp_for_logistics.fayl import attach_private
	from PIL import Image

	ext = (url or "").rsplit(".", 1)[-1].lower()
	if ext not in IMAGE_TYPES + OFFICE_TYPES:
		return url
	content = frappe.get_doc("File", {"file_url": url, "attached_to_doctype": LD, "attached_to_name": doc.name}).get_content()
	if ext in OFFICE_TYPES:
		pdf = _office_to_pdf(content, ext)
		if not pdf:
			return url
		out = io.BytesIO(pdf)
	else:
		image = Image.open(io.BytesIO(content))
		if image.mode != "RGB":
			image = image.convert("RGB")
		out = io.BytesIO()
		image.save(out, format="PDF", resolution=150)
	name = f"Peregruz-{doc.name}-{row.idx}-{frappe.generate_hash(length=6)}.pdf"
	return attach_private(name, out.getvalue(), LD, doc.name).file_url


@frappe.whitelist()
def attach_file_all(name, field, fayl):
	"""Bitta invoice yoki CMR — hamma mos qatorga (bitta furada bir nechta pekin list, 2026-12-03).
	invoice: peregruzi bor, invoice'i yo'q (yoki "ED va CMR tayyor"gacha almashtiriladi); CMR: invoice'i bor."""
	m = _ld()
	if field not in ("invoice", "cmr"):
		frappe.throw(_("Noto'g'ri maydon"))
	doc = frappe.get_doc(LD, name, for_update=True)
	if not doc.get("qatorli"):
		frappe.throw(_("Bu hujjat qatorli emas"))
	if doc.status not in _open_statuses():
		frappe.throw(_("Hujjat holati: {0}").format(_(doc.status)))
	m.require_step(doc, STEP_OF[field])
	if field == "invoice":
		targets = [r for r in active_rows(doc) if r.peregruz and (not r.invoice or not doc.ed_cmr_tayyor)]
	else:
		targets = [r for r in active_rows(doc) if r.invoice]
	if not targets:
		frappe.throw(_("Mos qator yo'q"))
	m._require_attached(fayl, LD, doc.name)
	for r in targets:
		r.set(field, fayl)
	m._move(doc)
	if field == "invoice":
		invoice_arrived(doc)
	return {"ok": True, "rows": len(targets)}


def invoice_arrived(doc):
	"""Birinchi invoice — Order Detail'lar "Ожидания документа Клиент"; hamma faol qatorda
	invoice bo'lsa — LD "Hujjatlar tayyorlanmoqda" va ED/CMR, CO xodimlariga xabar."""
	m = _ld()
	doc.reload()
	rows = active_rows(doc)
	with_invoice = [r for r in rows if r.invoice]
	if len(with_invoice) == 1:
		m._pipeline(doc, "Ожидания документа Клиент")
	if rows and len(with_invoice) == len(rows) and doc.status in (m.QORALAMA, m.INVOICE):
		doc.db_set("status", m.TAYYORLASH, update_modified=False)
		m._notify(doc, m._step_users("ed_cmr", "co"), _("hamma zavod invoice'lari keldi — ED, CMR va CO tayyorlang"))


@frappe.whitelist()
def send_row(name, row):
	doc, r = _load(name, row, _open_statuses(), "peregruz")
	_require_active(doc, r)
	if r.peregruz_sent:  # ikki marta bosilsa — qayta yuborilmaydi (2026-12-04)
		frappe.throw(_("{0}: peregruz mijozga allaqachon jo'natilgan").format(_label(r)))
	if not r.peregruz:
		frappe.throw(_("{0}: avval peregruzni yuklang yoki PDF yasang").format(_label(r)))
	from logistika.erp_for_logistics import ld_telegram

	return ld_telegram.send_ld_row(doc, r)


@frappe.whitelist()
def send_all(name):
	m = _ld()
	doc = frappe.get_doc(LD, name)
	if not doc.get("qatorli"):
		frappe.throw(_("Bu hujjat qatorli emas"))
	m.require_step(doc, "peregruz")
	rows = [r for r in active_rows(doc) if r.peregruz and not r.peregruz_sent]
	if not rows:
		frappe.throw(_("Jo'natiladigan peregruz yo'q"))
	queued, seen = 0, set()
	for r in rows:
		if r.peregruz in seen:  # umumiy peregruz — bir marta (deliver hamma qatorini belgilaydi)
			continue
		seen.add(r.peregruz)
		queued += (send_row(name, r.name) or {}).get("queued", 0)
	return {"queued": queued}


@frappe.whitelist()
def attach_peregruz_all(name, fayl):
	"""Bir nechta pekin list bitta furada (2026-12-03): bitta umumiy peregruz — hali jo'natilmagan
	hamma faol qatorga; jo'natilganda mijozga bir marta ketadi."""
	m = _ld()
	doc = frappe.get_doc(LD, name, for_update=True)
	if not doc.get("qatorli"):
		frappe.throw(_("Bu hujjat qatorli emas"))
	if doc.status not in _open_statuses():
		frappe.throw(_("Hujjat holati: {0}").format(_(doc.status)))
	m.require_step(doc, "peregruz")
	targets = [r for r in active_rows(doc) if not r.peregruz_sent]
	if not targets:
		frappe.throw(_("Jo'natiladigan peregruz yo'q"))
	m._require_attached(fayl, LD, doc.name)
	fayl = _as_pdf(doc, targets[0], fayl)
	for r in targets:
		r.peregruz = fayl
	m._move(doc)
	return {"ok": True, "rows": len(targets)}


def missing(doc, field):
	"""Faol qatorlardan `field`i bo'shlari + ortilgan, lekin hali qatori yo'q pekin listlar."""
	names = active_names(doc)
	declarations = [d for d in ld_zavodlar.truck_declarations(doc.order, doc.kz_truck) if d.name in names]
	rows = [r for r in doc.get(TABLE) or [] if r.ichki_deklaratsiya in names]
	have = {r.ichki_deklaratsiya for r in rows}
	result = [_label(r) for r in rows if not r.get(field)]
	result += [row_label(d.xitoy_postavshik, d.pekin_raqami, d.name) for d in declarations if d.name not in have]
	return result


def require_rows_ready(doc):
	"""ED/CMR tayyor va brokerga: hamma faol qatorda invoice va CMR."""
	lacking = sorted(set(missing(doc, "invoice")) | set(missing(doc, "cmr")))
	if lacking:
		frappe.throw(_("Invoice yoki CMR yetishmaydi: {0}").format(", ".join(lacking)))


# ---------------------------------------------------------------- peregruz PDF ----------


@frappe.whitelist()
def row_peregruz_rows(name, row):
	from logistika.erp_for_logistics import peregruz_pdf

	doc, r = _load(name, row, _open_statuses(), "peregruz")
	saved = frappe.parse_json(r.peregruz_malumot) if r.get("peregruz_malumot") else None
	if saved:
		return {"rows": saved.get("rows") or [], "izoh": saved.get("izoh"), "saved": True}
	return {"rows": peregruz_pdf.loaded_rows(doc.order, doc.kz_truck, decl=r.ichki_deklaratsiya), "izoh": None, "saved": False}


@frappe.whitelist(methods=["POST"])
def make_row_peregruz_pdf(name, row, rows, izoh=None):
	from frappe.utils import now_datetime
	from logistika.erp_for_logistics.fayl import attach_private

	from logistika.erp_for_logistics import peregruz_pdf

	m = _ld()
	doc, r = _load(name, row, _open_statuses(), "peregruz")
	_require_active(doc, r)
	if r.peregruz_sent:
		frappe.throw(_("{0}: peregruz mijozga jo'natilgan — almashtirilmaydi").format(_label(r)))
	rows = peregruz_pdf.clean_rows(rows)
	content = peregruz_pdf.to_pdf(peregruz_pdf.render_html(doc, rows, izoh, zavod=_label(r)))
	prefix = f"Peregruz-{doc.name}-{r.idx}-"
	url = attach_private(f"{prefix}{now_datetime().strftime('%Y%m%d-%H%M%S')}.pdf", content, LD, doc.name).file_url
	old = r.peregruz
	r.peregruz = url
	r.peregruz_malumot = frappe.as_json({"rows": rows, "izoh": izoh})
	m._move(doc)
	if old and old != url:
		for f in frappe.get_all("File", filters={"file_url": old, "attached_to_doctype": LD, "attached_to_name": doc.name}, fields=["name", "file_name"]):
			if (f.file_name or "").startswith(prefix):
				frappe.delete_doc("File", f.name, ignore_permissions=True)
	return {"file_url": url}


# ---------------------------------------------------------------- forma uchun ----------


@frappe.whitelist()
def form_rows(name):
	doc = frappe.get_doc(LD, name)
	doc.check_permission("read")
	from logistika.erp_for_logistics import ld_ruxsat

	names = active_names(doc)
	hidden = ("peregruz", "co") if ld_ruxsat._only_broker(frappe.session.user) else ()  # brokerga yopiq
	result = []
	for r in doc.get(TABLE) or []:
		item = {f: (None if f in hidden else r.get(f)) for f in ("name", "idx", *ROW_FIELDS)}
		item["chiqgan"] = r.ichki_deklaratsiya not in names
		item["yashil"] = bool(r.peregruz_sent and r.invoice and r.cmr)
		result.append(item)
	return result
