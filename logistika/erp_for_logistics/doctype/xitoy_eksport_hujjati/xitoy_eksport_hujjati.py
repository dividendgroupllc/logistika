# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy Eksport Hujjati — ichki eksport deklaratsiyasini broker orqali rasmiylashtirish:
#   Qoralama (ichki logistika: Order, yo'ldagi furalar, eksport litsenziyalari)
#   → Brokerda (broker: yuklab oladi, bojxonaga kiritadi)
#       → Qo'shimcha hujjat kerak (sabab + izoh) → ichki logistika yuklaydi → Brokerda
#       → broker ichki eksport hujjatini (ED) yuklaydi — almashtira oladi — va "ED tayyor"ni bosadi
#         → To'lovchi tanlanmoqda (2026-12-09; 2026-12-08 gacha "To'lov kutilmoqda")
#   → ichki logistika kim to'lashini tanlaydi va summani o'zi yozadi (2026-12-09, Settings'dan emas):
#     zavod va/yoki mijoz — har biriga o'z summasiga "Broker xizmati" sotuvi (Sales Invoice, qarz)
#     → Yakunlandi — eksport hujjati darhol ochiladi.
#   Qoralamadagi zavod qatorini "Biz qilmaymiz" deb belgilash mumkin (izoh bilan; qaytarsa bo'ladi).
#     (2026-12-01 gacha: to'lov cheki + buxgalter yordamchisi tasdig'i — olib tashlandi.)
# Broker yuklagan hujjat "Yakunlandi"gacha ichki logistikaga ko'rinmaydi: fayl alohida
# "Xitoy Eksport Yopiq Fayl" hujjatiga biriktiriladi (ichki logistika uni o'qiy olmaydi —
# yuklab olish, File ro'yxati, forma tarixi hammasi yopiq); tasdiqlangach faylning nusxasi
# shu hujjatga ("eksport_hujjat_natija") biriktiriladi. Har topshirishda qabul qiluvchi rolga
# o'ng tomonda chiqadigan xabar (realtime) va qo'ng'iroqcha bildirishnomasi.


import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, flt, now_datetime, today

from logistika.erp_for_logistics.pipeline_status import resolve_order_details_for_kz_truck
from logistika.erp_for_logistics import topshiriq

DOCTYPE = "Xitoy Eksport Hujjati"
HOLDER = "Xitoy Eksport Yopiq Fayl"
SYSTEM_FIELDS = (
	"eksport_hujjat", "eksport_hujjat_natija", "tolov_hisobi", "sales_invoice", "sales_invoice_mijoz", "payment_entry", "rad_izohi",
	"summa", "zavod_summa", "mijoz_summa", "valyuta", "kim_tolaydi", "tolovchi", "chek", "qilinmaydi_izoh",
)
DEFAULT_PRICE, DEFAULT_CURRENCY = 600, "CNY"
LOGISTIKA, BROKER = "Ichki logistika bo'limi", "Broker"
QORALAMA, BROKERDA, QOSHIMCHA = "Qoralama", "Brokerda", "Qo'shimcha hujjat kerak"
TOLOV, YAKUN = "To'lovchi tanlanmoqda", "Yakunlandi"
SKIP = "Biz qilmaymiz"
PAYERS = {"Zavod": "xitoy_postavshik", "Mijoz": "kliyent"}
BOTH = "Ikkalasi"


