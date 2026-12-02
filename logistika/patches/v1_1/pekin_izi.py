# Pekin list izi (2026-12-02, mix zakaz): mavjud yuk qatorlariga (ombor qabuli, ombor harakati,
# ortish rejasi, KZ ortish, Peregruz) qaysi pekin listdan ekani yoziladi — faqat bir ma'noli
# bo'lsa: shu Order Detail + Xitoy furada bitta pekin list bo'lsa, yoki mahsulot nomi ulardan
# faqat bittasida bo'lsa. Qolganlari izsiz qoladi (LD/XEH ular uchun eski usulda ishlaydi).

import frappe

# (jadval, Xitoy fura ifodasi, qo'shimcha join)
TABLES = (
	("Warehouse Intake Item", "p.fura", "inner join `tabWarehouse Intake` p on p.name = i.parent"),
	("Ombor Harakati", "i.fura", ""),
	("KZ Ortish Rejasi Item", "i.china_truck", ""),
	("KZ Load Item", "i.china_truck", ""),
	("Peregruz Item", "ifnull(i.china_truck, p.manba_china_truck)", "inner join `tabPeregruz` p on p.name = i.parent"),
)


def execute():
	cache = {}

	def resolve(od, plate, part_name):
		if (od, plate) not in cache:
			decls = frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od, "xitoy_mashina_nomeri": plate}, pluck="name")
			cache[(od, plate)] = {
				d: set(frappe.get_all("Internal Logistics Item", filters={"parent": d, "parenttype": "Ichki Deklaratsiya"}, pluck="part_name")) for d in decls
			}
		decls = cache[(od, plate)]
		if len(decls) == 1:
			return next(iter(decls))
		hits = [d for d, parts in decls.items() if part_name in parts]
		return hits[0] if len(hits) == 1 else None

	for table, plate_expr, join in TABLES:
		if not frappe.db.has_column(table, "ichki_deklaratsiya"):
			continue
		rows = frappe.db.sql(
			f"""select i.name, i.`order`, {plate_expr} as plate, i.part_name from `tab{table}` i {join}
			where ifnull(i.ichki_deklaratsiya, '') = '' and ifnull(i.`order`, '') != '' and ifnull({plate_expr}, '') != ''""",
			as_dict=True,
		)
		for row in rows:
			decl = resolve(row.order, row.plate, row.part_name)
			if decl:
				frappe.db.sql(f"update `tab{table}` set ichki_deklaratsiya = %s where name = %s", (decl, row.name))
