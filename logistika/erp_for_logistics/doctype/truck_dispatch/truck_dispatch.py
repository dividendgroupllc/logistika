# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

# Truck Dispatch — KZ fura (haydovchi, mashina) mijoz Order'iga qo'yiladi. 2026-11-30: "Xitoy
# furalar" jadvalida aniq Xitoy furalarga biriktiriladi (sig'imga qarab tanlash, to'lish foizi);
# jadval bo'sh bo'lsa — Order'ga umumiy (boshqa KZ furaga biriktirilmagan Xitoy furalar uchun).
# Formada Order'ning barcha yuklari (yo'lda yoki omborda) — fura yuk kelmasdan oldin ham qo'yiladi.

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from logistika.erp_for_logistics import furalar, sana_tartibi
from logistika.erp_for_logistics.api import assert_no_duplicate_document
from logistika.erp_for_logistics.pipeline_status import advance_order_detail_status

HOLAT = {0: "Zavodda", 1: "Yo'lda", 2: "Omborda", 6: "Yetkazilgan"}


MAX_RASM = 10  # hujjat rasmlari (2026-12-14)


class TruckDispatch(Document):
	def validate(self):
		self.validate_rasmlar()
		if self.ortish_rejasi:  # 2026-12-09: mashina rejaga — Order va Xitoy furalar rejadan
			from logistika.erp_for_logistics import kz_reja

			kz_reja.prepare_dispatch(self)
		if self.mashina_raqami:
			assert_no_duplicate_document(self, ["order", "mashina_raqami"], "Bu Order va KZ fura uchun Truck Dispatch")
		sana_tartibi.truck_dispatch(self)
		self.validate_truck_type()
		self.set_assigned_trucks()
		self.set_china_truck()
		if self.haydovchi_ismi and (self.is_new() or self.has_value_changed("haydovchi_ismi")):
			group = frappe.db.get_single_value("Logistika Settings", "kz_haydovchi_supplier_group")
			if group and frappe.db.get_value("Supplier", self.haydovchi_ismi, "supplier_group") != group:
				frappe.throw(_('"Haydovchi" "{0}" guruhidan bo\'lishi kerak').format(group))

	def validate_rasmlar(self):
		if len(self.get("hujjat_rasmlari") or []) > MAX_RASM:
			frappe.throw(_("Hujjat rasmlari {0} tadan ko'p bo'lmasin").format(MAX_RASM))

	def validate_truck_type(self):
		"""KZ fura turi faqat KZ Truck Type'laridan (2026-12-07). Eski hujjatlardagi tur o'zgarmasa — tegilmaydi."""
		if not self.truck_type or not (self.is_new() or self.has_value_changed("truck_type")):
			return
		if frappe.db.get_value("Truck Type", self.truck_type, "davlat") != "KZ":
			frappe.throw(_("Truck type \"{0}\" KZ furasi emas — KZ turini tanlang").format(self.truck_type))

	def _order_details(self):
		return frappe.get_all("Order Detail", filters={"order": self.order}, pluck="name", order_by="name asc") if self.order else []

	def set_assigned_trucks(self):
		"""Biriktirilgan Xitoy furalar: shu Order'niki bo'lishi, takrorlanmasligi; har biriga
		yuk (tonna/kub) va KZ furaning to'lish foizi."""
		rows = self.get("xitoy_furalar") or []
		own = order_plates(self.order)
		seen = set()
		for row in rows:
			row.china_truck = (row.china_truck or "").strip()
			if row.china_truck in seen:
				frappe.throw(_('"{0}" furasi jadvalda ikki marta').format(row.china_truck))
			seen.add(row.china_truck)
			if row.china_truck not in own:
				frappe.throw(_('"{0}" — "{1}" Order\'ining Xitoy furasi emas').format(row.china_truck, self.order))
			info = own[row.china_truck]
			row.order_detail = info["order_details"][0]
			row.tonna, row.kub = info["tonna"], info["kub"]
		if self.ortish_rejasi:
			# 2026-12-12 (prod TD-2026-00051: 213%, rejada 47%): rejaga bog'langan mashina — to'lish rejadagi yukdan
			# (Xitoy furaning rejaga olingan qismi), butun Xitoy fura yuki va boshqa mijozlarning hamma furasi emas.
			from logistika.erp_for_logistics import kz_reja

			plan_own, total_t, total_k = kz_reja.plan_load(self.ortish_rejasi, self.order)
			for row in rows:
				if row.china_truck in plan_own:
					row.tonna, row.kub = (flt(v, 3) for v in plan_own[row.china_truck])
			own_t, own_k = sum(t for t, _k in plan_own.values()), sum(k for _t, k in plan_own.values())
			self.boshqa_mijozlar_tonna, self.boshqa_mijozlar_kub = flt(total_t - own_t, 3), flt(total_k - own_k, 3)
		else:
			# Bitta KZ furada bir nechta mijoz (2026-12-01) — to'lish hammasi bo'yicha.
			self.boshqa_mijozlar_tonna, self.boshqa_mijozlar_kub = other_clients_load(self.mashina_raqami, self.order)
			own_t, own_k = sum(flt(r.tonna) for r in rows), sum(flt(r.kub) for r in rows)
			total_t, total_k = own_t + flt(self.boshqa_mijozlar_tonna), own_k + flt(self.boshqa_mijozlar_kub)
		self.toldirish_foiz = _percent(total_t, self.tonna) if total_t else 0
		self.toldirish_kub_foiz = _percent(total_k, self.kub) if total_k else 0
		if flt(self.toldirish_foiz) > 100 or flt(self.toldirish_kub_foiz) > 100:
			frappe.msgprint(
				_("KZ fura sig'imidan oshdi: tonna {0}%, kub {1}%").format(flt(self.toldirish_foiz, 1), flt(self.toldirish_kub_foiz, 1)),
				indicator="orange",
				alert=True,
			)

	def set_china_truck(self):
		"""Biriktirilgan (bo'lmasa Order'ning barcha) Xitoy furalari va omborga eng kech kelish
		sanasi (fakt, bo'lmasa reja)."""
		details = self._order_details()
		if not details:
			return
		rows = frappe.get_all(
			furalar.CHILD,
			filters={"parent": ["in", details], "parenttype": "Order Detail"},
			fields=["xitoy_mashina_nomeri", "fakt_kelish_sanasi", "kelish_sanasi"],
			order_by="parent asc, idx asc",
		)
		assigned = [r.china_truck for r in self.get("xitoy_furalar") or []]
		if assigned:
			rows = [r for r in rows if r.xitoy_mashina_nomeri in assigned]
		self.china_truck = ", ".join(dict.fromkeys(r.xitoy_mashina_nomeri for r in rows if r.xitoy_mashina_nomeri))
		dates = [r.fakt_kelish_sanasi or r.kelish_sanasi for r in rows if r.fakt_kelish_sanasi or r.kelish_sanasi]
		if dates and not self.china_arrival:
			self.china_arrival = max(dates)

	def on_update(self):
		# KZ fura qo'yilganda Order'ning hali Xitoyda turgan yuklari "Подготовка фура КЗ"ga o'tadi
		# (advance faqat oldinga suradi — omborda/ortilganlar o'zgarmaydi).
		if self.order and self.mashina_raqami:
			advance_order_detail_status(self._order_details(), "Подготовка фура КЗ")
		from logistika.erp_for_logistics import bosqich_xabar

		bosqich_xabar.on_kz_truck_assigned(self)
		if self.ortish_rejasi and not self.flags.from_plan:
			from logistika.erp_for_logistics import kz_reja

			kz_reja.attach_dispatch(self)


