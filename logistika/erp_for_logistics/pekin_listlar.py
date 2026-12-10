# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Pekin listlar sahifasi (2026-12-10) — Ichki logistika bo'limi xodimi uchun: Order Detail bo'yicha
# guruhlangan (Akfalight-4 · Akfalight · 1 fura); bosilsa — har fura va unga yuklangan pekin listlar
# (zavod, raqam, qatorlar, joy, tonna, kub). "Faol" — furasi hali yo'lda (Reja / Yo'lda) yoki pekin
# listsiz furasi bor Order Detail'lar. Yangi pekin list Order Detail'dagi "📦 Pekin list yuklash"
# oynasidan (sahifadan shu furaga ochiladi).

import frappe
from frappe import _
from frappe.utils import cstr, flt

from logistika.erp_for_logistics import rol_cheklov

ID = "Ichki Deklaratsiya"
ITEM = "Internal Logistics Item"
FURA = "Order Detail Fura"
ON_WAY = ("Reja", "Yo'lda")
LIMIT = 300


def _pekin_lists(od_names):
	if not od_names:
		return [], {}
	docs = frappe.get_all(
		ID,
		filters={"order_detail": ["in", od_names]},
		fields=["name", "order_detail", "xitoy_mashina_nomeri", "xitoy_postavshik", "pekin_raqami", "jami_tonna", "jami_kub", "creation"],
		order_by="creation asc",
	)
	sums = {}
	if docs:
		for parent, qatorlar, joy, dona in frappe.db.sql(
			f"""select parent, count(*), sum(total_boxes), sum(quantity) from `tab{ITEM}`
			where parenttype = %(dt)s and parent in %(names)s group by parent""",
			{"dt": ID, "names": tuple(d.name for d in docs)},
		):
			sums[parent] = (qatorlar, flt(joy), flt(dona))
	return docs, sums


@frappe.whitelist()
def get_data(qidiruv=None, holat="faol"):
	if not frappe.has_permission(ID, "read"):
		raise frappe.PermissionError(_("Pekin listlarni ko'rish huquqingiz yo'q"))
	furalar = frappe.db.sql(
		f"""select f.parent, f.xitoy_mashina_nomeri as fura, ifnull(f.fura_holati, '') as holat
		from `tab{FURA}` f inner join `tabOrder Detail` od on od.name = f.parent
		where f.parenttype = 'Order Detail' and ifnull(f.xitoy_mashina_nomeri, '') != ''
		order by od.creation desc, f.idx asc""",
		as_dict=True,
	)
	by_od = {}
	for f in furalar:
		by_od.setdefault(f.parent, []).append(f)
	ods = {
		d.name: d
		for d in frappe.get_all(
			"Order Detail", filters={"name": ["in", list(by_od) or [""]]}, fields=["name", "title", "order", "kliyent", "creation"]
		)
	}
	docs, sums = _pekin_lists(list(by_od))
	lists = {}
	for d in docs:
		qatorlar, joy, dona = sums.get(d.name, (0, 0, 0))
		lists.setdefault((d.order_detail, d.xitoy_mashina_nomeri), []).append(
			{
				"name": d.name,
				"zavod": d.xitoy_postavshik,
				"raqam": d.pekin_raqami or "",
				"qatorlar": qatorlar,
				"joy": joy,
				"dona": dona,
				"tonna": flt(d.jami_tonna, 3),
				"kub": flt(d.jami_kub, 3),
				"vaqt": d.creation,
			}
		)
	q = cstr(qidiruv).strip().lower()
	groups = []
	for name, rows in by_od.items():
		od = ods.get(name)
		if not od:
			continue
		trucks = []
		for f in rows:
			pekin = lists.get((name, f.fura), [])
			trucks.append(
				{
					"fura": f.fura,
					"holat": f.holat or "Reja",
					"pekin": pekin,
					"tonna": flt(sum(p["tonna"] for p in pekin), 3),
					"kub": flt(sum(p["kub"] for p in pekin), 3),
				}
			)
		live = [t for t in trucks if t["holat"] != "Bekor"]
		bosh = sum(1 for t in live if not t["pekin"])
		if holat != "hammasi" and not (bosh or any(t["holat"] in ON_WAY for t in live)):
			continue
		if q:
			text = " ".join(
				[name, od.title or "", od.order or "", od.kliyent or ""]
				+ [t["fura"] for t in trucks]
				+ [f"{p['zavod'] or ''} {p['raqam']}" for t in trucks for p in t["pekin"]]
			).lower()
			if q not in text:
				continue
		vaqtlar = [p["vaqt"] for t in trucks for p in t["pekin"]]
		groups.append(
			{
				"order_detail": name,
				"title": od.title or name,
				"order": od.order,
				"kliyent": od.kliyent,
				"furalar": trucks,
				"pekin_soni": sum(len(t["pekin"]) for t in trucks),
				"bosh_furalar": bosh,
				"tonna": flt(sum(t["tonna"] for t in trucks), 3),
				"kub": flt(sum(t["kub"] for t in trucks), 3),
				"oxirgi": max(vaqtlar + [od.creation]),
			}
		)
	# Pekin listsiz furasi borlari tepada, keyin — oxirgi yuklangan pekin list bo'yicha.
	groups.sort(key=lambda g: (g["bosh_furalar"] > 0, g["oxirgi"]), reverse=True)
	for g in groups:
		g.pop("oxirgi")
	return {"groups": groups[:LIMIT], "jami": len(groups), "pekin_yuklash": rol_cheklov.flags()["pekin_yuklash"]}