class XitoyEksportHujjati(Document):
	def validate(self):
		from logistika.erp_for_logistics import hujjat_belgisi

		if self.is_new() and not hujjat_belgisi.bizda(self.order, hujjat_belgisi.XITOY_EKSPORT):
			frappe.throw(_("Bu Order uchun Xitoy eksport deklaratsiyasini mijoz o'zi qiladi (Order'da belgi olib tashlangan)"))
		self.set_from_declaration()
		self.validate_status()
		self.validate_furalar()
		self.validate_editable()

	def set_from_declaration(self):
		"""2026-12-01: eksport hujjati har pekin list uchun bittadan — Order va zavod shundan."""
		if not self.ichki_deklaratsiya:
			if self.order and not self.xitoy_postavshik:
				self.xitoy_postavshik = frappe.db.get_value("Order", self.order, "xitoy_postavshik")
			return
		decl = frappe.db.get_value("Ichki Deklaratsiya", self.ichki_deklaratsiya, ["order", "xitoy_postavshik"], as_dict=True)
		if not decl:
			frappe.throw(_("Pekin list topilmadi: {0}").format(self.ichki_deklaratsiya))
		self.order = decl.order
		self.xitoy_postavshik = decl.xitoy_postavshik or frappe.db.get_value("Order", decl.order, "xitoy_postavshik")
		other = frappe.db.get_value(DOCTYPE, {"ichki_deklaratsiya": self.ichki_deklaratsiya, "name": ["!=", self.name or ""]})
		if other:
			frappe.throw(_("Bu pekin list uchun eksport hujjati allaqachon bor: {0}").format(other), frappe.DuplicateEntryError)

	def on_update(self):
		from logistika.erp_for_logistics import xeh_paket

		xeh_paket.sync_status(self)  # paket qatoridagi holat (2026-12-03)

	def on_trash(self):
		if self.status != QORALAMA:
			frappe.throw(_("Faqat qoralamadagi eksport hujjatini o'chirish mumkin"))
		from logistika.erp_for_logistics import xeh_paket

		xeh_paket.remove_xeh(self.name)  # paket qatori havolasi o'chirishni to'smasin (2026-12-03)
		for holder in frappe.get_all(HOLDER, filters={"hujjat": self.name}, pluck="name"):
			frappe.delete_doc(HOLDER, holder, ignore_permissions=True)

	def validate_status(self):
		if self.is_new():
			self.status = QORALAMA
		elif self.has_value_changed("status") and not self.flags.status_transition:
			frappe.throw(_("Status faqat tugmalar orqali o'zgaradi"))

	def validate_furalar(self):
		before = self.get_doc_before_save()
		old = {r.fura for r in before.furalar} if before else set()
		seen = set()
		for row in self.furalar:
			row.fura = (row.fura or "").strip()
			if row.fura in seen:
				frappe.throw(_('"{0}" furasi jadvalda ikki marta').format(row.fura))
			seen.add(row.fura)
			if row.fura in old:
				continue
			# 2026-11-24: eksport hujjati — yuk ombordan ortilgan KZ fura uchun.
			if self.ichki_deklaratsiya:
				od, _plate = frappe.db.get_value("Ichki Deklaratsiya", self.ichki_deklaratsiya, ["order_detail", "xitoy_mashina_nomeri"])
				if row.fura not in declaration_kz_trucks(self.ichki_deklaratsiya):
					frappe.throw(_('"{0}" — "{1}" pekin list yuki ortilgan KZ fura emas').format(row.fura, self.ichki_deklaratsiya))
				row.order_detail = od
				continue  # bandlik — pekin list doirasida (bitta pekin list — bitta hujjat)
			if row.fura not in loaded_kz_trucks(self.order):
				frappe.throw(_('"{0}" — "{1}" Order\'i yuki ortilgan KZ fura emas').format(row.fura, self.order))
			row.order_detail = (resolve_order_details_for_kz_truck(self.order, row.fura) or [None])[0]
			# Fura keyingi reyslarda boshqa Order bilan qaytadi — bandlik shu Order doirasida.
			other = frappe.db.sql(
				"""select p.name from `tabXitoy Eksport Fura` f inner join `tabXitoy Eksport Hujjati` p on p.name = f.parent
				where f.fura = %s and p.`order` = %s and p.name != %s and ifnull(p.ichki_deklaratsiya, '') = '' limit 1""",
				(row.fura, self.order, self.name or ""),
			)
			if other:
				frappe.throw(_('"{0}" furasi uchun eksport hujjati allaqachon bor: {1}').format(row.fura, other[0][0]))

	def validate_editable(self):
		"""Furalar va litsenziyalar — faqat qoralamada; chek/summa — faqat to'lov bosqichida."""
		before = self.get_doc_before_save()
		if not before or self.flags.status_transition:
			return
		def differs(field):
			if field in ("summa", "zavod_summa", "mijoz_summa"):
				return flt(self.get(field)) != flt(before.get(field))
			return cstr(self.get(field)) != cstr(before.get(field))

		if any(differs(f) for f in SYSTEM_FIELDS) or len(self.qaytarishlar) != len(before.qaytarishlar):
			frappe.throw(_("Bu maydonlarni faqat tizim o'zgartiradi"))
		if self.status != QORALAMA and self.order != before.order:
			frappe.throw(_("Order'ni faqat qoralamada o'zgartirish mumkin"))

		def rows(doc, field):
			return [(r.get("fura") or r.get("fayl"), r.get("izoh")) for r in doc.get(field)]

		if self.status != QORALAMA and (rows(self, "furalar") != rows(before, "furalar") or rows(self, "litsenziyalar") != rows(before, "litsenziyalar")):
			frappe.throw(_("Furalar va litsenziyalarni faqat qoralamada o'zgartirish mumkin"))
		if self.status != QOSHIMCHA and rows(self, "qoshimcha_hujjatlar") != rows(before, "qoshimcha_hujjatlar"):
			frappe.throw(_("Qo'shimcha hujjatni faqat broker so'raganda yuklash mumkin"))


