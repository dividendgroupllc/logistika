# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

# Logistic Documentation — bosqichli jarayon (2026-11-23, spec
# docs/superpowers/specs/2026-11-23-logistic-documentation-jarayon-design.md):
# Peregruz xodimi → mijoz (Pekin invoice) → ED/CMR xodimi → tashqi broker ("Tayyor": Akt peregruz /
# TIR karnet + summa → tannarx, 2026-12-09) → Yakunlandi. CO 2026-12-09 dan yuritilmaydi. Har qadamni Logistika Settings'da
# tanlangan foydalanuvchi yoki System Manager bajaradi; holatni faqat tugmalar o'zgartiradi.

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, flt, now_datetime

from logistika.erp_for_logistics import ld_order, ld_qatorlar, ld_zavodlar, sana_tartibi, tannarx, topshiriq
from logistika.erp_for_logistics import xarajat_guruhlari as xg
from logistika.erp_for_logistics.api import assert_no_duplicate_document

DOCTYPE = "Logistic Documentation"
HOLDER = "LD Yopiq Fayl"
# Holat nomlari (2026-12-10) — ish nima bo'layotganini aytadi; eski nomlar patch bilan almashtirildi
# (logistika.patches.v1_1.ld_holat_nomlari).
QORALAMA, INVOICE, TAYYORLASH = "Peregruz qilinyapti", "Mijozdan invoice va pekin list kutilyapti", "ED va CMR qilinyapti"
BROKERDA, YETISHMAYDI, YAKUN = "Tranzitniy oformleniya qilinyapti", "Hujjat yetishmaydi", "Yakunlandi"
ESKI_NOMLAR = {"Qoralama": QORALAMA, "Invoice kutilmoqda": INVOICE, "Hujjatlar tayyorlanmoqda": TAYYORLASH, "Brokerda": BROKERDA}
TURLAR = ("Акт перегруза", "Тир карнет")
REASONS_FIELD = "ld_qaytarish_sabablari"

# qadam → (Logistika Settings maydoni, nomi)
STEPS = {
	"peregruz": ("ld_peregruz_xodimi", "Peregruz danniy xodimi"),
	"ed_cmr": ("ld_ed_cmr_xodimi", "ED va CMR xodimi"),
	"broker": ("ld_tashqi_broker", "Tashqi broker"),
	# 2026-12-10: tanlansa — broker faqat "Tayyor" bosadi, tranzit summasini shu xodim yozadi.
	"summa": ("ld_tranzit_summa_xodimi", "Tranzit summasini yozuvchi"),
}
SYSTEM_FIELDS = (
	"status", "broker", "broker_fayl", "tranzit_hujjat", "tr_hujjat_turi", "ed_cmr_tayyor", "ed_tayyor", "co_tayyor", "co",
	"peregruz_sent", "pekin_invoice", "tannarx_je", "peregruz_malumot",
	"orderlar",  # 2026-12-12: bitta mijoz + bitta KZ fura — Order'larni tizim qo'shadi
)
# maydon → (qaysi qadam o'zgartiradi, qaysi holatlarda)
EDITABLE = {
	"peregruz_hujjat": ("peregruz", (QORALAMA,)),
	"ed": ("ed_cmr", (TAYYORLASH, YETISHMAYDI, BROKERDA, YAKUN)),  # ED eng oxirida (2026-12-11)
	"cmr": ("ed_cmr", (TAYYORLASH, YETISHMAYDI)),
}


def apply_default_kontragent(doc):
	"""Kontragent bo'sh bo'lsa — Settings'dagi tashqi broker Supplier'i (2026-12-04)."""
	if not doc.kontragent and not doc.tolov_hisobi:
		doc.kontragent = frappe.db.get_single_value("Logistika Settings", "tashqi_broker_kontragenti") or None


