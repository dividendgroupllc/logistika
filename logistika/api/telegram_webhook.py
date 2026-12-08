"""Telegram webhook endpoint — mijozlar uchun yuk kuzatuv boti.

Ro'yxatdan o'tish oqimi:
	1. Mijoz /start bosadi (faqat shaxsiy chat — guruhlar e'tiborga olinmaydi)
	2. Bot Telegramning o'z tugmasi ("Raqamni yuborish") orqali telefon so'raydi
	3. Bot ERPNext'da shu raqamga ega, Customer'ga bog'langan Contact'ni qidiradi
	4. Topilsa — Contact'ning telegram_chat_id'si saqlanadi (shu chat boshqa kontaktga
	   ulangan bo'lsa u yerdan olinadi; kontakt boshqa chatga ulangan bo'lsa eski chatga
	   xabar boriladi)

Xavfsizlik: Telegram har so'rovda X-Telegram-Bot-Api-Secret-Token sarlavhasini yuboradi
(setWebhook'da berilgan maxfiy kalit). Kalit mos kelmasa so'rov rad etiladi — aks holda
istalgan odam soxta "contact" yuborib mijozning kontaktini o'ziga ulab olishi mumkin edi.
Har bir update_id faqat bir marta ishlanadi (Telegram qayta yuborganda takrorlanmaydi);
ichki xatolik bo'lsa ham 200 qaytariladi (Telegram cheksiz qayta urinmasligi uchun).

Webhook o'rnatish: Telegram Bot Settings → "Webhook'ni o'rnatish" tugmasi.
"""

import hmac
import json
import re

import frappe

from logistika.telegram.config import get_webhook_secret, is_bot_active
from logistika.telegram.i18n import chat_language, chosen_language, set_chat_language
from logistika.telegram.keyboards import (
	MENU_LANG,
	language_keyboard,
	main_menu_keyboard,
	open_button,
	phone_request_keyboard,
)
from logistika.telegram.messages import (
	ALREADY_LINKED,
	ASK_PHONE,
	CHOOSE_LANGUAGE,
	INVOICE_CHOOSE,
	INVOICE_EXPIRED,
	INVOICE_FAILED,
	INVOICE_SAVED,
	LANGUAGE_SET,
	PHONE_NOT_FOUND,
	RELINKED_ELSEWHERE,
	USE_CABINET,
	WELCOME_CUSTOMER,
	render,
)
from logistika.telegram.sender import answer_callback_query, download_incoming_file, send_message

UPDATE_DEDUP_TTL = 86400  # Telegram 24 soatgacha qayta yuborishi mumkin
INVOICE_TTL = 3600  # yuborilgan fayl (file_id) buyurtma tanlanguncha shuncha saqlanadi

# Eski pastki menyu tugmalari (bot orqali fayl yuborish / savol-javob) — endi hammasi Mini
# App (kabinet)da. Eski klaviaturasi qolgan mijoz bossa — kabinetga yo'naltiriladi va
# klaviatura yangilanadi.
LEGACY_MENU = {
	"📎 Fayl yuborish",
	"📎 Отправить файл",
	"📎 Send a file",
	"❓ Savol-javob",
	"❓ Вопрос-ответ",
	"❓ Ask a question",
}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def handle():
	"""Telegram har bir update'da shu URL'ni chaqiradi."""
	raw = frappe.request.data
	if isinstance(raw, bytes):
		raw = raw.decode("utf-8")
	try:
		update = json.loads(raw)
	except Exception:
		return {"ok": True}
	result = process_update(update, frappe.get_request_header("X-Telegram-Bot-Api-Secret-Token"))
	if not result["ok"]:
		frappe.local.response.http_status_code = 403
	return result


def process_update(update: dict, secret_header: str | None) -> dict:
	expected = get_webhook_secret()
	if not expected or not secret_header or not hmac.compare_digest(str(secret_header), expected):
		return {"ok": False}

	if not is_bot_active() or not _first_time(update.get("update_id")):
		return {"ok": True}

	try:
		if "message" in update:
			if update["message"].get("chat", {}).get("type") == "private":
				_on_message(update["message"])
		elif "callback_query" in update:
			chat = (update["callback_query"].get("message") or {}).get("chat", {})
			if chat.get("type") == "private":
				_on_callback_query(update["callback_query"])
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="Telegram webhook xatosi", message=frappe.get_traceback())
	return {"ok": True}


def _cache_key(name):
	return frappe.cache().make_key(name)


def _first_time(update_id) -> bool:
	"""update_id birinchi marta kelgan bo'lsa True (Redis SET NX)."""
	if update_id is None:
		return True
	return bool(frappe.cache().set(_cache_key(f"tg_update:{update_id}"), 1, ex=UPDATE_DEDUP_TTL, nx=True))