# ---------------------------------------------------------------- yordamchilar ----------


def _require_role(*roles):
	if not set(frappe.get_roles()) & {*roles, "System Manager"}:
		raise frappe.PermissionError(_("Bu amal uchun ruxsatingiz yo'q"))


def _load(name, statuses, *roles):
	_require_role(*roles)
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)  # ikki marta bosilsa — ikkinchisi kutadi
	if doc.status not in statuses:
		frappe.throw(_('Hujjat "{0}" holatida — bu amal mumkin emas').format(_(doc.status)))
	return doc


def _move(doc, status, notify_role, message, **values):
	doc.update(values)
	doc.status = status
	doc.flags.status_transition = True
	doc.flags.ignore_permissions = True
	doc.save()
	if notify_role:
		notify(doc, notify_role, message)
	return {"status": status}


def notify(doc, role, message):
	"""Rol foydalanuvchilariga: qo'ng'iroqcha (Notification Log) va o'ng tomonda darhol xabar."""
	topshiriq.notify_users(DOCTYPE, doc.name, topshiriq.role_users(role), f"{doc.name} ({doc.order}): {message}")


# ---------------------------------------------------------------- o'tishlar -------------


@frappe.whitelist()
def send_to_broker(name):
	doc = _load(name, (QORALAMA,), LOGISTIKA)
	if not doc.furalar:
		frappe.throw(_("Kamida bitta furani tanlang"))
	if not doc.litsenziyalar:
		frappe.throw(_("Eksport litsenziyalarini yuklang"))
	return _move(doc, BROKERDA, BROKER, _("yangi eksport hujjati brokerga yuborildi"))


@frappe.whitelist()
def request_documents(name, sabab, izoh=None):
	doc = _load(name, (BROKERDA,), BROKER)
	if sabab not in _reasons():
		frappe.throw(_("Sababni ro'yxatdan tanlang"))
	doc.append("qaytarishlar", {"sabab": sabab, "izoh": izoh, "kim": frappe.session.user, "sana": now_datetime()})
	return _move(doc, QOSHIMCHA, LOGISTIKA, _("broker qo'shimcha hujjat so'radi: {0}").format(sabab))


@frappe.whitelist()
def resend_to_broker(name):
	doc = _load(name, (QOSHIMCHA,), LOGISTIKA)
	if not doc.qoshimcha_hujjatlar:
		frappe.throw(_("Avval qo'shimcha hujjatni yuklang"))
	return _move(doc, BROKERDA, BROKER, _("qo'shimcha hujjatlar yuklandi — qayta ko'rib chiqing"))


