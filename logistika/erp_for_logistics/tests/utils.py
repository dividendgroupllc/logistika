"""Logistika testlari uchun umumiy yordamchilar (fixture yaratish)."""

import frappe

from logistika.erp_for_logistics.quick_create import _leaf_customer_group


def ensure_supplier_group(name):
	if not frappe.db.exists("Supplier Group", name):
		frappe.get_doc(
			{"doctype": "Supplier Group", "supplier_group_name": name, "parent_supplier_group": "All Supplier Groups"}
		).insert(ignore_permissions=True)
	return name


def ensure_item_group(name):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": "All Item Groups"}
		).insert(ignore_permissions=True)
	return name


def ensure_customer_group(name):
	if not frappe.db.exists("Customer Group", name):
		frappe.get_doc(
			{"doctype": "Customer Group", "customer_group_name": name, "parent_customer_group": "All Customer Groups"}
		).insert(ignore_permissions=True)
	return name


def ensure_customer(name, phone="+998901234567", group=None):
	if not frappe.db.exists("Customer", name):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": name,
				"customer_type": "Company",
				"customer_group": group or _leaf_customer_group(),
				"mobile_no": phone,
			}
		).insert(ignore_permissions=True)
	return name


def ensure_supplier(name, group, phone=None, plate=None):
	if not frappe.db.exists("Supplier", name):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": name,
				"supplier_group": group,
				"supplier_type": "Individual",
				"xitoy_telefon": phone,
				"xitoy_mashina_nomeri": plate,
			}
		).insert(ignore_permissions=True)
	return name


def ensure_truck_type(name="_T China 33t", tonna=33, kub=90):
	if not frappe.db.exists("Truck Type", name):
		doc = frappe.get_doc({"doctype": "Truck Type", "davlat": "China", "turi": name, "tonna": tonna, "kub": kub})
		doc.insert(ignore_permissions=True, set_name=name)
	return name


def ensure_employee(user="Administrator"):
	"""Joriy (test) foydalanuvchining Employee'si — Warehouse Intake / KZ Truck Loading uni
	avtomatik "xodim" qilib qo'yadi."""
	name = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"})
	if name:
		return name
	company = frappe.db.get_value("Company", {}, "name", order_by="creation asc")
	gender = frappe.db.get_value("Gender", {}, "name")
	return (
		frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": f"_T Xodim {user}",
				"company": company,
				"status": "Active",
				"gender": gender,
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
				"user_id": user,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def ensure_ombor(name="_T Ombor"):
	if not frappe.db.exists("Ombor", name):
		frappe.get_doc({"doctype": "Ombor", "nomi": name, "faol": 1}).insert(ignore_permissions=True)
	return name


def setup_logistika_settings():
	"""Order / Order Detail testlari uchun minimal sozlama."""
	ensure_employee(frappe.session.user)
	settings = frappe.get_single("Logistika Settings")
	settings.postavshik_customer_group = ensure_customer_group("_T Xitoy postavshik")
	settings.haydovchi_supplier_group = ensure_supplier_group("_T Xitoy haydovchi")
	settings.eski_malumot_rejimi = 0
	settings.save(ignore_permissions=True)
	return settings


def make_order(kliyent="_T Mijoz", submit=True, **overrides):
	ensure_customer(kliyent)
	settings = frappe.get_single("Logistika Settings")
	data = {
		"doctype": "Order",
		"zakaz_sanasi": frappe.utils.today(),
		"kliyent": kliyent,
		"xitoy_postavshik": ensure_customer("_T Postavshik", "+8613800138000", settings.postavshik_customer_group),
		"xizmat_olchovi": "Tonna",
		"yetkazish_manzili": "Toshkent",  # 2026-12-11: qaysi shaharga — majburiy
	}
	data.update(overrides)
	doc = frappe.get_doc(data).insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def _test_company():
	"""Test kompaniyasi: "Litella" bo'lsa — u, aks holda saytning standart kompaniyasi (masalan prod
	nusxasida "Horgos Litella", 2026-12-04)."""
	try:
		if frappe.db.exists("Company", "Litella"):
			return "Litella"
		return frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name") or "Litella"
	except Exception:
		return "Litella"


TEST_COMPANY = _test_company()
CNY_RATE = 0.14


def _abbr():
	return frappe.get_cached_value("Company", TEST_COMPANY, "abbr")


def ensure_account(account_name, parent, is_group=0, account_type=None):
	name = f"{account_name} - {_abbr()}"
	if not frappe.db.exists("Account", name):
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": account_name,
				"parent_account": parent,
				"company": TEST_COMPANY,
				"is_group": is_group,
				"account_type": account_type,
			}
		).insert(ignore_permissions=True)
	return name


