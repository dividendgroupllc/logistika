# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Sborniy zakaz (2026-12-11): yuk omborga "Egasiz yuk" bo'lib tushadi (omborchi: mahsulot, soni, tonna, rasm).
# Xodim (Egasiz yuk'ning "Egasi" qismini yozadigan rollar) unga sborniy Order Detail'ni biriktiradi — shu yuk bilan
# Warehouse Intake ochiladi va tasdiqlanadi (sana — yuk kelgan kun). Tasdiqlanganda fura PI tartibida logistika
# kompaniyasiga qarz yoziladi (yetib kelganidan keyin). Qabul bekor qilinsa — Egasiz yuk yana bo'sh.

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics import furalar

EY = "Egasiz Yuk"
WI = "Warehouse Intake"
BIRIKTIRUVCHI = ("System Manager", "Zakaz oluvchi", "Xitoy Ichki Logistikasi", "Ichki logistika bo'limi")


def _require_role():
	if not set(frappe.get_roles()) & set(BIRIKTIRUVCHI):
		raise frappe.PermissionError(_("Egasiz yuk'ka Order Detail biriktirishga ruxsat yo'q"))


def _open_row(order_detail):
	"""Sborniy Order Detail'ning (hali kelmagan) qatori; bo'lmasa — xato."""
	order = frappe.db.get_value("Order Detail", order_detail, "order")
	if not (order and frappe.db.get_value("Order", order, "sborniy_zakaz")):
		frappe.throw(_("\"{0}\" — sborniy zakaz Order Detail'i emas").format(order_detail))
	row = furalar.find_row(order_detail, order_detail)
	if not row:
		frappe.throw(_("\"{0}\" Order Detail'da logistika kompaniyasi qatori yo'q").format(order_detail))
	if row.fakt_kelish_sanasi:
		frappe.throw(_("\"{0}\" Order Detail'ning yuki allaqachon omborga kelgan ({1})").format(order_detail, row.fakt_kelish_sanasi))
	return order, row


@frappe.whitelist(methods=["POST"])
def biriktirish(egasiz_yuk, order_detail):
	_require_role()
	ey = frappe.get_doc(EY, egasiz_yuk)
	if ey.warehouse_intake:
		frappe.throw(_("Bu yuk allaqachon \"{0}\" Order Detail'ga biriktirilgan").format(ey.order_detail))
	if not ey.yuklar:
		frappe.throw(_("Egasiz yuk'da yuklar yo'q"))
	order, row = _open_row(order_detail)
	if not row.omborga_korinsin:
		frappe.db.set_value(row.doctype, row.name, "omborga_korinsin", 1, update_modified=False)
	wi = frappe.get_doc(
		{
			"doctype": WI,
			"fura": order_detail,
			"sana": ey.sana,
			"ombor": ey.ombor,
			"items": [
				{
					"order": order_detail,
					"part_name": r.mahsulot or _("Yuk"),
					"quantity": flt(r.soni),
					"fakt_qty": flt(r.soni),
					"net_weight": flt(r.tonna) * 1000,
				}
				for r in ey.yuklar
			],
			"rasmlar": [{"bosqich": "Yuk kelgan", "rasm": r.rasm} for r in ey.yuklar if r.rasm],
		}
	)
	wi.flags.egasiz_yuk = True
	wi.flags.ignore_permissions = True
	wi.insert()
	wi.submit()
	ey.update({"order": order, "order_detail": order_detail, "warehouse_intake": wi.name, "kliyent": None})
	ey.flags.ignore_permissions = True
	ey.save()
	return {"warehouse_intake": wi.name}


def on_intake_cancel(wi):
	"""Qabul bekor qilindi — Egasiz yuk yana biriktirilmagan (boshqa Order Detail'ga ham biriktirsa bo'ladi)."""
	for name in frappe.get_all(EY, filters={"warehouse_intake": wi.name}, pluck="name"):
		frappe.db.set_value(EY, name, {"warehouse_intake": None, "order_detail": None})


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def sborniy_order_details(doctype, txt, searchfield, start, page_len, filters):
	"""Biriktirish oynasi: yuki hali kelmagan sborniy zakaz Order Detail'lari."""
	_require_role()
	return frappe.db.sql(
		"""select od.name, od.kliyent, f.kelish_sanasi from `tabOrder Detail` od
		inner join `tabOrder` o on o.name = od.`order` and o.docstatus = 1 and o.sborniy_zakaz = 1
		inner join `tabOrder Detail Fura` f on f.parent = od.name and f.parenttype = 'Order Detail'
			and f.xitoy_mashina_nomeri = od.name and f.fakt_kelish_sanasi is null
		where (od.name like %(txt)s or od.kliyent like %(txt)s)
		order by f.kelish_sanasi is null, f.kelish_sanasi, od.name
		limit %(start)s, %(page_len)s""",
		{"txt": f"%{txt or ''}%", "start": int(start or 0), "page_len": int(page_len or 20)},
	)