@frappe.whitelist()
def prepare_export_upload(name):
	"""Broker faylni yuklashidan oldin — shu hujjatning yopiq saqlovi (yo'q bo'lsa yaratiladi)."""
	doc = _load(name, ED_STATUSES, BROKER)
	holder = frappe.db.get_value(HOLDER, {"hujjat": doc.name})
	if not holder:
		holder = frappe.get_doc({"doctype": HOLDER, "hujjat": doc.name}).insert(ignore_permissions=True).name
	return holder


ED_STATUSES = (BROKERDA, TOLOV)  # ED kim to'lashi tanlanguncha almashtiriladi


@frappe.whitelist()
def upload_export_document(name, fayl):
	"""Broker ED'ni yuklaydi yoki almashtiradi (2026-12-09): holat o'zgarmaydi — "ED tayyor" alohida."""
	doc = _load(name, ED_STATUSES, BROKER)
	holder = frappe.db.get_value(HOLDER, {"hujjat": doc.name})
	file = (
		frappe.db.get_value(
			"File",
			{"file_url": fayl, "attached_to_doctype": HOLDER, "attached_to_name": holder, "is_private": 1},
			["name"],
			as_dict=True,
		)
		if fayl and holder
		else None
	)
	if not file:
		frappe.throw(_("Ichki eksport hujjatini shu hujjatning \"Ichki eksport hujjatini yuklash\" tugmasi orqali yopiq (private) holda yuklang"))
	replaced = bool(frappe.db.get_value(HOLDER, holder, "fayl"))
	frappe.db.set_value(HOLDER, holder, "fayl", fayl, update_modified=False)
	if doc.eksport_hujjat != holder:
		doc.eksport_hujjat = holder
		doc.flags.status_transition = True
		doc.flags.ignore_permissions = True
		doc.save()
	if replaced and doc.status == TOLOV:
		notify(doc, LOGISTIKA, _("broker ED'ni almashtirdi"))
	return {"status": doc.status, "almashtirildi": replaced}


@frappe.whitelist()
def ed_ready(name):
	"""Broker "ED tayyor"ni bosadi — ichki logistika kim to'lashini tanlaydi."""
	doc = _load(name, (BROKERDA,), BROKER)
	holder = frappe.db.get_value(HOLDER, {"hujjat": doc.name})
	if not (holder and frappe.db.get_value(HOLDER, holder, "fayl")):
		frappe.throw(_("Avval ED faylini yuklang"))
	return _move(doc, TOLOV, LOGISTIKA, _("ichki eksport hujjati tayyor — kim to'lashini tanlang"), eksport_hujjat=holder)


@frappe.whitelist()
def skip(name, izoh=None):
	"""Ichki logistika: bu zavod qatorini biz qilmaymiz (izoh majburiy) — brokerga bormaydi."""
	doc = _load(name, (QORALAMA,), LOGISTIKA)
	izoh = (izoh or "").strip()
	if not izoh:
		frappe.throw(_("Nega qilmasligimiz izohini yozing"))
	return _move(doc, SKIP, None, None, qilinmaydi_izoh=izoh)


@frappe.whitelist()
def unskip(name):
	doc = _load(name, (SKIP,), LOGISTIKA)
	return _move(doc, QORALAMA, None, None, qilinmaydi_izoh=None)


def _payer_amounts(kim_tolaydi, zavod_summa, mijoz_summa):
	"""Summalar qo'lda (2026-12-09): kim to'lashi — summasi yozilganlardan."""
	amounts = {"Zavod": flt(zavod_summa), "Mijoz": flt(mijoz_summa)}
	if any(v < 0 for v in amounts.values()):
		frappe.throw(_("Summa manfiy bo'lishi mumkin emas"))
	payers = [k for k, v in amounts.items() if v > 0]
	if kim_tolaydi and kim_tolaydi not in (*PAYERS, BOTH):
		frappe.throw(_("Kim to'lashini tanlang: Zavod, Mijoz yoki ikkalasi"))
	if not payers:
		frappe.throw(_("To'lov summasini kiriting"))
	kim = BOTH if len(payers) == 2 else payers[0]
	if kim_tolaydi and kim_tolaydi != kim:
		frappe.throw(_("Summa kiritilgan to'lovchi tanlanganiga mos emas"))
	return kim, amounts