# ---------------------------------------------------------------- xabarlar -------------


def _say(chat_id, template, reply_markup=None, **values) -> bool:
	"""Shablonni shu chatning tilida (ro'yxatdan o'tmagan bo'lsa — uchala tilda) yuboradi."""
	return send_message(chat_id, render(template, chat_language(chat_id), **values), reply_markup=reply_markup)


def _send_language_choice(chat_id) -> None:
	if not _is_linked(chat_id):
		_say(chat_id, ASK_PHONE, reply_markup=phone_request_keyboard(None))
		return
	send_message(chat_id, render(CHOOSE_LANGUAGE, None), reply_markup=language_keyboard())


def _handle_language_callback(callback_id, chat_id, data) -> None:
	answer_callback_query(callback_id)
	lang = data.split(":", 1)[1]
	if not _is_linked(chat_id) or not set_chat_language(chat_id, lang):
		return
	frappe.db.commit()
	_say(chat_id, LANGUAGE_SET, reply_markup=main_menu_keyboard(lang))


def _on_message(message: dict) -> None:
	chat_id = message["chat"]["id"]

	if "contact" in message:
		_handle_shared_contact(chat_id, message["from"]["id"], message["contact"])
		return

	text = (message.get("text") or "").strip()
	if text.startswith("/start"):
		_cmd_start(chat_id)
		return
	if text.startswith("/til") or text == MENU_LANG:
		_send_language_choice(chat_id)
		return

	# Fayl (pekin invoice forward) — mijozdan invoice kutilayotgan LD bo'lsa tanlash tugmalari.
	if _is_linked(chat_id) and (message.get("document") or message.get("photo")) and _offer_invoice_targets(chat_id, message):
		return

	# "Kabinet" tugmasi, fayl, savol, eski menyu tugmalari yoki /upload, /savol — hammasi
	# kabinetda: inline "Kabinet" tugmasi (initData bilan ochadi).
	if _is_linked(chat_id):
		lang = chat_language(chat_id)
		_say(chat_id, USE_CABINET, reply_markup=open_button(lang, "#/", "cabinet") or main_menu_keyboard(lang))
	else:
		_say(chat_id, ASK_PHONE, reply_markup=phone_request_keyboard(chat_language(chat_id)))


def _on_callback_query(callback_query: dict) -> None:
	callback_id = callback_query["id"]
	chat_id = callback_query["message"]["chat"]["id"]
	data = callback_query.get("data", "")

	if data.startswith("lang:"):
		_handle_language_callback(callback_id, chat_id, data)
		return
	if data.startswith("inv:"):
		answer_callback_query(callback_id)
		_attach_invoice(chat_id, data)
		return

	answer_callback_query(callback_id)


# ---------------------------------------------------------------- pekin invoice (forward) --
# 2026-11-28: iPhone'da kabinetdan fayl tanlash noqulay — mijoz invoice'ni botga yuboradi
# (forward), bot "qaysi buyurtma?" deb invoice kutilayotgan LD'larni tugma qiladi; tanlangach
# fayl Telegram'dan olinib kabinetdagi kabi (pekin_invoice.save_pekin_invoice) biriktiriladi.


def _chat_customers(chat_id) -> list[str]:
	contact = frappe.db.get_value("Contact", {"telegram_chat_id": str(chat_id)}, "name")
	return _get_linked_customers(contact) if contact else []


def _awaiting(customers):
	from logistika.mini_app.stages import awaiting_pekin_invoice

	orders = frappe.get_all("Order", filters={"kliyent": ["in", customers or [""]], "docstatus": 1}, pluck="name")
	return awaiting_pekin_invoice(orders)


def _incoming_file(message):
	if message.get("document"):
		d = message["document"]
		return d.get("file_id"), d.get("file_name") or "invoice.pdf"
	sizes = message.get("photo") or []
	if sizes:
		best = max(sizes, key=lambda p: p.get("file_size") or 0)
		return best.get("file_id"), "invoice.jpg"
	return None, None