class LogisticDocumentation(Document):
	def onload(self):
		from logistika.erp_for_logistics import hujjat_belgisi, ld_telegram

		self.set_onload("ld_users", {key: step_users(key) for key in ("peregruz", "ed_cmr")})
		self.set_onload("ld_steps", hujjat_belgisi.ld_steps(self.order))  # 2026-12-03
		# 2026-12-11: mijoz Telegram'ga ulanmagan — peregruz WeChat'da, formada "WeChat'da yuborildi".
		self.set_onload("ld_telegram_yoq", bool(self.order) and not ld_telegram.get_order_chat_ids(self.order))
		# Broker "valyuta"ni (permlevel 1) ko'rmaydi — "Tayyor" oynasidagi summa shu valyutada yoziladi.
		self.set_onload("ld_valyuta", self.valyuta or tannarx.company_currency())
		# 2026-12-10: summa alohida xodimda bo'lsa — broker oynasida summa so'ralmaydi.
		summa_users = step_users("summa")
		self.set_onload("ld_summa_alohida", bool(summa_users))
		self.set_onload("ld_summa_meniki", bool(summa_users) and (frappe.session.user in summa_users or _is_admin()))
		self.set_onload("ld_summa_yozilgan", bool(self.tr_hujjat_turi and _fee_row(self, self.tr_hujjat_turi, required=False)))

	def validate(self):
		assert_no_duplicate_document(self, ["order", "kz_truck"], "Bu order+fura uchun Logistic Documentation")
		ld_order.assert_unique(self)  # Order boshqa LD'ning `orderlar`ida ham bo'lmasin (2026-12-12)
		sana_tartibi.logistic_documentation(self)
		for row in self.get("xarajatlar") or []:
			if row.harajat_turi:
				xg.assert_in_group(row.harajat_turi, "dokument")
		# Tashqi hujjat xizmati — kontragentga qarz (2026-11-28); eski hujjatlarda to'lov hisobi.
		apply_default_kontragent(self)
		if any(flt(r.summa) > 0 for r in self.get("xarajatlar") or []) and not (self.kontragent or self.tolov_hisobi):
			frappe.throw(_("Dokument xarajatlari uchun kontragentni tanlang (kimdan qarz bo'lamiz)"))
		if not self.flags.status_transition:
			self.validate_manual_changes()
		ld_order.normalize(self, self.get_doc_before_save())
		ld_zavodlar.sync_co_rows(self)  # CO — har zavodga (2026-12-02)

	def validate_manual_changes(self):
		before = self.get_doc_before_save()
		if not before:
			if cstr(self.status) not in ("", QORALAMA):
				frappe.throw(_("Holat tugmalar orqali o'zgaradi"))
			for field in SYSTEM_FIELDS:
				if field != "status" and self.get(field):
					frappe.throw(_("\"{0}\" maydoni qo'lda o'zgartirilmaydi").format(_(self.meta.get_label(field))))
			if self.get("qaytarishlar"):
				frappe.throw(_("Qaytarishlar tarixi qo'lda o'zgartirilmaydi"))
			self.set("co_zavodlar", [])  # tizim to'ldiradi (sync_co_rows)
			self.status = QORALAMA
			return
		for field in SYSTEM_FIELDS:
			if cstr(self.get(field)) != cstr(before.get(field)):
				frappe.throw(_("\"{0}\" maydoni qo'lda o'zgartirilmaydi").format(_(self.meta.get_label(field))))
		if len(self.get("qaytarishlar") or []) != len(before.get("qaytarishlar") or []):
			frappe.throw(_("Qaytarishlar tarixi qo'lda o'zgartirilmaydi"))
		ld_qatorlar.validate_manual(self, before)
		if not self.qatorli:
			ld_zavodlar.validate_co_changes(self, before)
		if before.status != QORALAMA and any(cstr(self.get(f)) != cstr(before.get(f)) for f in ("order", "kz_truck")):
			frappe.throw(_("Order va KZ fura jo'natilgandan keyin o'zgartirilmaydi"))
		for field, (step, statuses) in EDITABLE.items():
			if cstr(self.get(field)) == cstr(before.get(field)):
				continue
			if self.status not in statuses:
				frappe.throw(_("\"{0}\" faqat {1} holatida o'zgartiriladi").format(_(self.meta.get_label(field)), ", ".join(_(s) for s in statuses)))
			require_step(self, step)

	def on_update(self):
		# Holat tugmalari (_move) xarajatlarni o'zgartirmaydi — qayta yozilmaydi.
		if not self.flags.status_transition:
			tannarx.sync_ld_costs(self)

	def on_trash(self):
		if self.status != QORALAMA:
			frappe.throw(_("Faqat \"{0}\" holatidagi hujjatni o'chirish mumkin").format(_(QORALAMA)))
		tannarx.cancel_source_costs(self.doctype, self.name, party=tannarx.ld_credit(self)[1])
		tannarx.release_source_ledger(self)
		for holder in frappe.get_all(HOLDER, filters={"hujjat": self.name}, pluck="name"):
			frappe.delete_doc(HOLDER, holder, ignore_permissions=True)