@frappe.whitelist()
def set_payer(name, kim_tolaydi=None, zavod_summa=None, mijoz_summa=None, valyuta=None):
	"""Ichki logistika kim to'lashini tanlaydi va summani o'zi yozadi: zavod va/yoki mijozga o'z
	summasiga broker xizmati sotuvi (Sales Invoice — qarz) va eksport hujjati ochiladi."""
	doc = _load(name, (TOLOV,), LOGISTIKA)
	kim, amounts = _payer_amounts(kim_tolaydi, zavod_summa, mijoz_summa)
	for payer, amount in amounts.items():
		if amount > 0 and not doc.get(PAYERS[payer]):
			frappe.throw(_("Hujjatda {0} ko'rsatilmagan").format(_("Xitoy postavshik (zavod)") if payer == "Zavod" else _("Kliyent")))
	doc.valyuta = valyuta or frappe.db.get_single_value("Logistika Settings", "broker_xizmat_valyuta") or DEFAULT_CURRENCY
	if not frappe.db.exists("Currency", doc.valyuta):
		frappe.throw(_("Valyuta topilmadi: {0}").format(doc.valyuta))
	doc.summa = amounts["Zavod"] + amounts["Mijoz"]
	user = frappe.session.user
	sales = {}
	with _as_system():
		for payer, amount in amounts.items():
			if amount > 0:
				sales[payer] = _create_sale(doc, doc.get(PAYERS[payer]), user, amount)
		natija = _release_export_file(doc)
	return _move(
		doc,
		YAKUN,
		LOGISTIKA,
		_("to'lovchi tanlandi ({0}) — ichki eksport hujjati ochildi").format(_(kim)),
		kim_tolaydi=kim,
		tolovchi=doc.xitoy_postavshik if kim == BOTH else doc.get(PAYERS[kim]),
		zavod_summa=amounts["Zavod"],
		mijoz_summa=amounts["Mijoz"],
		sales_invoice=sales.get("Zavod") or sales.get("Mijoz"),
		sales_invoice_mijoz=sales.get("Mijoz") if kim == BOTH else None,
		eksport_hujjat_natija=natija,
		rad_izohi=None,
	)


_as_system = topshiriq.as_system


def _release_export_file(doc):
	"""Yopiq saqlovdagi faylning nusxasi shu hujjatga — endi ichki logistika ham yuklab oladi."""
	source = frappe.db.get_value(HOLDER, doc.eksport_hujjat, "fayl") if doc.eksport_hujjat else None
	if not source:
		frappe.throw(_("Ichki eksport hujjati topilmadi"))
	return topshiriq.release_file(source, HOLDER, DOCTYPE, doc.name, "eksport_hujjat_natija")


