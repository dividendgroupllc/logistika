# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order Detail "Umumiy" va "Xarajatlar" tablari uchun ma'lumot (2026-12-06, spec 4.2):
# xulosa kartalari, ogohlantirishlar, fura kartalari, har fura xarajati. Faqat o'qiydi.

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from logistika.erp_for_logistics import furalar
from logistika.erp_for_logistics.umumiy_fura import row_amount

PROGRESS = {furalar.REJA: 0, furalar.YOLDA: 50}


def _pekin(name):
	"""Shu Order Detail pekin listlari: fura bo'yicha joy, qatorlar soni, joyi 0 bo'lgan pekin listlar."""
	rows = frappe.db.sql(
		"""select d.name, d.xitoy_mashina_nomeri as fura, count(i.name) as qatorlar, sum(ifnull(i.total_boxes, 0)) as joy,
			sum(ifnull(i.quantity, 0)) as dona, sum(case when ifnull(i.total_boxes, 0) <= 0 then 1 else 0 end) as joysiz
		from `tabIchki Deklaratsiya` d left join `tabInternal Logistics Item` i on i.parent = d.name and i.parenttype = 'Ichki Deklaratsiya'
		where d.order_detail = %s group by d.name, d.xitoy_mashina_nomeri order by d.creation""",
		name,
		as_dict=True,
	)
	return rows