# ---------------------------------------------------------------- yordamchilar ----------


def _is_admin():
	return "System Manager" in frappe.get_roles()


def step_users(key, settings=None):
	"""Qadam egalari (2026-12-13): Settings'dagi asosiy xodim + "Qo'shimcha LD xodimlari" jadvalidagi
	shu qadam qatorlari — takrorsiz, tartib bilan. Tashqi broker — bitta (LD'ning o'zida).
	`settings` — ro'yxatlarda har LD uchun qayta so'ramaslik uchun (get_cached_doc)."""
	field, label = STEPS[key]
	if settings is not None:
		users = [settings.get(field)]
		if key != "broker":
			users += [r.user for r in settings.get("ld_qadam_xodimlari") or [] if r.qadam == label]
	else:
		users = [frappe.db.get_single_value("Logistika Settings", field)]
		if key != "broker":
			users += frappe.get_all(
				"LD Qadam Xodimi",
				filters={"parent": "Logistika Settings", "parenttype": "Logistika Settings", "qadam": label},
				pluck="user", order_by="idx asc",
			)
	return list(dict.fromkeys(u for u in users if u))


def step_user(key, required=True):
	"""Qadamning birinchi (asosiy) egasi — bitta foydalanuvchi kerak bo'lgan joylar uchun."""
	users = step_users(key)
	if required and not users:
		frappe.throw(_("Logistika Settings'da \"{0}\" tanlanmagan").format(_(STEPS[key][1])))
	return users[0] if users else None


def require_step(doc, key):
	"""Joriy foydalanuvchi shu qadamning egasi (yoki System Manager). `key` — qadam yoki qadamlar
	tuple'i (birortasining egasi yetadi: mijoz invoice'i — peregruz yoki ED/CMR xodimi, 2026-12-11)."""
	keys = key if isinstance(key, tuple) else (key,)
	if _is_admin():
		return
	users = []
	for k in keys:
		if k == "broker":
			users.append(doc.broker)
		else:
			step_user(k, required=len(keys) == 1)
			users.extend(step_users(k))
	if frappe.session.user in users:
		return
	frappe.throw(_("Bu qadamni {0} bajaradi").format(", ".join(filter(None, users)) or _(STEPS[keys[0]][1])), frappe.PermissionError)


def _legacy_only(doc):
	if doc.get("qatorli"):
		frappe.throw(_("Bu hujjat qatorli — zavod qatorlaridagi tugmalardan foydalaning"))


def _load(name, statuses, step):
	doc = frappe.get_doc(DOCTYPE, name, for_update=True)
	if doc.status not in statuses:
		frappe.throw(_("Hujjat holati: {0}").format(_(doc.status)))
	require_step(doc, step)
	return doc


def _move(doc, status=None, **values):
	doc.update(values)
	if status:
		doc.status = status
	doc.flags.status_transition = True
	doc.flags.ignore_permissions = True
	doc.save()
	return {"status": doc.status}


