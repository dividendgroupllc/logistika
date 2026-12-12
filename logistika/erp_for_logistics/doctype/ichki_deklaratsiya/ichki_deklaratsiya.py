# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Ichki Deklaratsiya — Order Detail'ning har bir furasi (Furalar jadvali qatori) uchun
# bitta: pekin list (shu furadagi yukning haqiqiy tonna/kubi shundan) va ichki deklaratsiya
# (hujjat, kim to'ladi; summa — Logistika Settings'da). Jami tonna va kub fura qatoriga
# ("Fakt tonna"/"Fakt kub") yoziladi — sig'im, ombor, Peregruz va kuzatuv shu qiymatlardan
# foydalanadi. "Kim to'ladi" — shu Order'ning mijozi yoki Xitoy postavshigi; deklaratsiyani
# o'sha tomon o'zi to'laydi, shuning uchun bizda buxgalteriya yozuvi yo'q.
# 2026-12-01: bitta furada bir nechta zavod yuki — pekin list fura + zavod bo'yicha alohida;
# fura qatoridagi fakt tonna/kub — shu furadagi hamma pekin listlar yig'indisi.

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from logistika.erp_for_logistics import furalar
from logistika.erp_for_logistics.doctype.order_detail.order_detail import compute_pekin_totals, validate_capacity

CLEARED = {"fakt_tonna": 0, "fakt_kub": 0, "ichki_deklaratsiya": None}


class IchkiDeklaratsiya(Document):
	def validate(self):
		from logistika.erp_for_logistics import zavodlar

		self.validate_fura()
		self.validate_mix_upload()
		self.validate_zavod_fixed()
		self.validate_joy()
		zavodlar.sync_declaration(self)
		self.validate_unique()
		compute_pekin_totals(self)
		order_detail = frappe.get_doc("Order Detail", self.order_detail)
		others = _totals(self.order_detail, self.xitoy_mashina_nomeri, exclude=self.name)
		for row in order_detail.furalar:
			if row.xitoy_mashina_nomeri == self.xitoy_mashina_nomeri:
				row.fakt_tonna = flt(others[0] + flt(self.jami_tonna), 3)
				row.fakt_kub = flt(others[1] + flt(self.jami_kub), 3)
		validate_capacity(order_detail)

	def validate_joy(self):
		"""Joy (qadoq) — ombor, reja, ortish va 3D'ning asosiy birligi (2026-12-05): yangi yoki joyi
		o'zgargan qatorda joy soni bo'lishi shart. Tegilmagan eski qatorlar (patchdan oldingi)
		saqlashni bloklamaydi."""
		before = self.get_doc_before_save()
		old = {r.name: flt(r.total_boxes) for r in before.pekin_list} if before else {}
		for row in self.pekin_list:
			if flt(row.total_boxes) > 0:
				continue
			if row.name in old and old[row.name] == flt(row.total_boxes):
				continue
			frappe.throw(_("{0}-qator: joy soni (karobka/pallet/qop) kiritilmagan").format(row.idx))

	def validate_fura(self):
		plates = furalar.plates_of(self.order_detail)
		if not self.xitoy_mashina_nomeri and len(plates) == 1:
			self.xitoy_mashina_nomeri = plates[0]
		if self.xitoy_mashina_nomeri not in plates:
			frappe.throw(
				_('"{0}" Order Detail\'ning Furalar jadvalida "{1}" furasi yo\'q').format(
					self.order_detail, self.xitoy_mashina_nomeri or "-"
				)
			)

	def validate_mix_upload(self):
		"""Mix zakaz (2026-12-02): Loading List'da ko'p zavod — yangi pekin list faqat Order Detail'dagi
		"📦 Pekin list yuklash" oynasidan (qatorlar zavodlarga bo'linadi). Formadan butun fayl bitta
		zavodga yozilib qolardi."""
		if not self.is_new() or self.flags.from_upload:
			return
		order = frappe.db.get_value("Order Detail", self.order_detail, "order")
		if order and frappe.db.get_value("Order", order, "mix_zakaz"):
			frappe.throw(
				_('"{0}" — mix zakaz: pekin list Order Detail\'dagi "📦 Pekin list yuklash" tugmasi orqali yuklanadi (har qatorga zavod tanlanadi)').format(order)
			)

	def validate_zavod_fixed(self):
		"""Saqlangan pekin listning zavodi o'zgarmaydi (2026-12-02): zavodni almashtirib boshqa zavod
		faylini qo'shilsa, hamma qatorlar oxirgi zavod nomida qolib ketadi."""
		before = self.get_doc_before_save()
		if before and before.xitoy_postavshik and before.xitoy_postavshik != self.xitoy_postavshik:
			frappe.throw(
				_(
					'Pekin list zavodini o\'zgartirib bo\'lmaydi ("{0}"). Boshqa zavod pekin listini Order Detail\'dagi "📦 Pekin list yuklash" orqali alohida yuklang.'
				).format(before.xitoy_postavshik)
			)

	def validate_unique(self):
		"""Bitta fura + zavod + pekin list raqami uchun bitta pekin list (2026-12-02: bitta zavodning
		bir nechta pekin listi — raqami bilan ajratiladi)."""
		self.pekin_raqami = (self.pekin_raqami or "").strip() or None
		duplicate = frappe.db.get_value(
			"Ichki Deklaratsiya",
			{
				"order_detail": self.order_detail,
				"xitoy_mashina_nomeri": self.xitoy_mashina_nomeri,
				"xitoy_postavshik": self.xitoy_postavshik or ["is", "not set"],
				"pekin_raqami": self.pekin_raqami or ["is", "not set"],
				"name": ["!=", self.name],
			},
		)
		if duplicate:
			label = ", ".join(v for v in (self.xitoy_postavshik, self.pekin_raqami) if v)
			frappe.throw(
				_('"{0}" furasi{1} uchun Ichki Deklaratsiya allaqachon bor: {2}').format(
					self.xitoy_mashina_nomeri, f" ({label})" if label else "", duplicate
				),
				frappe.DuplicateEntryError,
			)

	def on_update(self):
		from logistika.erp_for_logistics import zavodlar

		before = self.get_doc_before_save()
		if before and before.xitoy_mashina_nomeri != self.xitoy_mashina_nomeri:
			self._refresh_row(before.xitoy_mashina_nomeri)
		self._refresh_row(self.xitoy_mashina_nomeri)
		zavodlar.refresh_detail(self.order_detail)  # Order Detail "Zavodlar" — pekin listlardan
		# Order Detail xulosasi (fakt tonna/kub, jami joy) — pekin listdan (2026-12-06).
		furalar.refresh_holat([self.order_detail, before.order_detail if before else None])
		if self.pekin_fayl and (not before or before.pekin_fayl != self.pekin_fayl):
			from logistika.erp_for_logistics import pekin_fayl

			pekin_fayl.attach(self)  # Kimi o'qigan asl fayl hujjatga biriktiriladi (2026-12-12)

	def _refresh_row(self, plate, exclude=None):
		"""Fura qatoriga — shu furadagi hamma pekin listlar jami (bo'lmasa tozalanadi)."""
		if not plate:
			return
		names = frappe.get_all(
			"Ichki Deklaratsiya",
			filters={"order_detail": self.order_detail, "xitoy_mashina_nomeri": plate, "name": ["!=", exclude or ""]},
			pluck="name",
			order_by="creation asc",
		)
		if not names:
			self._set_row(plate, CLEARED)
			return
		tonna, kub = _totals(self.order_detail, plate, exclude=exclude)
		self._set_row(plate, {"fakt_tonna": tonna, "fakt_kub": kub, "ichki_deklaratsiya": names[0]})

	def _set_row(self, plate, values):
		from logistika.erp_for_logistics import umumiy_fura

		row = furalar.find_row(self.order_detail, plate) if plate else None
		if row:
			frappe.db.set_value(furalar.CHILD, row.name, values, update_modified=False)
			umumiy_fura.resync_trip(row.reys)  # umumiy furada sug'urta ulushi pekin list bo'yicha

	def on_trash(self):
		from logistika.erp_for_logistics import zavodlar

		self._refresh_row(self.xitoy_mashina_nomeri, exclude=self.name)
		zavodlar.refresh_detail(self.order_detail, exclude=self.name)

	def after_delete(self):
		furalar.refresh_holat([self.order_detail])  # qatorlar o'chgandan keyin — jami joy to'g'ri


