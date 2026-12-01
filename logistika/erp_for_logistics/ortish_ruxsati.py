# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ortishga ruxsat (2026-12-01): Ombor Holati sahifasida joriy qoldiq mijoz va tovar bo'yicha
# (qoldiq, kub, tonna). Logistika Settings'da tanlangan foydalanuvchi har mijoz qatorida
# "Ortishga ruxsat" belgisini qo'yadi/oladi — bir bosishda shu mijozning omborda turgan hamma
# yuki (Order Detail "ortishga_ruxsat"). Ruxsat yo'q yuk uchun KZ fura qidirilmaydi: Truck
# Dispatch, ortish rejasi va ortish uni ko'rmaydi.

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt

FIELD = "ortishga_ruxsat"


def can_edit(user=None):
	user = user or frappe.session.user
	return user == frappe.db.get_single_value("Logistika Settings", "ortish_ruxsat_foydalanuvchi") or "System Manager" in frappe.get_roles(user)


def blocked(order_details):
	"""Ruxsat berilmagan Order Detail'lar (to'plam)."""
	if not order_details:
		return set()
	return set(frappe.get_all("Order Detail", filters={"name": ["in", list(order_details)], FIELD: 0}, pluck="name"))


def _stock(ombor=None):
	condition = "and h.ombor = %(ombor)s" if ombor else ""
	return frappe.db.sql(
		f"""select od.kliyent, h.`order` as od, h.part_name,
			sum(if(h.harakat_turi = 'Kirim', h.miqdor, -h.miqdor)) as qoldiq,
			sum(if(h.harakat_turi = 'Kirim', h.kub, -h.kub)) as kub,
			sum(if(h.harakat_turi = 'Kirim', h.tonna, -h.tonna)) as tonna
		from `tabOmbor Harakati` h inner join `tabOrder Detail` od on od.name = h.`order`
		where 1 = 1 {condition}
		group by od.kliyent, h.`order`, h.part_name
		having qoldiq > 0.000001""",
		{"ombor": ombor},
		as_dict=True,
	)


def client_stock(ombor=None):
	"""[{kliyent, ruxsat, qoldiq, kub, tonna, tovarlar: [{part_name, qoldiq, kub, tonna}]}]."""
	rows = _stock(ombor)
	no = blocked({r.od for r in rows})
	clients = {}
	for r in rows:
		c = clients.setdefault(r.kliyent or "", {"kliyent": r.kliyent or "", "ods": set(), "items": defaultdict(lambda: [0, 0, 0])})
		c["ods"].add(r.od)
		item = c["items"][r.part_name or ""]
		item[0] += flt(r.qoldiq)
		item[1] += flt(r.kub)
		item[2] += flt(r.tonna)
	out = []
	for c in sorted(clients.values(), key=lambda x: x["kliyent"]):
		items = [
			{"part_name": name, "qoldiq": flt(v[0], 3), "kub": flt(v[1], 3), "tonna": flt(v[2], 3)} for name, v in sorted(c["items"].items())
		]
		out.append(
			{
				"kliyent": c["kliyent"],
				"ruxsat": not (c["ods"] & no),
				"qoldiq": flt(sum(i["qoldiq"] for i in items), 3),
				"kub": flt(sum(i["kub"] for i in items), 3),
				"tonna": flt(sum(i["tonna"] for i in items), 3),
				"tovarlar": items,
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def set_client_permission(kliyent, ruxsat):
	"""Mijozning omborda turgan hamma yukiga ortish ruxsati (bir bosishda)."""
	if not can_edit():
		raise frappe.PermissionError(_("Ortishga ruxsatni faqat Logistika Settings'da tanlangan foydalanuvchi belgilaydi"))
	ods = {r.od for r in _stock() if (r.kliyent or "") == (kliyent or "")}
	value = 1 if cint(ruxsat) else 0
	for od in ods:
		if cint(frappe.db.get_value("Order Detail", od, FIELD)) != value:
			frappe.db.set_value("Order Detail", od, FIELD, value)
			frappe.get_doc("Order Detail", od).add_comment(
				"Info", _("Ortishga ruxsat berildi") if value else _("Ortishga ruxsat olib qo'yildi")
			)
	return {"kliyent": kliyent, "ruxsat": value, "count": len(ods)}