def _notify(doc, users, message):
	topshiriq.notify_users(DOCTYPE, doc.name, users, f"{doc.name} ({ld_order.label(doc)}, {doc.kz_truck}): {message}")


def _step_users(*keys):
	return list(dict.fromkeys(u for k in keys for u in step_users(k)))


def _pipeline(doc, status):
	from logistika.erp_for_logistics.ld_telegram import _advance_status

	_advance_status(doc, status)


def _require_attached(fayl, doctype, docname, private=False):
	filters = {"file_url": fayl, "attached_to_doctype": doctype, "attached_to_name": docname}
	if private:
		filters["is_private"] = 1
	if not fayl or not frappe.db.exists("File", filters):
		frappe.throw(_("Fayl shu hujjatga (yopiq holda) yuklangan bo'lishi kerak"))


def invoice_received(doc):
	"""Pekin invoice keldi (mijozdan yoki xodim yukladi) → ED/CMR xodimiga."""
	_pipeline(doc, "Ожидания документа Клиент")
	_notify(doc, _step_users("ed_cmr"), _("Pekin invoice keldi — ED va CMR tayyorlang"))


def on_client_invoice(ld_name):
	"""pekin_invoice.save_pekin_invoice'dan (mijoz Telegram kabinetidan yukladi)."""
	doc = frappe.get_doc(DOCTYPE, ld_name)
	if doc.status in (QORALAMA, INVOICE):
		doc.db_set("status", TAYYORLASH, update_modified=False)
	invoice_received(doc)


# ---------------------------------------------------------------- o'tishlar -------------


@frappe.whitelist()
def send_to_client(name):
	"""Peregruz danniy mijozga (Telegram, fonda); holat yetkazilganda o'zgaradi (ld_telegram)."""
	doc = _load(name, (QORALAMA,), "peregruz")
	_legacy_only(doc)
	if not doc.peregruz_hujjat:
		frappe.throw(_("Avval Peregruz danniy hujjatini yuklang"))
	from logistika.erp_for_logistics.ld_telegram import send_ld_document

	return send_ld_document(doc.name, "peregruz_hujjat")


@frappe.whitelist()
def upload_invoice(name, fayl):
	"""Mijozda Telegram bo'lmasa — Peregruz xodimi Pekin invoice'ni o'zi yuklaydi."""
	doc = _load(name, (QORALAMA, INVOICE), "peregruz")
	_legacy_only(doc)
	_require_attached(fayl, DOCTYPE, doc.name)
	result = _move(doc, TAYYORLASH, pekin_invoice=fayl)
	invoice_received(doc)
	return result


@frappe.whitelist()
def mark_ed_cmr_ready(name):
	doc = _load(name, (TAYYORLASH, YETISHMAYDI), "ed_cmr")
	# 2026-12-11: "CMR tayyor" — invoice va CMR yetadi, keyin darhol brokerga; ED eng oxirida ("ED tayyor").
	if doc.get("qatorli"):
		ld_qatorlar.require_rows_ready(doc)
	elif not doc.cmr:
		frappe.throw(_("Avval CMR'ni yuklang"))
	return _move(doc, ed_cmr_tayyor=1)


@frappe.whitelist()
def mark_ed_ready(name):
	"""ED eng oxirida (2026-12-11): brokerga jo'natilgandan yoki LD yakunlangandan keyin ham — hamma zavodda ED
	bo'lsa "ED tayyor". Holat o'zgarmaydi."""
	from logistika.erp_for_logistics import hujjat_belgisi

	doc = _load(name, (TAYYORLASH, BROKERDA, YETISHMAYDI, YAKUN), "ed_cmr")
	if not hujjat_belgisi.bizda(doc.order, hujjat_belgisi.ED):
		frappe.throw(_("Bu Order'da ED'ni mijoz qiladi"))
	if doc.get("qatorli"):
		ld_qatorlar.require_ed_ready(doc)
	elif not doc.ed:
		frappe.throw(_("Avval ED'ni yuklang"))
	return _move(doc, ed_tayyor=1)