def _create_sale(doc, customer, user, amount=None):
	from erpnext.accounts.party import get_party_account_currency
	from erpnext.setup.utils import get_exchange_rate

	from logistika.erp_for_logistics.doctype.logistika_settings.logistika_settings import get_required_setting
	from logistika.erp_for_logistics.tannarx import get_company

	company = get_company()
	amount = flt(doc.summa if amount is None else amount)
	# Sotuv to'lovchining debitor hisobi valyutasida (ERPNext boshqasiga ruxsat bermaydi).
	party_currency = get_party_account_currency("Customer", customer, company)
	if doc.valyuta == party_currency:
		rate = amount
	else:
		kurs = get_exchange_rate(doc.valyuta, party_currency, today())
		if not kurs:
			frappe.throw(_("{0} → {1} kursi topilmadi — Currency Exchange'ga qo'shing").format(doc.valyuta, party_currency))
		rate = flt(amount * flt(kurs), 2)

	si = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": company,
			"customer": customer,
			"currency": party_currency,
			"posting_date": today(),
			"set_posting_time": 1,
			"remarks": _("Broker xizmati — {0} ({1}), {2} {3}. Tanladi: {4}").format(
				doc.name, doc.order, amount, doc.valyuta, user
			),
			"items": [
				{
					"item_code": get_required_setting("broker_xizmat_item"),
					"qty": 1,
					"rate": rate,
					# Daromad hisobi Settings'dan (2026-12-04); bo'sh bo'lsa — Item/kompaniya standarti.
					"income_account": frappe.db.get_single_value("Logistika Settings", "broker_xizmat_daromad_hisobi") or None,
				}
			],
			# Summa aynan kiritilgandek bo'lishi uchun standart soliq shabloni qo'llanmaydi.
			"taxes_and_charges": None,
			"taxes": [],
		}
	)
	si.insert(ignore_permissions=True)
	si.submit()
	return si.name


# ---------------------------------------------------------------- forma uchun ----------


def loaded_kz_trucks(order):
	"""Order yuki ortilgan KZ furalar — submit qilingan KZ Truck Loading / Peregruz."""
	from logistika.erp_for_logistics import kz_fura

	return sorted(kz_fura.loaded_trucks(order))  # bitta KZ furada bir nechta mijoz (2026-12-01)


def declaration_kz_trucks(name):
	"""Pekin list yuki ortilgan KZ furalar (KZ ortish / Peregruz): qatorda shu pekin list izi bo'lsa —
	u bo'yicha, izsiz eski qator — Order Detail + Xitoy fura bo'yicha."""
	od, plate = frappe.db.get_value("Ichki Deklaratsiya", name, ["order_detail", "xitoy_mashina_nomeri"]) or (None, None)
	if not od:
		return []
	return frappe.db.sql_list(
		"""select distinct l.kz_truck from `tabKZ Load Item` i inner join `tabKZ Truck Loading` l on l.name = i.parent
		where l.docstatus = 1 and i.fakt_ortilgan > 0 and (i.ichki_deklaratsiya = %(decl)s
			or (ifnull(i.ichki_deklaratsiya, '') = '' and i.`order` = %(od)s and i.china_truck = %(plate)s))
		union select distinct p.kz_truck from `tabPeregruz Item` i inner join `tabPeregruz` p on p.name = i.parent
		where p.docstatus = 1 and i.fakt_transload > 0 and (i.ichki_deklaratsiya = %(decl)s
			or (ifnull(i.ichki_deklaratsiya, '') = '' and i.`order` = %(od)s and ifnull(i.china_truck, p.manba_china_truck) = %(plate)s))""",
		{"od": od, "plate": plate, "decl": name},
	)


