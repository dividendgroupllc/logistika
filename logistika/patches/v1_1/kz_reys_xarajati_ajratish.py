# 2026-12-06: KZ Transit'dagi pul KZ Reys Xarajati'ga ko'chadi (docs/superpowers/specs/2026-12-06-kz-transit-pul-ajratish-design.md).
# Eski ustunlar JSON'dan olib tashlangan, lekin bazada turibdi — to'g'ridan-to'g'ri SQL bilan o'qiladi.
# GL'ga tegilmaydi: yozilgan "Tannarx Harakati" qatorlarining manbasi KZ Reys Xarajati'ga o'tkaziladi
# (JE bekor qilinmaydi — yopilgan davrlar va to'lovlar buzilmasin). Qayta ishga tushirish xavfsiz.

import frappe
from frappe import _
from frappe.utils import flt

DOCTYPE = "KZ Reys Xarajati"
OLD_COLUMNS = ("oldindan_tolov", "sugurta_summa", "kunlik_ovqat_puli", "valyuta", "tolov_hisobi", "tannarx_je")


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "kz_reys_xarajati")
	_assert_no_other_expenses()
	columns = [c for c in OLD_COLUMNS if frappe.db.has_column("KZ Transit", c)]
	before = _snapshot()
	moved = []
	for transit in frappe.get_all("KZ Transit", fields=["name", "sales_invoice"], order_by="creation asc"):
		if frappe.db.exists(DOCTYPE, {"kz_transit": transit.name}):
			continue
		old = _old_values(transit.name, columns)
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"kz_transit": transit.name,
				"haydovchi_summasi": flt(old.get("oldindan_tolov")),
				"eski_ovqat_puli": flt(old.get("kunlik_ovqat_puli")),
				"sugurta_summa": flt(old.get("sugurta_summa")),
				"valyuta": old.get("valyuta"),
				"sugurta_valyutasi": old.get("valyuta"),
				"tolov_hisobi": old.get("tolov_hisobi"),
				"tannarx_je": old.get("tannarx_je"),
				"sales_invoice": transit.sales_invoice,
			}
		)
		doc.flags.migratsiya = True  # xarajat qayta yozilmaydi — eski qatorlar ko'chiriladi
		doc.flags.ignore_links = True
		doc.insert(ignore_permissions=True)
		if old.get("tannarx_je") or transit.sales_invoice:
			doc.db_set({"tannarx_je": old.get("tannarx_je"), "sales_invoice": transit.sales_invoice}, update_modified=False)
		frappe.db.sql(
			"""update `tabTannarx Harakati` set manba_doctype = %s, manba_name = %s
			where manba_doctype = 'KZ Transit' and manba_name = %s and turi in ('Kirim', 'Xarajat')""",
			(DOCTYPE, doc.name, transit.name),
		)
		moved.append(f"{transit.name} -> {doc.name}")
	after = _snapshot()
	if before != after:
		frappe.throw(_("KZ reys xarajatlarini ko'chirish tannarxni o'zgartirdi — patch to'xtatildi"))
	_drop_other_expense_doctype()
	for line in moved:
		print(f"kz_reys_xarajati_ajratish: {line}")


def _assert_no_other_expenses():
	if not frappe.db.table_exists("KZ Other Expense"):
		return
	rows = frappe.db.sql("select distinct parent from `tabKZ Other Expense` where ifnull(summa, 0) != 0", pluck=True)
	if rows:
		frappe.throw(_("KZ Transit \"Boshqa harajatlar\"da summa bor ({0}) — avval qo'lda ko'chiring").format(", ".join(rows)))


def _old_values(name, columns):
	if not columns:
		return {}
	select = ", ".join(f"`{c}`" for c in columns)
	return frappe.db.sql(f"select {select} from `tabKZ Transit` where name = %s", name, as_dict=True)[0]


def _snapshot():
	ledger = frappe.db.sql(
		"""select order_detail, turi, round(sum(summa), 2) from `tabTannarx Harakati`
		group by order_detail, turi order by order_detail, turi"""
	)
	gl = frappe.db.sql(
		"""select account, round(sum(debit - credit), 2) from `tabGL Entry`
		where is_cancelled = 0 group by account order by account"""
	)
	return (ledger, gl)


def _drop_other_expense_doctype():
	if not frappe.db.exists("DocType", "KZ Other Expense"):
		return
	if frappe.get_all("DocField", filters={"options": "KZ Other Expense", "fieldtype": "Table"}, limit=1):
		return
	frappe.delete_doc("DocType", "KZ Other Expense", ignore_missing=True, force=True)