def _offer_invoice_targets(chat_id, message) -> bool:
	"""Invoice kutilayotgan LD bo'lsa tanlash tugmalarini yuboradi (True); bo'lmasa False —
	odatdagi "kabinet" javobi."""
	from logistika.erp_for_logistics.pekin_invoice import ALLOWED_EXTENSIONS, extension

	pending = _awaiting(_chat_customers(chat_id))
	if not pending:
		return False
	lang = chat_language(chat_id)
	file_id, file_name = _incoming_file(message)
	if not file_id:
		return False
	if extension(file_name) not in ALLOWED_EXTENSIONS:
		send_message(chat_id, render(INVOICE_FAILED, lang, sabab=", ".join(sorted(ALLOWED_EXTENSIONS))))
		return True
	token = frappe.generate_hash(length=8)
	frappe.cache().set(_cache_key(f"tg_inv:{chat_id}:{token}"), json.dumps({"file_id": file_id, "file_name": file_name}), ex=INVOICE_TTL)
	buttons = [[{"text": _invoice_label(ld)[:60], "callback_data": f"inv:{token}:{ld.name}" + (f":{ld.row}" if ld.get("row") else "")}] for ld in pending[:30]]
	send_message(chat_id, render(INVOICE_CHOOSE, lang), reply_markup={"inline_keyboard": buttons})
	return True


def _invoice_label(ld):
	"""Tugma matni: Order · KZ fura (qatorli LD — zavod va pekin raqami bilan)."""
	text = f"{ld.order} · {ld.kz_truck or '-'}"
	if ld.get("row"):
		from logistika.erp_for_logistics.ld_qatorlar import row_label

		text = f"{ld.get('label') or row_label(ld.zavod, ld.pekin_raqami, ld.ichki_deklaratsiya)} · {text}"
	return text


def _attach_invoice(chat_id, data) -> None:
	from logistika.erp_for_logistics.pekin_invoice import save_pekin_invoice

	lang = chat_language(chat_id)
	parts = data.split(":")
	raw = frappe.cache().get(_cache_key(f"tg_inv:{chat_id}:{parts[1]}")) if len(parts) in (3, 4) else None
	if not raw:
		send_message(chat_id, render(INVOICE_EXPIRED, lang))
		return
	info = json.loads(raw)
	ld_name = parts[2]
	row = parts[3] if len(parts) == 4 else None
	customers = _chat_customers(chat_id)
	ld = next((r for r in _awaiting(customers) if r.name == ld_name and (r.get("row") or None) == row), None)
	if not ld:  # boshqa mijozniki yoki invoice allaqachon yuklangan
		send_message(chat_id, render(INVOICE_EXPIRED, lang))
		return
	downloaded = download_incoming_file(info["file_id"])
	if not downloaded:
		send_message(chat_id, render(INVOICE_FAILED, lang, sabab="Telegram"))
		return
	content, _path = downloaded
	try:
		save_pekin_invoice(ld_name, customers, info["file_name"], content, row=row)
	except (frappe.ValidationError, frappe.PermissionError) as e:
		frappe.clear_last_message()
		send_message(chat_id, render(INVOICE_FAILED, lang, sabab=str(e) or "-"))
		return
	frappe.cache().delete_value(_cache_key(f"tg_inv:{chat_id}:{parts[1]}"))
	send_message(chat_id, render(INVOICE_SAVED, lang, order=ld.order, kz_fura=ld.kz_truck or "-"), reply_markup=open_button(lang, "#/hujjatlar"))


def _cmd_start(chat_id) -> None:
	if _is_linked(chat_id):
		_say(chat_id, ALREADY_LINKED, reply_markup=main_menu_keyboard(chat_language(chat_id)))
		return

	_say(chat_id, ASK_PHONE, reply_markup=phone_request_keyboard(chat_language(chat_id)))


def _handle_shared_contact(chat_id, sender_user_id, contact: dict) -> None:
	"""Faqat foydalanuvchining O'Z raqamini qabul qiladi (Telegram tugmasi orqali)."""
	if contact.get("user_id") != sender_user_id:
		_say(chat_id, ASK_PHONE, reply_markup=phone_request_keyboard(chat_language(chat_id)))
		return

	phone = _normalize_phone(contact.get("phone_number", ""))
	if not phone:
		_say(chat_id, ASK_PHONE, reply_markup=phone_request_keyboard(chat_language(chat_id)))
		return

	chat = str(chat_id)
	contact_name = _contact_for_chat(_find_contacts_by_phone(phone), phone, chat)
	if not contact_name:
		_say(chat_id, PHONE_NOT_FOUND)
		return

	previous_chat = frappe.db.get_value("Contact", contact_name, "telegram_chat_id")
	# Bitta chat — bitta kontakt: shu chat boshqa kontaktga ulangan bo'lsa u yerdan olinadi.
	for other in frappe.get_all("Contact", filters={"telegram_chat_id": chat, "name": ["!=", contact_name]}, pluck="name"):
		frappe.db.set_value("Contact", other, "telegram_chat_id", None)
	frappe.db.set_value("Contact", contact_name, "telegram_chat_id", chat)
	frappe.db.commit()

	if previous_chat and previous_chat != chat:
		_say(previous_chat, RELINKED_ELSEWHERE)

	customer_names = _get_linked_customers(contact_name)
	lang = chosen_language(chat_id)
	send_message(
		chat_id,
		render(WELCOME_CUSTOMER, lang, customer=", ".join(customer_names)),
		reply_markup=main_menu_keyboard(lang),
	)
	_send_language_choice(chat_id)


