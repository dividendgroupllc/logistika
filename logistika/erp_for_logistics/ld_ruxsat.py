# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Tashqi broker Logistic Documentation'dan faqat o'ziga yuborilganlarini (`broker` maydoni)
# ko'radi — ro'yxatda ham, to'g'ridan-to'g'ri havolada ham. Ichki xodimlarga ta'sir qilmaydi.

import re

import frappe
from frappe import _

DOCTYPE = "Logistic Documentation"
BROKER = "Tashqi broker"
FULL = ("Tashqi logistika bo'limi", "System Manager")


def _only_broker(user):
	if user == "Administrator":
		return False
	roles = frappe.get_roles(user)
	return BROKER in roles and not any(r in roles for r in FULL)


def query_conditions(user=None):
	user = user or frappe.session.user
	if not _only_broker(user):
		return ""
	return f"`tab{DOCTYPE}`.`broker` = {frappe.db.escape(user)}"


# Frappe v16 (2026-12-13): hook rad qilmasa aniq True qaytaradi — None endi rad deb olinadi (v15'da
# "e'tirozim yo'q" edi; True ham rol huquqidan ortiq narsa bermaydi, hook faqat cheklaydi).
def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if _only_broker(user) and doc.get("broker") != user:
		return False
	return True


# Tashqi broker LD fayllaridan faqat pekin invoice, CMR va tranzit hujjatini ochadi (2026-11-28);
# Peregruz danniy, ED, CO — yopiq (maydonlari ham permlevel 2 da, brokerga kelmaydi).
BROKER_FILES = ("pekin_invoice", "cmr", "tranzit_hujjat")


def file_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if doc.attached_to_doctype != DOCTYPE or not doc.attached_to_name or not _only_broker(user):
		return True
	values = frappe.db.get_value(DOCTYPE, doc.attached_to_name, BROKER_FILES, as_dict=True) or {}
	allowed = set(values.values())
	# Qatorli LD (2026-12-03): zavod qatorlarining invoice va CMR'i ham (peregruz, CO — yopiq).
	for r in frappe.get_all("LD CO Zavod", filters={"parent": doc.attached_to_name, "parenttype": DOCTYPE}, fields=["invoice", "cmr"]):
		allowed |= {r.invoice, r.cmr}
	# Yozishmadagi fayllar (2026-12-10) — ikki tomon ham ochadi.
	from logistika.erp_for_logistics import ld_xabar

	allowed |= ld_xabar.chat_files(doc.attached_to_name)
	allowed.discard(None)
	return bool(doc.file_url and doc.file_url in allowed)


from frappe.core.doctype.file.file import File  # noqa: E402


class LdFile(File):
	"""Yopiq faylni yuklab olish (/private/files/...) Frappe'da has_permission hook'larisiz
	tekshiriladi — brokerga yopiq LD fayllari shu yerda ham to'siladi."""

	def is_downloadable(self):
		if file_permission(self) is False:
			return False
		return super().is_downloadable()

	def check_content(self):
		"""PDF'da JavaScript tekshiruvi (2026-12-14): Frappe pypdf bilan o'qiydi va nostandart PDF'da
		(skaner / WeChat) yiqilib 500 beradi. O'qib bo'lmasa — xom baytlarda /JS, /JavaScript qidiriladi."""
		try:
			return super().check_content()
		except frappe.ValidationError:
			raise
		except Exception:
			if re.search(rb"/(JS|JavaScript)\b", self._content or b""):
				frappe.throw(_("This PDF cannot be uploaded as it contains unsafe content."))


# Tashqi broker (faqat shu rol) ilovaning faqat LD metodlarini chaqira oladi — boshqa
# logistika metodlari (ko'pi ichki xodimlar uchun, huquq tekshiruvisiz) unga yopiq.
ALLOWED_PREFIXES = (
	"logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation.",
	"logistika.erp_for_logistics.ld_xabar.",  # yozishma (2026-12-10)
	"logistika.erp_for_logistics.td_hujjat.",  # KZ fura hujjatlari — faqat o'ziga yuborilgan LD orqali (2026-12-12)
)
# Qatorli LD (2026-12-03): zavod qatorlari jadvali (broker uchun peregruz/CO yashirin).
# "Mening ishim" (2026-12-11): broker bo'limi va LD yozishmasidagi yangi xabarlar — bo'limlar rol bo'yicha.
ALLOWED_METHODS = ("logistika.erp_for_logistics.ld_qatorlar.form_rows", "logistika.erp_for_logistics.ish_stoli.ish_stoli")
METHOD_PREFIXES = ("/api/method/", "/api/v1/method/", "/api/v2/method/")


def guard_request():
	request = getattr(frappe.local, "request", None)
	if not request or not _only_broker(frappe.session.user):
		return
	path = request.path or ""
	method = next((path[len(p) :] for p in METHOD_PREFIXES if path.startswith(p)), None)
	method = method or frappe.form_dict.get("cmd")
	if method and method.startswith("logistika.") and not method.startswith(ALLOWED_PREFIXES) and method not in ALLOWED_METHODS:
		raise frappe.PermissionError