def ensure_for_loading(doc):
	"""KZ furaga ortildi (2026-12-01): ortilgan har bir pekin list uchun eksport hujjati (Qoralama)
	— yo'q bo'lsa yaratiladi, qoralamada bo'lsa KZ fura qo'shiladi. Mijoz o'zi qiladigan Order'lar
	bundan mustasno."""
	from logistika.erp_for_logistics import hujjat_belgisi

	# 2026-12-02: qatorda pekin list izi bo'lsa — faqat shu (haqiqatan ortilgan) pekin listlar; izsiz
	# eski qator — Order Detail + Xitoy furaning hamma pekin listlari.
	loaded = [r for r in doc.yuklar if r.order and flt(r.get("fakt_ortilgan") or r.get("fakt_transload")) > 0]
	traced = {r.ichki_deklaratsiya for r in loaded if r.get("ichki_deklaratsiya")}
	pairs = {(r.order, r.china_truck or doc.get("manba_china_truck")) for r in loaded if not r.get("ichki_deklaratsiya")}
	by_od = {}
	for od, plate in sorted(p for p in pairs if p[1]):
		by_od.setdefault(od, []).extend(frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od, "xitoy_mashina_nomeri": plate}, pluck="name", order_by="creation asc"))
	for d in frappe.get_all("Ichki Deklaratsiya", filters={"name": ["in", list(traced) or [""]]}, fields=["name", "order_detail"], order_by="creation asc"):
		by_od.setdefault(d.order_detail, []).append(d.name)
	from logistika.erp_for_logistics import xeh_paket

	created = []
	for od in sorted(by_od):
		order = frappe.db.get_value("Order Detail", od, "order")
		if not hujjat_belgisi.bizda(order, hujjat_belgisi.XITOY_EKSPORT):
			continue
		for decl in dict.fromkeys(by_od[od]):
			name = frappe.db.get_value(DOCTYPE, {"ichki_deklaratsiya": decl})
			if name:
				xeh = frappe.get_doc(DOCTYPE, name)
				if xeh.status == QORALAMA and doc.kz_truck not in {r.fura for r in xeh.furalar}:
					xeh.append("furalar", {"fura": doc.kz_truck})
					xeh.flags.ignore_permissions = True
					xeh.save()
			else:
				xeh = frappe.get_doc({"doctype": DOCTYPE, "sana": today(), "ichki_deklaratsiya": decl, "furalar": [{"fura": doc.kz_truck}]})
				xeh.flags.ignore_permissions = True
				xeh.insert()
				created.append(xeh.name)
			# 2026-12-03: Order + KZ fura paketi — har zavod eksport hujjati qator bo'lib.
			xeh_paket.ensure(xeh.order, doc.kz_truck, xeh.name)
	if created:
		frappe.msgprint(_("Xitoy eksport hujjati (pekin list bo'yicha) yaratildi: {0}").format(", ".join(created)), alert=True, indicator="green")
	return created


def ensure_for_order(order):
	"""Order yuki ortilgan hamma submit qilingan KZ ortish / Peregruz hujjatlari bo'yicha yetishmayotgan
	eksport hujjatlari (belgi keyin yoqilganda)."""
	ods = frappe.get_all("Order Detail", filters={"order": order}, pluck="name")
	created = []
	for parent, item in (("KZ Truck Loading", "KZ Load Item"), ("Peregruz", "Peregruz Item")):
		names = frappe.db.sql_list(
			f"""select distinct p.name from `tab{parent}` p inner join `tab{item}` i on i.parent = p.name
			where p.docstatus = 1 and i.`order` in %(ods)s order by p.creation""",
			{"ods": tuple(ods or [""])},
		)
		for name in names:
			created += ensure_for_loading(frappe.get_doc(parent, name))
	return created


@frappe.whitelist()
def order_trucks(order, current=None, ichki_deklaratsiya=None):
	"""Order yuki ortilgan KZ furalar — boshqa eksport hujjatida bo'lmaganlari (pekin list
	berilsa — shu pekin list yuki ortilgan KZ furalar)."""
	frappe.has_permission("Order", "read", doc=order, throw=True)
	if ichki_deklaratsiya:
		return declaration_kz_trucks(ichki_deklaratsiya)
	taken = set(
		frappe.db.sql_list(
			"""select f.fura from `tabXitoy Eksport Fura` f inner join `tabXitoy Eksport Hujjati` p on p.name = f.parent
			where p.`order` = %s and p.name != %s and ifnull(p.ichki_deklaratsiya, '') = ''""",
			(order, current or ""),
		)
	)
	return [plate for plate in loaded_kz_trucks(order) if plate not in taken]


def _reasons():
	"""Faqat XEH ro'yxati (Settings'da LD uchun ham shu child doctype'li jadval bor)."""
	return frappe.get_all(
		"Broker Qaytarish Sababi",
		filters={"parenttype": "Logistika Settings", "parentfield": "broker_qaytarish_sabablari"},
		pluck="sabab",
		order_by="idx asc",
	)


@frappe.whitelist()
def return_reasons():
	_require_role(BROKER)
	return _reasons()