def _normalize_phone(raw: str) -> str:
	"""Telefon raqamni faqat raqamlarga kamaytiradi (xalqaro ko'rinish).

	+998 90 123 45 67  ->  998901234567
	0901234567         ->  998901234567  (O'zbekiston prefiksi)
	901234567          ->  998901234567
	"""
	digits = re.sub(r"\D", "", raw or "")

	if len(digits) == 9:
		digits = "998" + digits
	elif len(digits) == 10 and digits.startswith("0"):
		digits = "998" + digits[1:]

	return digits if len(digits) >= 7 else ""


def _find_contact_by_phone(phone: str) -> str | None:
	contacts = _find_contacts_by_phone(phone)
	return contacts[0] if contacts else None


def _phones(contact_name) -> set[str]:
	rows = frappe.get_all("Contact Phone", filters={"parenttype": "Contact", "parent": contact_name}, pluck="phone")
	rows.append(frappe.db.get_value("Contact", contact_name, "mobile_no"))
	return {p for p in (_normalize_phone(r) for r in rows if r) if p}


def _contact_for_chat(candidates: list[str], phone: str, chat: str) -> str | None:
	"""Bir mijozda 2-3 raqam bo'lishi mumkin (2026-12-08) — har raqam egasi o'z Telegram'i bilan
	ulanadi, bir-birini uzmaydi. Bitta Contact — bitta chat, shuning uchun:
	  1) shu chat allaqachon nomzodlardan biriga ulangan — o'sha;
	  2) faqat shu raqamli kontakt — o'sha (o'sha odam yangi akkaunt bilan: eski chat almashadi);
	  3) hali ulanmagan kontakt — o'sha;
	  4) aks holda (kontakt boshqa raqam egasiga ulangan) — shu raqam uchun mijozga bog'langan
	     alohida Contact ochiladi."""
	if not candidates:
		return None
	chats = {c: frappe.db.get_value("Contact", c, "telegram_chat_id") for c in candidates}
	for c in candidates:
		if chats[c] == chat:
			return c
	for c in candidates:
		if _phones(c) == {phone}:
			return c
	for c in candidates:
		if not chats[c]:
			return c
	return _split_contact(candidates[0], phone)


def _split_contact(source: str, phone: str) -> str:
	src = frappe.get_doc("Contact", source)
	doc = frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": src.first_name,
			"last_name": src.last_name,
			"company_name": src.company_name,
			"phone_nos": [{"phone": "+" + phone, "is_primary_mobile_no": 1}],
			"links": [{"link_doctype": link.link_doctype, "link_name": link.link_name} for link in src.links],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _find_contacts_by_phone(phone: str) -> list[str]:
	"""Customer'ga bog'langan Contact'larni telefon bo'yicha qidiradi. Bazadagi raqamlar
	ham normallashtirib solishtiriladi (bo'shliq/tire farq qilmaydi); to'liq xalqaro raqam
	mos kelishi shart. Mos kontaktlar bitta mijozga tegishli bo'lsa — ularning hammasi (nomi
	bo'yicha); turli mijozlarga tegishli bo'lsa — hech biri (boshqa kompaniya ma'lumotiga
	ulanib qolmaslik uchun)."""
	suffix = phone[-7:]
	candidates = {}
	for row in frappe.db.sql(
		"""select parent as contact, phone from `tabContact Phone`
		where parenttype = 'Contact' and phone like %(like)s
		union
		select name as contact, mobile_no as phone from `tabContact` where mobile_no like %(like)s""",
		{"like": f"%{suffix[0]}%{suffix[1:3]}%{suffix[3:5]}%{suffix[5:]}"},
		as_dict=True,
	):
		if _normalize_phone(row.phone) == phone:
			candidates[row.contact] = True

	customers_by_contact = {name: tuple(sorted(_get_linked_customers(name))) for name in sorted(candidates)}
	linked = {name: customers for name, customers in customers_by_contact.items() if customers}
	if not linked or len(set(linked.values())) > 1:
		return []
	return list(linked)


def _get_linked_customers(contact_name: str) -> list[str]:
	return frappe.get_all(
		"Dynamic Link",
		filters={"parent": contact_name, "parenttype": "Contact", "link_doctype": "Customer"},
		pluck="link_name",
	)


def _is_linked(chat_id) -> bool:
	return bool(frappe.db.exists("Contact", {"telegram_chat_id": str(chat_id)}))