@frappe.whitelist()
def order_cargo(order):
	"""Order'ning barcha yuklari — Truck Dispatch formasida ko'rsatish uchun."""
	from logistika.mini_app.stages import customer_stage

	if not order:
		return []
	frappe.has_permission("Order", "read", doc=order, throw=True)
	result = []
	for od in frappe.get_all("Order Detail", filters={"order": order}, fields=["name", "status"], order_by="name asc"):
		rows = frappe.get_all(
			furalar.CHILD,
			filters={"parent": od.name, "parenttype": "Order Detail"},
			fields=["xitoy_mashina_nomeri", "fakt_chiqish_sanasi", "taxminiy_tonna", "taxminiy_kub", "fakt_tonna", "fakt_kub"],
			order_by="idx asc",
		)
		stage = customer_stage(od.status, any(r.fakt_chiqish_sanasi for r in rows))
		loads = [furalar.row_load(r) for r in rows]
		result.append(
			{
				"order_detail": od.name,
				"holat": HOLAT.get(stage, "Yuklangan"),
				"status": od.status,
				"furalar": ", ".join(r.xitoy_mashina_nomeri for r in rows if r.xitoy_mashina_nomeri),
				"tonna": flt(sum(t for t, _k in loads), 3),
				"kub": flt(sum(k for _t, k in loads), 3),
			}
		)
	return result