def _require_ready(doc):
	# CO ixtiyoriy (2026-11-28): brokerga ED va CMR yetadi. ED/CMR'ni mijoz qilsa — talab yo'q (2026-11-30).
	# 2026-12-03: CMR har doim biz qilamiz — "tayyor" belgisi doim kerak (ED mijozda bo'lsa ham).
	if not doc.ed_cmr_tayyor:
		frappe.throw(_("Avval \"CMR tayyor\"ni bosing"))
	if doc.get("qatorli"):  # keyin ortilgan pekin list qatori ham to'lishi kerak
		ld_qatorlar.require_rows_ready(doc)


def _transit_ours(doc):
	from logistika.erp_for_logistics import hujjat_belgisi

	return hujjat_belgisi.bizda(doc.order, hujjat_belgisi.TRANZIT)


@frappe.whitelist()
def send_to_broker(name):
	doc = _load(name, (TAYYORLASH,), "ed_cmr")
	if not _transit_ours(doc):
		frappe.throw(_("Tranzit rasmiylashtiruvini mijoz qiladi — \"Yakunlash\" tugmasini bosing"))
	_require_ready(doc)
	broker = step_user("broker")
	result = _move(doc, BROKERDA, broker=broker)
	_pipeline(doc, "Документация ED CO для клиента")
	_notify(doc, [broker], _("tranzit rasmiylashtiruvi uchun hujjatlar yuborildi"))
	return result


@frappe.whitelist()
def finish_without_broker(name):
	"""Tranzitni mijoz qiladi (Order belgisi, 2026-12-03): CMR (va ED) tayyor — LD yakunlanadi."""
	doc = _load(name, (TAYYORLASH,), "ed_cmr")
	if _transit_ours(doc):
		frappe.throw(_("Tranzit rasmiylashtiruvini biz qilamiz — hujjatlarni tashqi brokerga jo'nating"))
	_require_ready(doc)
	result = _move(doc, YAKUN)
	_pipeline(doc, "Документация ED CO для клиента")
	_notify(doc, _step_users("peregruz"), _("hujjatlar tayyor — tranzitni mijoz rasmiylashtiradi"))
	return result


@frappe.whitelist()
def request_documents(name, sabab, izoh=None):
	doc = _load(name, (BROKERDA,), "broker")
	if sabab not in return_reasons():
		frappe.throw(_("Sababni ro'yxatdan tanlang"))
	doc.append("qaytarishlar", {"sabab": sabab, "izoh": izoh, "kim": frappe.session.user, "sana": now_datetime()})
	result = _move(doc, YETISHMAYDI)
	_notify(doc, _step_users("ed_cmr"), _("tashqi broker qaytardi: {0}").format(sabab))
	return result


@frappe.whitelist()
def resend_to_broker(name):
	doc = _load(name, (YETISHMAYDI,), "ed_cmr")
	_require_ready(doc)
	result = _move(doc, BROKERDA)
	_notify(doc, [doc.broker], _("hujjatlar tuzatildi — qayta ko'rib chiqing"))
	return result


TUR_HISOB = {"Акт перегруза": ("ld_akt_peregruz_hisobi", "Akt peregruz xizmati (hisob)"), "Тир карнет": ("ld_tir_karnet_hisobi", "TIR karnet xizmati (hisob)")}


def _fee_account(turi):
	field, label = TUR_HISOB[turi]
	account = frappe.db.get_single_value("Logistika Settings", field)
	if not account:
		frappe.throw(_("Logistika Settings'da \"{0}\" tanlanmagan").format(_(label)))
	return account


def _fee_row(doc, turi, required=True):
	account = _fee_account(turi) if required else frappe.db.get_single_value("Logistika Settings", TUR_HISOB[turi][0])
	return next((r for r in doc.get("xarajatlar") or [] if account and r.harajat_turi == account and flt(r.summa) > 0), None)


