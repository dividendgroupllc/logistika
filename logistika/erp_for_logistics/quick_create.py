# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order / Order Detail formalaridagi "yangi yaratish" oynalari uchun server
# metodlari: mijoz (telefon majburiy), Xitoy postavshik (Customer, +86) va Xitoy
# haydovchi (Supplier, +86 va davlat raqami). Guruhlar Logistika Settings'dan.

import frappe
from frappe import _

from logistika.erp_for_logistics.cn_validators import validate_cn_phone
from logistika.erp_for_logistics.doctype.logistika_settings.logistika_settings import get_required_setting

SUPPLIER_GROUP_FIELDS = {
	"haydovchi": "haydovchi_supplier_group",
}


def _normalize_phone(phone):
	return "".join(ch for ch in (phone or "") if ch.isdigit() or ch == "+")


PHONE_MATCH_DIGITS = 9  # mamlakat kodisiz yozilgan raqam ham topilishi uchun oxirgi 9 raqam


def find_customer_by_phone(phone):
	"""Raqamlar bo'yicha (bo'shliq, "+", chiziqlarsiz) oxirgi 9 raqami mos keladigan
	mijozni qaytaradi: Customer.mobile_no yoki Customer'ga bog'langan Contact telefoni."""
	digits = "".join(ch for ch in (phone or "") if ch.isdigit())
	if len(digits) < PHONE_MATCH_DIGITS:
		return None
	pattern = "%" + digits[-PHONE_MATCH_DIGITS:]
	found = frappe.db.sql(
		"""
		select name from `tabCustomer`
		where regexp_replace(ifnull(mobile_no, ''), '[^0-9]', '') like %(p)s
		union
		select dl.link_name from `tabContact Phone` cp
		join `tabDynamic Link` dl on dl.parenttype = 'Contact' and dl.parent = cp.parent
			and dl.link_doctype = 'Customer'
		where regexp_replace(ifnull(cp.phone, ''), '[^0-9]', '') like %(p)s
		limit 1
		""",
		{"p": pattern},
	)
	return found[0][0] if found else None


def _ensure_phone_free(phone):
	existing = find_customer_by_phone(phone)
	if existing:
		frappe.throw(_("Bu raqam «{0}» mijozida allaqachon bor").format(existing))


def _leaf_customer_group():
	"""Logistika Settings'dagi "Mijozlar guruhi"; bo'lmasa Selling Settings'dagi standart
	guruh; u papka (is_group) bo'lsa — birinchi oddiy guruh (ERPNext Customer'ga papka
	guruhini qabul qilmaydi)."""
	value = frappe.db.get_single_value("Logistika Settings", "mijoz_customer_group")
	if value:
		return value
	value = frappe.db.get_single_value("Selling Settings", "customer_group")
	if value and not frappe.db.get_value("Customer Group", value, "is_group"):
		return value
	leaves = frappe.get_all("Customer Group", filters={"is_group": 0}, pluck="name", order_by="lft asc", limit=1)
	return leaves[0] if leaves else None


@frappe.whitelist()
def create_customer_with_phone(customer_name, phone):
	frappe.has_permission("Customer", "create", throw=True)
	customer_name = (customer_name or "").strip()
	phone = _normalize_phone(phone)
	if not customer_name:
		frappe.throw(_("Mijoz nomini kiriting"))
	if not phone:
		frappe.throw(_("Telefon raqamini kiriting"))
	_ensure_phone_free(phone)

	doc = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": customer_name,
			"customer_type": "Company",
			"customer_group": _leaf_customer_group(),
			"mobile_no": phone,
		}
	).insert()
	return doc.name


@frappe.whitelist()
def create_cn_postavshik(customer_name, phone):
	"""Xitoy postavshik — Customer sifatida, Logistika Settings'dagi "Xitoy postavshiklar
	guruhi"da; telefon +86 tekshiriladi va asosiy Contact'ga yoziladi."""
	frappe.has_permission("Customer", "create", throw=True)
	customer_name = (customer_name or "").strip()
	if not customer_name:
		frappe.throw(_("Nomini kiriting"))
	phone = validate_cn_phone(phone, "Xitoy telefon")
	_ensure_phone_free(phone)
	doc = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": customer_name,
			"customer_type": "Company",
			"customer_group": get_required_setting("postavshik_customer_group"),
			"mobile_no": phone,
		}
	).insert()
	return doc.name