def _percent(value, capacity):
	return flt(flt(value) / flt(capacity) * 100, 1) if flt(capacity) > 0 else 0


def order_plates(order):
	"""{Xitoy fura: {order_details, tonna, kub}} — Order'ning barcha Xitoy furalari (bitta fura
	bir nechta Order Detail yukini olib kelishi mumkin — yuk yig'iladi)."""
	if not order:
		return {}
	# Ortishga ruxsat berilmagan yuk (Ombor Holati, 2026-12-01) uchun KZ fura qidirilmaydi.
	ods = frappe.get_all("Order Detail", filters={"order": order, "ortishga_ruxsat": 1}, pluck="name", order_by="name asc")
	out = {}
	for r in frappe.get_all(
		furalar.CHILD,
		filters={"parent": ["in", ods or [""]], "parenttype": "Order Detail"},
		fields=["parent", "xitoy_mashina_nomeri", "taxminiy_tonna", "taxminiy_kub", "fakt_tonna", "fakt_kub"],
		order_by="parent asc, idx asc",
	):
		if not r.xitoy_mashina_nomeri:
			continue
		info = out.setdefault(r.xitoy_mashina_nomeri, {"order_details": [], "tonna": 0, "kub": 0})
		tonna, kub = furalar.row_load(r)
		info["order_details"].append(r.parent)
		info["tonna"] = flt(info["tonna"] + tonna, 3)
		info["kub"] = flt(info["kub"] + kub, 3)
	return out


def assignments(order):
	"""{KZ fura: [Xitoy furalar] yoki None (umumiy)} — Order'ning Truck Dispatch'lari."""
	out = {}
	for td in frappe.get_all(
		"Truck Dispatch", filters={"order": order, "mashina_raqami": ["is", "set"]}, fields=["name", "mashina_raqami"], order_by="creation asc"
	):
		plates = frappe.get_all(
			"Truck Dispatch Fura", filters={"parent": td.name, "parenttype": "Truck Dispatch"}, pluck="china_truck", order_by="idx asc"
		)
		out[td.mashina_raqami] = plates or None
	return out


def kz_trucks_for_plate(assigned, plate):
	"""Xitoy fura qaysi KZ furalarga: aniq biriktirilgan bo'lsa — o'shalar, bo'lmasa umumiylar."""
	explicit = [kz for kz, plates in assigned.items() if plates and plate in plates]
	return explicit or [kz for kz, plates in assigned.items() if plates is None]


def plates_for(order, kz_truck):
	"""[(Order Detail, Xitoy fura)] — shu KZ furaga ketadigan yuklar manbasi."""
	assigned = assignments(order)
	return [
		(od, plate)
		for plate, info in order_plates(order).items()
		if kz_truck in kz_trucks_for_plate(assigned, plate)
		for od in info["order_details"]
	]


def _loaded_plates(order):
	ods = frappe.get_all("Order Detail", filters={"order": order}, pluck="name")
	if not ods:
		return set()
	return set(
		frappe.db.sql_list(
			"""select li.china_truck from `tabKZ Load Item` li inner join `tabKZ Truck Loading` l on l.name = li.parent
			where l.docstatus = 1 and li.`order` in %(ods)s and li.fakt_ortilgan > 0
			union select pi.china_truck from `tabPeregruz Item` pi inner join `tabPeregruz` p on p.name = pi.parent
			where p.docstatus = 1 and pi.`order` in %(ods)s and pi.fakt_transload > 0""",
			{"ods": tuple(ods)},
		)
	)