def _apply_fee(doc, turi, summa):
	"""Summa — "Dokument xarajatlari"ga (Settings'dagi xizmat hisobi), kontragent — tashqi broker.
	Shu xizmat qatori (masalan buxgalter qo'lda kiritgan) bo'lsa — summasi yangilanadi, ikki marta yozilmaydi."""
	summa = flt(summa)
	if summa <= 0:
		frappe.throw(_("Summani kiriting"))
	account = _fee_account(turi)
	row = next((r for r in doc.get("xarajatlar") or [] if r.harajat_turi == account), None)
	if row:
		row.update({"summa": summa, "izoh": turi})
	else:
		doc.append("xarajatlar", {"harajat_turi": account, "summa": summa, "izoh": turi})
	apply_default_kontragent(doc)
	if not (doc.kontragent or doc.tolov_hisobi):
		frappe.throw(_("Logistika Settings'da tashqi broker kontragenti tanlanmagan"))
	return summa


@frappe.whitelist()
def broker_done(name, turi, summa=None):
	"""2026-12-09: broker tranzit hujjatini yuklamaydi — "Tayyor" bosadi, turini (Акт перегруза /
	Тир карнет) tanlab summani yozadi; tannarx JE darhol yoziladi. 2026-12-10: Settings'da "Tranzit
	summasini yozuvchi" tanlangan bo'lsa — broker faqat turini tanlaydi, summani o'sha xodim yozadi."""
	doc = _load(name, (BROKERDA,), "broker")
	if turi not in TURLAR:
		frappe.throw(_("Hujjat turini tanlang: {0}").format(" / ".join(TURLAR)))
	summa_users = step_users("summa")
	if summa_users:
		_fee_account(turi)  # sozlama tekshiruvi — summa yozilganda xato chiqmasin
		result = _move(doc, YAKUN, tr_hujjat_turi=turi)
		_pipeline(doc, "Транзитний оформеления")
		_notify(doc, summa_users, _("tranzit rasmiylashtirildi ({0}) — summani yozing").format(turi))
		_notify(doc, _step_users("peregruz", "ed_cmr"), _("tranzit rasmiylashtirildi: {0}").format(turi))
		return result
	summa = _apply_fee(doc, turi, summa)
	result = _move(doc, YAKUN, tr_hujjat_turi=turi)
	tannarx.sync_ld_costs(doc)  # holat o'tishi on_update'dagi sinxronni o'tkazib yuboradi
	_pipeline(doc, "Транзитний оформеления")
	_notify(doc, _step_users("peregruz", "ed_cmr"), _("tranzit rasmiylashtirildi: {0}, {1} {2}").format(turi, summa, doc.valyuta or ""))
	return result


@frappe.whitelist()
def set_transit_summa(name, summa):
	"""Tranzit summasi (2026-12-10) — broker "Tayyor" bosgandan keyin, Settings'dagi "Tranzit summasini
	yozuvchi" (yoki System Manager). Qayta yozilsa — tuzatiladi (qator almashadi)."""
	doc = _load(name, (YAKUN,), "summa")
	if not doc.tr_hujjat_turi:
		frappe.throw(_("Hujjat holati: {0}").format(_("broker hali \"Tayyor\" bosmagan")))
	summa = _apply_fee(doc, doc.tr_hujjat_turi, summa)
	result = _move(doc)
	tannarx.sync_ld_costs(doc)
	_notify(doc, _step_users("peregruz", "ed_cmr"), _("tranzit summasi: {0} {1}").format(summa, doc.valyuta or ""))
	return result


# ---------------------------------------------------------------- Peregruz PDF ---------