def _totals(order_detail, plate, exclude=None):
	"""(tonna, kub) — shu Order Detail + furadagi pekin listlar jami."""
	row = frappe.db.sql(
		"""select sum(jami_tonna), sum(jami_kub) from `tabIchki Deklaratsiya`
		where order_detail = %s and xitoy_mashina_nomeri = %s and name != %s""",
		(order_detail, plate, exclude or ""),
	)[0]
	return flt(row[0], 3), flt(row[1], 3)


def get_pekin_rows(order_detail, fura=None):
	"""Order Detail'ning pekin list qatorlari (Ichki Deklaratsiya'lardan; `fura` berilsa —
	faqat shu furaniki)."""
	filters = {"order_detail": order_detail}
	if fura:
		filters["xitoy_mashina_nomeri"] = fura
	names = frappe.get_all("Ichki Deklaratsiya", filters=filters, pluck="name", order_by="name asc")
	if not names:
		return []
	return frappe.get_all(
		"Internal Logistics Item",
		filters={"parenttype": "Ichki Deklaratsiya", "parent": ["in", names]},
		# parent — qator qaysi pekin listdan (ombordan LD'gacha iz, 2026-12-02).
		fields=["parent as ichki_deklaratsiya", "part_name", "quantity", "total_boxes", "net_weight", "gross_weight", "volume_cbm", "uzunlik", "kenglik", "balandlik", "birlik", "bir_dona_ogirlik"],
		order_by="parent asc, idx asc",
	)
