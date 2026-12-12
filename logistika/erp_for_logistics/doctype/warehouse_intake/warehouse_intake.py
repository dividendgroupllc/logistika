# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from logistika.erp_for_logistics import bosqich_xabar, furalar, ombor_ledger, ombor_tarozi, ombor_xizmat, sana_tartibi, tannarx, xodimlar
from logistika.erp_for_logistics import xarajat_guruhlari as xg


class WarehouseIntake(Document):
	def before_validate(self):
		# 2026-11-30: xodim — hujjatni yaratgan foydalanuvchi ("foydalanuvchi"); Employee ixtiyoriy.
		xodimlar.fill_employee(self, "tushirgan_xodim")

	def validate(self):
		# Faqat yo'ldagi (hali omborga kelmagan) va "Omborchiga ko'rinsin" belgisi qo'yilgan
		# Order Detail furasini qabul qilish mumkin.
		if (self.is_new() or self.has_value_changed("fura")) and self.fura not in furalar.plates(on_road=True, for_warehouse=True):
			frappe.throw(
				_("\"{0}\" — yo'ldagi, \"Omborchiga ko'rinsin\" belgisi qo'yilgan fura emas (yoki u allaqachon omborga kelgan).").format(
					self.fura
				)
			)
		self.set_ombor()
		self.fill_factory_rows()
		self.compute_farq()
		ombor_xizmat.apply_defaults(self)
		ombor_tarozi.validate_intake(self)
		sana_tartibi.warehouse_intake(self)
		self.validate_costs()
		for row in self.items:
			if row.order and not furalar.find_row(row.order, self.fura):
				frappe.throw(
					_("{0}-qator: \"{1}\" Order Detail \"{2}\" furasiga tegishli emas.").format(
						row.idx, row.order, self.fura
					)
				)

	def before_submit(self):
		self.validate_received()

	def validate_received(self):
		"""Joy — asosiy birlik (2026-12-05): pekin listda joyi yo'q qatorga fakt kiritilmasa yoki hech
		narsa qabul qilinmasa tasdiqlanmaydi (aks holda yuk omborga jim 0 bo'lib kirardi).
		2026-12-11: pekin listdan farq qilsa ham birorta qatorda 0 (yoki manfiy) joy qabul qilinmaydi —
		haqiqatda kelgan son yoziladi; umuman kelmagan mahsulot qatori o'chiriladi."""
		for row in self.items:
			if not flt(row.quantity) and not flt(row.fakt_qty):
				frappe.throw(_("{0}-qator: pekin listda joy yo'q — fakt joyni kiriting").format(row.idx))
			if flt(row.fakt_qty) <= 0:
				frappe.throw(
					_("{0}-qator ({1}): fakt joy 0 bo'lishi mumkin emas. Haqiqatda kelgan joy sonini kiriting (pekin listdan farq qilsa ham); umuman kelmagan bo'lsa — qatorni o'chiring.").format(
						row.idx, row.part_name or row.order
					)
				)
		if self.items and not any(flt(row.fakt_qty) > 0 for row in self.items):
			frappe.throw(_("Hech qanday yuk qabul qilinmadi — fakt joylarni kiriting"))

	def validate_costs(self):
		for row in self.tushirish_xarajatlari:
			if row.harajat_turi:
				xg.assert_in_group(row.harajat_turi, "tushirish")
		ombor_xizmat.set_cost_flag(self)

	def before_update_after_submit(self):
		# Xarajatni Xitoy ichki logistikasi submitdan keyin kiritadi (2026-11-30).
		self.validate_costs()

	def on_update_after_submit(self):
		tannarx.sync_ombor_costs(self)

	def set_ombor(self):
		"""Ombor — Order Detail'dan (2026-11-25): yuk belgilangan omborga tushadi."""
		ods = self._order_details() or furalar.order_details_on_plate(self.fura, on_road=True)
		omborlar = {o for o in (frappe.db.get_value("Order Detail", od, "ombor") for od in ods) if o}
		if len(omborlar) > 1:
			frappe.throw(_("Bu furadagi yuklar har xil omborlarga belgilangan: {0}").format(", ".join(sorted(omborlar))))
		if omborlar:
			self.ombor = omborlar.pop()

	def fill_factory_rows(self):
		"""Zavod o'zi olib kelgan yuk (2026-12-09, Order "zavod_yetkazadi"): pekin list yo'q — reja =
		fakt joy (kamomad yo'q), tonna — tarozidan (kirish − chiqish), joy ulushiga qarab."""
		rows = [r for r in self.items if r.order and not r.ichki_deklaratsiya and _factory_delivered(r.order)]
		if not rows:
			return
		weighed = flt(self.kirish_vazni) - flt(self.chiqish_vazni) if flt(self.kirish_vazni) > flt(self.chiqish_vazni) > 0 else 0
		places = sum(flt(r.fakt_qty) for r in rows)
		for r in rows:
			r.quantity = r.total_boxes = flt(r.fakt_qty)
			r.net_weight = flt(weighed * 1000 * flt(r.fakt_qty) / places, 3) if places else 0

	def compute_farq(self):
		"""Farq = fakt − reja; birorta qatorda kam kelgan bo'lsa holati "Nedostatka"."""
		for row in self.items:
			row.farq = flt(row.fakt_qty) - flt(row.quantity)
		if self.items:
			self.holati = "Nedostatka" if any(flt(row.farq) < 0 for row in self.items) else "To'liq"

	def _order_details(self):
		return list({row.order for row in self.items if row.order})

	def on_submit(self):
		# Avval ombor yozuvi (qabul qilingan tonna), keyin "keldi" — fura xarajati shu tonnaga
		# qarab aktivga yoziladi (yetkazilgan deb xarajatga o'tib ketmasin).
		ombor_ledger.sync_warehouse_intake_ledger(self)
		furalar.mark_arrived(self._order_details(), self.fura, self.sana)
		ombor_ledger.advance_warehouse_intake_status(self)
		tannarx.on_warehouse_intake_submit(self)
		bosqich_xabar.on_warehouse_intake(self)

	def on_cancel(self):
		furalar.unmark_arrived(self._order_details(), self.fura, self.sana, self)
		from logistika.erp_for_logistics import egasiz_yuk_biriktirish

		egasiz_yuk_biriktirish.on_intake_cancel(self)
		tannarx.on_source_cancel(self)
		ombor_ledger.delete_ledger_for_document(self.doctype, self.name)

	def on_trash(self):
		ombor_ledger.delete_ledger_for_document(self.doctype, self.name)
		tannarx.release_source_ledger(self)