@frappe.whitelist()
def peregruz_rows(name):
	"""Peregruz PDF oynasi uchun: oldin saqlangan (tahrirlangan) qatorlar, bo'lmasa ortishdan."""
	from logistika.erp_for_logistics import peregruz_pdf

	doc = frappe.get_doc(DOCTYPE, name)
	require_step(doc, "peregruz")
	_legacy_only(doc)
	saved = frappe.parse_json(doc.peregruz_malumot) if doc.get("peregruz_malumot") else None
	if saved:
		return {"rows": saved.get("rows") or [], "izoh": saved.get("izoh"), "saved": True}
	return {"rows": peregruz_pdf.loaded_rows(ld_order.orders_of(doc), doc.kz_truck), "izoh": None, "saved": False}


@frappe.whitelist(methods=["POST"])
def make_peregruz_pdf(name, rows, izoh=None):
	"""Jadvaldan "Перегруз данный" PDF'i — LD'ga (yopiq fayl) biriktiriladi; qayta yasalsa
	eski PDF o'chadi. Faqat Qoralama'da (mijozga jo'natilgunga qadar)."""
	from logistika.erp_for_logistics.fayl import attach_private

	from logistika.erp_for_logistics import peregruz_pdf

	doc = _load(name, (QORALAMA,), "peregruz")
	_legacy_only(doc)
	rows = peregruz_pdf.clean_rows(rows)
	content = peregruz_pdf.to_pdf(peregruz_pdf.render_html(doc, rows, izoh))
	old = doc.peregruz_hujjat
	stamp = now_datetime().strftime("%Y%m%d-%H%M%S")
	url = attach_private(f"Peregruz-{doc.name}-{stamp}.pdf", content, DOCTYPE, doc.name, "peregruz_hujjat").file_url
	result = _move(doc, peregruz_hujjat=url, peregruz_malumot=frappe.as_json({"rows": rows, "izoh": izoh}))
	if old and old != url:
		for f in frappe.get_all("File", filters={"file_url": old, "attached_to_doctype": DOCTYPE, "attached_to_name": doc.name}, fields=["name", "file_name"]):
			if (f.file_name or "").startswith(f"Peregruz-{doc.name}"):
				frappe.delete_doc("File", f.name, ignore_permissions=True)
	return {**result, "file_url": url}


# ---------------------------------------------------------------- forma uchun ----------


@frappe.whitelist()
def return_reasons():
	return frappe.get_all(
		"Broker Qaytarish Sababi",
		filters={"parenttype": "Logistika Settings", "parentfield": REASONS_FIELD},
		pluck="sabab",
		order_by="idx asc",
	)


PEKIN_FIELDS = ["part_name", "quantity", "total_boxes", "net_weight", "gross_weight", "volume_cbm"]


@frappe.whitelist()
def form_info(name):
	"""Pekin list (qatorlari bilan) va KZ fura/haydovchi ma'lumoti — LD'ni o'qiy oladigan har
	kimga (broker Order'ni o'qiy olmaydi, shuning uchun tizim nomidan)."""
	from logistika.erp_for_logistics import api

	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("read")
	with topshiriq.as_system():
		# 2026-12-02: faqat shu KZ furaga ortilgan Xitoy furalarning pekin listlari; zavod bo'yicha ham.
		pekin = []
		for decl in ld_zavodlar.truck_declarations(ld_order.orders_of(doc), doc.kz_truck):
			rows = frappe.get_all("Internal Logistics Item", filters={"parent": decl.name, "parenttype": "Ichki Deklaratsiya"}, fields=PEKIN_FIELDS, order_by="idx asc")
			if rows:
				pekin.append({"order_detail": decl.order_detail, "plate": decl.xitoy_mashina_nomeri, "zavod": decl.xitoy_postavshik, "rows": rows})
		zavodlar = ld_zavodlar.groups(ld_order.orders_of(doc), doc.kz_truck, doc.get("co_zavodlar"))
		driver = api.truck_dispatch_driver_info(doc.order, doc.kz_truck)
		if driver and driver.get("haydovchi_ismi"):
			driver["haydovchi_nomi"] = frappe.db.get_value("Supplier", driver["haydovchi_ismi"], "supplier_name")
	return {"pekin": pekin, "zavodlar": zavodlar, "driver": driver}
