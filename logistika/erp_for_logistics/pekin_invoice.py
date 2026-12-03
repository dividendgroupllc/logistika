# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Mijozning Pekin invoice'i (Logistic Documentation.pekin_invoice) — Telegram kabinetidan
# yuklanadi. Peregruz hujjati mijozga yuborilgandan keyin (peregruz_sent = 1) bitta marta;
# fayl private, nomi serverda yasaladi, Order Detail'lar "Ожидания документа Клиент" ga o'tadi.

import os

import frappe
from frappe.utils import cint
from frappe.utils.file_manager import save_file

from logistika.erp_for_logistics.ld_telegram import _advance_status

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png", "xlsx", "xls"}
DEFAULT_MAX_BYTES = 10 * 1024 * 1024
TARGET_STATUS = "Ожидания документа Клиент"


def max_upload_bytes():
	return cint(frappe.conf.get("max_file_size")) or DEFAULT_MAX_BYTES


def extension(filename):
	return os.path.splitext(filename or "")[1].lstrip(".").lower()


def check_upload(filename, content, allowed):
	ext = extension(filename)
	if ext not in allowed:
		frappe.throw(f"Ruxsat etilgan fayl turlari: {', '.join(sorted(allowed))}", frappe.ValidationError)
	if not content:
		frappe.throw("Fayl bo'sh", frappe.ValidationError)
	if len(content) > max_upload_bytes():
		frappe.throw(f"Fayl {round(max_upload_bytes() / 1048576)} MB dan katta", frappe.ValidationError)
	return ext


def save_pekin_invoice(ld_name, customers, filename, content, row=None):
	"""Tekshiradi va saqlaydi; file_url qaytaradi. Qatorli LD (2026-12-03) — `row` (zavod qatori)
	majburiy: invoice shu qatorga."""
	ext = check_upload(filename, content, ALLOWED_EXTENSIONS)
	ld = frappe.db.get_value(
		"Logistic Documentation",
		ld_name,
		["name", "order", "kz_truck", "peregruz_sent", "pekin_invoice", "qatorli"],
		as_dict=True,
	)
	if not ld:
		raise frappe.PermissionError("Hujjat topilmadi")
	order = frappe.db.get_value("Order", ld.order, ["kliyent", "docstatus"], as_dict=True) if ld.order else None
	if not order or order.docstatus != 1 or order.kliyent not in (customers or []):
		raise frappe.PermissionError("Hujjat topilmadi")
	if ld.qatorli:
		return _save_row_invoice(ld, row, ext, content)
	if not ld.peregruz_sent:
		frappe.throw("Pekin invoice hali so'ralmagan", frappe.ValidationError)
	if ld.pekin_invoice:
		frappe.throw("Pekin invoice allaqachon yuklangan", frappe.ValidationError)

	file_name = f"pekin-invoice-{frappe.scrub(ld_name)}-{frappe.generate_hash(length=8)}.{ext}"
	try:
		file_doc = save_file(file_name, content, "Logistic Documentation", ld_name, df="pekin_invoice", is_private=1)
	except frappe.ValidationError:
		raise
	except Exception:
		# masalan buzilgan PDF (pypdf xatosi) — mijozga 500 emas, tushunarli xabar
		frappe.log_error(title=f"Pekin invoice fayli o'qilmadi: {ld_name}", message=frappe.get_traceback())
		frappe.throw("Fayl buzilgan yoki o'qib bo'lmadi", frappe.ValidationError)
	frappe.db.set_value("Logistic Documentation", ld_name, "pekin_invoice", file_doc.file_url)
	frappe.db.commit()

	try:
		from logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation import on_client_invoice

		_advance_status(ld, TARGET_STATUS)
		on_client_invoice(ld_name)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Pekin invoice status xatosi: {ld_name}", message=frappe.get_traceback())
	return file_doc.file_url


def _save_row_invoice(ld, row, ext, content):
	from logistika.erp_for_logistics import ld_qatorlar

	if not row:
		frappe.throw("Qaysi zavod invoice'i ekanini tanlang", frappe.ValidationError)
	# Ota hujjat qulflanadi — xodimning qator saqlashi (_move) invoice'ni eski qiymat bilan bosmasin.
	doc = frappe.get_doc("Logistic Documentation", ld.name, for_update=True)
	r = next((x for x in doc.get("co_zavodlar") or [] if x.name == row), None)
	if not r:
		raise frappe.PermissionError("Hujjat topilmadi")
	if not r.peregruz_sent:
		frappe.throw("Pekin invoice hali so'ralmagan", frappe.ValidationError)
	if r.invoice:
		frappe.throw("Pekin invoice allaqachon yuklangan", frappe.ValidationError)
	if r.ichki_deklaratsiya not in ld_qatorlar.active_names(doc):
		frappe.throw("Bu zavod yuki shu furaga ortilmagan", frappe.ValidationError)
	file_name = f"pekin-invoice-{frappe.scrub(ld.name)}-{frappe.generate_hash(length=8)}.{ext}"
	try:
		file_doc = save_file(file_name, content, "Logistic Documentation", ld.name, is_private=1)
	except frappe.ValidationError:
		raise
	except Exception:
		frappe.log_error(title=f"Pekin invoice fayli o'qilmadi: {ld.name}", message=frappe.get_traceback())
		frappe.throw("Fayl buzilgan yoki o'qib bo'lmadi", frappe.ValidationError)
	# Umumiy peregruz (bir fayl — bir nechta zavod qatori, 2026-12-03): invoice ham hammasiga.
	active = ld_qatorlar.active_names(doc)
	for x in doc.get("co_zavodlar") or []:
		if x.name == row or (r.peregruz and x.peregruz == r.peregruz and x.peregruz_sent and not x.invoice and x.ichki_deklaratsiya in active):
			frappe.db.set_value("LD CO Zavod", x.name, "invoice", file_doc.file_url)
	frappe.db.commit()
	try:
		ld_qatorlar.invoice_arrived(doc)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Pekin invoice status xatosi: {ld.name}", message=frappe.get_traceback())
	return file_doc.file_url