def ensure_service_item(item_code):
	if not frappe.db.exists("Item", item_code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": item_code,
				"item_group": frappe.get_all("Item Group", filters={"is_group": 0}, pluck="name", limit=1)[0],
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)
	return item_code


def ensure_cny_rate():
	# Bugungi sana bilan — bazada haqiqiy (yangiroq) kurs bo'lsa ham testda shu kurs olinadi
	# (prod nusxasida USD→CNY 6.993 bor, 2026-12-04); test tranzaksiyasi bilan qaytariladi.
	from frappe.utils import today

	if not frappe.db.exists("Currency Exchange", {"from_currency": "CNY", "to_currency": "USD", "date": today()}):
		frappe.get_doc(
			{
				"doctype": "Currency Exchange",
				"date": today(),
				"from_currency": "CNY",
				"to_currency": "USD",
				"exchange_rate": CNY_RATE,
			}
		).insert(ignore_permissions=True)


def setup_tannarx_settings():
	"""Tannarx testlari uchun hisoblar, Item'lar, kurs va Logistika Settings."""
	from logistika.erp_for_logistics.xarajat_guruhlari import GROUPS

	abbr = _abbr()
	ensure_cny_rate()
	wip = ensure_account("_T Yo'ldagi buyurtmalar", f"Current Assets - {abbr}", is_group=1)
	exp = f"Direct Expenses - {abbr}"
	groups = {g.key: ensure_account(f"_T G {g.papka}", exp, is_group=1) for g in GROUPS}
	accounts = {g.group_field: groups[g.key] for g in GROUPS}
	accounts.update({g.wip_field: ensure_account(f"_T G Yo'ldagi {g.kategoriya}", wip) for g in GROUPS})
	accounts.update(
		{
			"sugurta_xarajat_hisobi": ensure_account("_T G Sugurta xarajati", groups["ichki"]),
			"fura_xarajat_hisobi": ensure_account("_T G Fura xarajati", groups["ichki"]),
			"kz_xarajat_hisobi": ensure_account("_T G KZ xarajati", groups["tashqi"]),
			"daromad_hisobi": ensure_account("_T Logistika daromadi", f"Direct Income - {abbr}"),
			"sugurta_tolov_hisobi": f"Cash - {abbr}",
			"fura_xizmat_item": ensure_service_item("_T Fura olib kelish xizmati"),
			"logistika_xizmat_item": ensure_service_item("_T Logistika xizmati"),
		}
	)
	settings = setup_logistika_settings()
	settings.update(accounts)
	settings.save(ignore_permissions=True)
	accounts["ichki_leaf"] = ensure_account("_T G Ichki rasxod", groups["ichki"])
	accounts["ombor_leaf"] = ensure_account("_T G Yuklash rasxod", groups["ortish"])
	accounts["tushirish_leaf"] = ensure_account("_T G Tushirish rasxod", groups["tushirish"])
	accounts["dokument_leaf"] = ensure_account("_T G Dokument rasxod", groups["dokument"])
	accounts["kutilmagan_leaf"] = ensure_account("_T G Kutilmagan rasxod", groups["kutilmagan"])
	return frappe._dict(accounts)