@frappe.whitelist()
def china_trucks(order, current=None):
	"""Truck Dispatch formasi uchun: Order'ning Xitoy furalari — yuki, boshqa KZ furaga
	biriktirilganmi ("band") va allaqachon ortilganmi."""
	if not order:
		return []
	frappe.has_permission("Order", "read", doc=order, throw=True)
	from logistika.erp_for_logistics.ombor_ledger import stock_rows

	own = frappe.db.get_value("Truck Dispatch", current, "mashina_raqami") if current else None
	assigned = {kz: plates for kz, plates in assignments(order).items() if kz != own}
	loaded = _loaded_plates(order)
	plates = order_plates(order)
	# Bo'lib ortish (2026-12-03): qisman ortilgan fura — omborda qolgani bilan yana biriktiriladi;
	# boshqa KZ furaga biriktirilgani ham (bir fura yuki ikki KZ furaga) — faqat ogohlantirish.
	remain = {}
	for r in stock_rows(list({od for info in plates.values() for od in info["order_details"]})):
		t, k = remain.get(r.fura, (0, 0))
		remain[r.fura] = (t + flt(r.tonna), k + flt(r.kub))
	out = []
	for plate, info in plates.items():
		band = [kz for kz, p in assigned.items() if p and plate in p]
		left = remain.get(plate)
		partly = plate in loaded and bool(left) and left[0] > 1e-6
		out.append(
			{
				"plate": plate,
				"order_details": info["order_details"],
				"tonna": flt(left[0], 3) if partly else info["tonna"],
				"kub": flt(left[1], 3) if partly else info["kub"],
				"band": band,
				"bolinadi": bool(band),
				"qisman": partly,
				"ortilgan": plate in loaded and not partly,
			}
		)
	return out


def other_clients_load(kz_truck, order):
	"""Shu KZ furaga (joriy reysda) qo'yilgan BOSHQA mijozlar yuki (tonna, kub): Xitoy furalari
	biriktirilgan bo'lsa — o'shalar, bo'lmasa Order'ning hali ortilmagan hamma furalari."""
	from logistika.erp_for_logistics import kz_fura

	if not kz_truck:
		return 0, 0
	tonna = kub = 0
	for other in kz_fura.active_orders(kz_truck):
		if other == order:
			continue
		plates = order_plates(other)
		chosen = assignments(other).get(kz_truck) or [p for p in plates if p not in _loaded_plates(other)]
		for plate in chosen:
			if plate in plates:
				tonna += flt(plates[plate]["tonna"])
				kub += flt(plates[plate]["kub"])
	return flt(tonna, 3), flt(kub, 3)


@frappe.whitelist()
def suggest_china_trucks(order, tonna, kub=0, current=None, kz_truck=None):
	"""KZ fura sig'imiga (tonna, berilsa kub ham; shu furadagi boshqa mijozlar yuki ayirib)
	sig'adigan, boshqa KZ furaga biriktirilmagan va hali ortilmagan Xitoy furalar — Order'dagi
	tartibda, birin-ketin."""
	frappe.has_permission("Truck Dispatch", "read", throw=True)
	kz_truck = kz_truck or (frappe.db.get_value("Truck Dispatch", current, "mashina_raqami") if current else None)
	other_t, other_k = other_clients_load(kz_truck, order)
	tonna, kub = flt(tonna) - other_t, (flt(kub) - other_k if flt(kub) else 0)
	picked, total_t, total_k = [], 0, 0
	for truck in china_trucks(order, current):
		if truck["band"] or truck["ortilgan"]:
			continue
		if total_t + truck["tonna"] > tonna + 1e-6 or (kub and total_k + truck["kub"] > kub + 1e-6):
			continue
		picked.append(truck["plate"])
		total_t += truck["tonna"]
		total_k += truck["kub"]
	return picked