def _dispatches(od, plates):
	"""(Order'da Truck Dispatch bormi, shu Order Detail furalari ketadigan KZ furalar, KZ fura topilgan raqamlar).
	Biriktirish raqam bo'yicha (truck_dispatch.assignments): qatorsiz TD — Order'ning hamma furasi uchun;
	umumiy furada `Truck Dispatch Fura.order_detail` faqat birinchi Order Detail bo'ladi (review)."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import assignments, kz_trucks_for_plate

	if not od.order:
		return False, [], set()
	assigned = assignments(od.order)
	by_kz, covered = {}, set()
	for plate in plates:
		kz = kz_trucks_for_plate(assigned, plate)
		if kz:
			covered.add(plate)
			by_kz.update(dict.fromkeys(kz))
	tds = frappe.get_all(
		"Truck Dispatch", filters={"order": od.order, "mashina_raqami": ["in", list(by_kz) or [""]]}, fields=["name", "mashina_raqami"], order_by="creation asc"
	)
	kz = list({t.mashina_raqami: {"name": t.name, "mashina_raqami": t.mashina_raqami} for t in tds}.values())
	return bool(assigned), kz, covered


def info(name):
	from logistika.erp_for_logistics import pul

	od = frappe.get_doc("Order Detail", name)
	od.check_permission("read")
	show_costs = pul.korinadimi("Order Detail")
	rows = od.furalar
	summary = furalar.holat_summary(od.name, rows)
	pekin = _pekin(od.name)
	has_td, kz, assigned = _dispatches(od, [r.xitoy_mashina_nomeri for r in rows if r.xitoy_mashina_nomeri])
	joy_by_plate = {}
	for p in pekin:
		joy_by_plate[p.fura] = joy_by_plate.get(p.fura, 0) + flt(p.joy)

	warnings = []

	def warn(key, level, text, plates, doctype=None, ref=None, action=None):
		warnings.append({"key": key, "level": level, "text": text, "plates": plates, "doctype": doctype, "name": ref, "action": action})

	unassigned = [r.xitoy_mashina_nomeri for r in rows if r.fura_holati == furalar.OMBORDA and r.xitoy_mashina_nomeri not in assigned]
	if has_td and unassigned:
		last = frappe.get_all("Truck Dispatch", filters={"order": od.order}, pluck="name", order_by="creation desc", limit=1)
		warn("unassigned", "orange", _("{0} fura KZ furaga biriktirilmagan").format(len(unassigned)), unassigned, "Truck Dispatch", last[0] if last else None)
	no_pekin = [r.xitoy_mashina_nomeri for r in rows if not r.ichki_deklaratsiya]
	if no_pekin:
		warn("no_pekin", "red", _("{0} furaga pekin list yuklanmagan").format(len(no_pekin)), no_pekin, action="pekin")
	zero = [p for p in pekin if p.qatorlar and flt(p.joysiz)]
	if zero:
		warn("zero_joy", "red", _("Pekin listda joy 0"), [p.fura or p.name for p in zero], "Ichki Deklaratsiya", zero[0].name)
	late = [r.xitoy_mashina_nomeri for r in rows if r.kelish_sanasi and not r.fakt_kelish_sanasi and getdate(r.kelish_sanasi) < getdate(today())]
	if late:
		warn("late", "red", _("{0} fura kechikyapti").format(len(late)), late, action="furalar")

	trucks, costs = [], []
	for r in rows:
		tonna = furalar.row_load(r)[0]
		trucks.append(
			{
				"name": r.name,
				"plate": r.xitoy_mashina_nomeri,
				"holat": r.fura_holati,
				"turi": r.truck_type,
				"progress": PROGRESS.get(r.fura_holati, 100),
				"chiqdi": str(r.fakt_chiqish_sanasi) if r.fakt_chiqish_sanasi else None,
				"keldi": str(r.fakt_kelish_sanasi) if r.fakt_kelish_sanasi else None,
				"tonna": flt(tonna, 3),
				"joy": flt(joy_by_plate.get(r.xitoy_mashina_nomeri)),
			}
		)
		# Umumiy furada — shu Order Detail ulushi (tannarx/PI bilan bir xil, umumiy_fura.row_amount).
		fura_haqi, sugurta = row_amount(r, "xitoy_fura_summasi"), row_amount(r, "sugurta")
		konteyner = row_amount(r, "konteyner_summasi") if r.container else 0
		costs.append(
			{
				"name": r.name,
				"plate": r.xitoy_mashina_nomeri,
				"fura_haqi": fura_haqi,
				"sugurta": sugurta,
				"konteyner": konteyner,
				"jami": flt(fura_haqi + sugurta + konteyner, 2),
				"fura_pi": r.fura_pi,
				"pi_holat": frappe.db.get_value("Purchase Invoice", r.fura_pi, "status") if r.fura_pi else None,
			}
		)

	return {
		"cards": {
			"fura_soni": len(rows),
			"holat_xulosa": holat_text(summary),
			"fakt_tonna": flt(summary["fakt_tonna"], 3),
			"reja_tonna": flt(summary["reja_tonna"], 3),
			"pekin_yuklangan": sum(1 for r in rows if r.ichki_deklaratsiya),
			"pekin_qator": sum(int(p.qatorlar or 0) for p in pekin),
			"jami_joy": flt(summary["jami_joy"]),
			"kz_furalar": kz,
		},
		"warnings": warnings,
		"trucks": trucks,
		# Xarajatlar — faqat Order Detail pul darajasini ko'radiganlarga (2026-12-06).
		"costs": costs if show_costs else [],
		"costs_total": sum(c["jami"] for c in costs) if show_costs else 0,
		"valyuta": od.valyuta or "CNY",
		"indicator": _indicator(summary, warnings),
	}


def holat_text(summary):
	"""Saqlangan `holat_xulosa` o'zbekcha (qidiruv uchun) — ko'rsatishda foydalanuvchi tilida."""
	return _("{0} reja · {1} yo'lda · {2} omborda · {3} KZ'ga ortilgan").format(
		summary["reja_soni"], summary["yolda_soni"], summary["omborda_soni"], summary["ortilgan_soni"]
	)


def _indicator(summary, warnings):
	"""Forma tepasidagi belgi: "3 / 3 omborda" — ogohlantirish bo'lsa sariq."""
	if not summary["fura_soni"]:
		return None
	done = summary["omborda_soni"] + summary["ortilgan_soni"]
	color = "orange" if warnings else ("green" if done == summary["fura_soni"] else "blue")
	return {"text": _("{0} / {1} omborda").format(done, summary["fura_soni"]), "color": color}