def _factory_delivered(order_detail):
	order = frappe.db.get_value("Order Detail", order_detail, "order")
	return bool(order and frappe.db.get_value("Order", order, "zavod_yetkazadi"))


@frappe.whitelist()
def fura_qidiruv(q):
	"""Ro'yxatdagi "Xitoy fura" filtri (2026-12-12): matn bilan topilgan fura raqamlari — raqamning bir qismi
	yoki haydovchi kartasining nomi (oxirgi paytda raqam karta nomiga yozilgan, fura qatorida esa kartadagi
	raqam turadi)."""
	if not frappe.has_permission("Warehouse Intake", "read"):
		frappe.throw(_("Ruxsat yo'q"), frappe.PermissionError)
	q = (q or "").strip()
	if not q:
		return []
	likes = {f"%{v}%" for v in (q, q.replace(" ", "").replace("-", "")) if v}
	plates = set()
	for like in likes:
		plates.update(frappe.get_all("Warehouse Intake", filters={"fura": ["like", like]}, pluck="fura", distinct=True))
	group = frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")
	cards = frappe.get_all(
		"Supplier",
		filters={"supplier_group": group} if group else {},
		or_filters=[["name", "like", f"%{q}%"], ["supplier_name", "like", f"%{q}%"]],
		fields=["name", "xitoy_mashina_nomeri"],
		limit=200,
	)
	plates.update(c.xitoy_mashina_nomeri for c in cards)
	if cards:
		plates.update(
			frappe.get_all(
				"Order Detail Fura", filters={"xitoy_haydovchi": ["in", [c.name for c in cards]]}, pluck="xitoy_mashina_nomeri", distinct=True
			)
		)
	return sorted(p for p in plates if p)