def _existing_cn_truck(plate, order_detail=None):
	"""2026-12-06: Order Detail'da mashina ro'yxati bo'sh — "Yangi yaratish"da mavjud raqam kiritilsa
	o'sha haydovchi kartasi qaytadi (takror karta yaratilmaydi); fura yo'lda bo'lsa — rad etiladi."""
	from logistika.erp_for_logistics import furalar

	normalized = furalar.normalize_plate(plate)[0]
	if not normalized:
		return None
	group = get_required_setting(SUPPLIER_GROUP_FIELDS["haydovchi"])
	found = frappe.db.sql(
		"""select name from `tabSupplier` where supplier_group = %s and binary xitoy_mashina_nomeri = %s
		order by disabled asc, creation asc limit 1""",
		(group, normalized),
	)
	if not found:
		return None
	# 2026-12-15: shu Order Detail'ning o'z qatori (raqam yozilgan, haydovchi bo'sh) "yo'lda" hisoblanmaydi.
	on_road = furalar.rows_on_plate(normalized, on_road=True, exclude_parent=order_detail, fields="f.name")
	if on_road:
		frappe.throw(
			_('"{0}" furasi yo\'lda ({1}) — uni "Yo\'ldagi furaga qo\'shish" tugmasidan qo\'shing').format(normalized, on_road[0].order_detail)
		)
	return found[0][0]


@frappe.whitelist()
def create_cn_supplier(supplier_name, phone, kind, plate=None, order_detail=None):
	frappe.has_permission("Supplier", "create", throw=True)
	if kind not in SUPPLIER_GROUP_FIELDS:
		frappe.throw(_("Noma'lum supplier turi: {0}").format(kind))
	supplier_name = (supplier_name or "").strip()
	if not supplier_name:
		frappe.throw(_("Ismni kiriting"))

	# 2026-12-03: mashina raqami Order Detail fura qatorida yoziladi — haydovchi uchun ixtiyoriy.
	# Haydovchi nomi — mashina raqami (2026-12-03): raqam berilmasa nomning o'zi.
	plate = ((plate or "").strip() or supplier_name) if kind == "haydovchi" else None
	if kind == "haydovchi":
		existing = _existing_cn_truck(plate, order_detail)
		if existing:
			return existing
	phone = validate_cn_phone(phone, "Xitoy telefon")

	doc = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": supplier_name,
			"supplier_group": get_required_setting(SUPPLIER_GROUP_FIELDS[kind]),
			"supplier_type": "Individual" if kind == "haydovchi" else "Company",
			"country": "China",
			"xitoy_telefon": phone,
			"xitoy_mashina_nomeri": plate,
			"mobile_no": phone,
		}
	).insert()
	return doc.name


@frappe.whitelist()
def create_kz_driver(supplier_name, plate, phone=None):
	"""Truck Dispatch'dagi "Haydovchi" → "Yangi yaratish": KZ haydovchi (ism, mashina raqami,
	telefon) — raqam va telefon Truck Dispatch'ga o'zi tushadi.
	2026-12-11: Truck Dispatch'ni yurituvchi ("Tashqi logistika bo'limi") Supplier yaratish huquqisiz ham —
	faqat shu oyna orqali, faqat KZ haydovchi guruhiga."""
	if not (frappe.has_permission("Supplier", "create") or frappe.has_permission("Truck Dispatch", "write")):
		raise frappe.PermissionError(_("KZ haydovchi yaratishga ruxsat yo'q"))
	supplier_name = (supplier_name or "").strip()
	plate = (plate or "").strip()
	phone = _normalize_phone(phone)
	if not supplier_name:
		frappe.throw(_("Ismni kiriting"))
	if not plate:
		frappe.throw(_("Mashina raqamini kiriting"))
	# 2026-12-15: telefon majburiy emas; yozilsa — to'liq.
	if phone and len(phone.lstrip("+")) < PHONE_MATCH_DIGITS:
		frappe.throw(_("Telefon raqamini to'liq kiriting"))
	return (
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": supplier_name,
				"supplier_group": get_required_setting("kz_haydovchi_supplier_group"),
				"supplier_type": "Individual",
				"kz_mashina_raqami": plate,
				"mobile_no": phone or None,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def validate_supplier(doc, method=None):
	"""Supplier doc_event: haydovchi guruhidagi supplier'ning Xitoy telefoni Supplier
	formasidan tahrirlanganda ham tekshiriladi."""
	groups = {
		frappe.db.get_single_value("Logistika Settings", field) for field in SUPPLIER_GROUP_FIELDS.values()
	}
	groups.discard(None)
	if doc.supplier_group not in groups:
		return
	if doc.xitoy_telefon and (doc.is_new() or doc.has_value_changed("xitoy_telefon")):
		doc.xitoy_telefon = validate_cn_phone(doc.xitoy_telefon, "Xitoy telefon")
