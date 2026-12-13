# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Omborchi kirish himoyasi (2026-11-29, spec docs/superpowers/specs/2026-11-29-omborchi-mobil-design.md):
# Logistika Settings "omborchi_kirish_himoyasi" yoqilgan bo'lsa, Omborchi roli bor (System
# Manager emas) foydalanuvchi parol bilan kirgach — /ombor-kirish: joylashuv → selfi → Face ID
# (passkey). Tasdiqlanmaguncha HAMMA NARSA yopiq (faqat ALLOWED ochiq): sahifalar /ombor-kirish'ga
# yo'naltiriladi, API va fayllar rad etiladi; token (API key / OAuth) bilan kirish — rad.
# Yangi telefon (birinchi marta yoki admin o'chirgandan keyin) — admin tasdiqlaguncha ishlamaydi.
# Har urinish Omborchi Kirish jurnalida.
# 2026-12-09: Face ID'siz yo'l — iPhone'da iCloud Keychain o'chiq bo'lsa passkey yaratilmaydi. Shunda
# "telefon kaliti": server telefon brauzeriga HttpOnly cookie'da maxfiy kalit beradi (bazada faqat
# xeshi), admin bir marta tasdiqlaydi; keyin har kirish — joylashuv + selfi + shu telefon (cookie).
# Akkaunt bitta usulda: Face ID bog'langan bo'lsa — faqat Face ID, kalit bog'langan bo'lsa — faqat kalit;
# telefon almashsa — admin eski yozuvni o'chiradi.

import base64
import hashlib
import re
import secrets
from functools import wraps
from io import BytesIO

import frappe
from frappe import _
from frappe.utils import flt, now_datetime
from werkzeug.routing import RequestRedirect

from logistika.erp_for_logistics import passkey

STATE_TTL = 7 * 24 * 3600
PAGE = "/ombor-kirish"
HOME = "/app/omborchi-telefon"
LOG = "Omborchi Kirish"
MAX_SELFIE = 3 * 1024 * 1024
OPEN_PREFIXES = ("/assets/", "/files/", "/api/method/logistika.erp_for_logistics.ombor_kirish.")
OPEN_PATHS = (PAGE, "/login", "/api/method/login", "/api/method/logout", "/api/method/frappe.auth.get_logged_user")
DATA_PREFIXES = ("/api/", "/private/", "/backups")
PENDING, APPROVED = "Kutilmoqda", "Tasdiqlangan"
COOKIE = "ombor_qurilma"
COOKIE_MAX_AGE = 400 * 24 * 3600  # brauzerlar cookie umrini ~400 kun bilan cheklaydi


def is_protected(user):
	if not user or user in ("Administrator", "Guest"):
		return False
	roles = frappe.get_roles(user)
	if "Omborchi" not in roles or "System Manager" in roles:
		return False
	try:
		return bool(frappe.db.get_single_value("Logistika Settings", "omborchi_kirish_himoyasi"))
	except Exception:  # maydon hali yo'q (kod migrate'dan oldin yuklangan) — himoya o'chiq
		return False


def _key(sid=None):
	return f"ombor_kirish:{sid or frappe.session.sid}"


def _state():
	return frappe.cache().get_value(_key()) or {}


def _save_state(state):
	frappe.cache().set_value(_key(), state, expires_in_sec=STATE_TTL)


def verified():
	return bool(_state().get("verified"))


# ---------------------------------------------------------------- hook'lar ------------------


def on_session_creation(login_manager=None):
	"""Yangi login — har safar qayta tasdiqlash."""
	if is_protected(frappe.session.user):
		_save_state({})


def guard_request():
	"""before_request: tasdiqlanmagan himoyalangan sessiya — faqat ruxsat etilgan yo'llar."""
	request = getattr(frappe.local, "request", None)
	user = frappe.session.user if getattr(frappe.local, "session", None) else None
	if not request or not is_protected(user) or verified():
		return
	# Frappe `cmd`ni yo'ldan qat'i nazar bajaradi (app.py) — avval shu.
	cmd = frappe.form_dict.get("cmd")
	if cmd and cmd != "login":
		raise frappe.PermissionError(_("Avval kirishni tasdiqlang: {0}").format(PAGE))
	path = request.path or ""
	if path in OPEN_PATHS or path.startswith(OPEN_PREFIXES):
		return
	if path.startswith(DATA_PREFIXES) or getattr(request, "method", "GET") not in ("GET", "HEAD"):
		raise frappe.PermissionError(_("Avval kirishni tasdiqlang: {0}").format(PAGE))
	raise RequestRedirect(PAGE)


def auth_hook():
	"""auth_hooks: token (API key / OAuth) bilan himoyalangan omborchi — rad (GPS/selfi/Face ID
	o'tkazib yuborilmasin)."""
	if frappe.get_request_header("Authorization") and is_protected(frappe.session.user):
		raise frappe.PermissionError(_("Omborchi faqat {0} orqali kiradi").format(PAGE))


def boot(bootinfo):
	if is_protected(frappe.session.user) and not verified():
		bootinfo.ombor_kirish_kerak = PAGE


# ---------------------------------------------------------------- jurnal ---------------------


def _new_log(state, **values):
	return (
		frappe.get_doc(
			{
				"doctype": LOG,
				"user": frappe.session.user,
				"vaqt": now_datetime(),
				"natija": "Jarayonda",
				"ip": getattr(frappe.local, "request_ip", None),
				"qurilma": (frappe.get_request_header("User-Agent") or "")[:500] if getattr(frappe.local, "request", None) else None,
				"lat": state.get("lat"),
				"lng": state.get("lng"),
				"aniqlik": state.get("accuracy"),
				"selfi": state.get("selfie"),
				**values,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _update_log(state, **values):
	if state.get("log") and frappe.db.exists(LOG, state["log"]):
		if values:
			frappe.db.set_value(LOG, state["log"], values, update_modified=False)
	else:
		state["log"] = _new_log(state, **values)


def _notify_admins(message, passkey_name):
	from logistika.erp_for_logistics import topshiriq

	admins = [u for u in frappe.get_all("Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent", distinct=True)
		if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]
	topshiriq.notify_users(passkey.DOCTYPE, passkey_name, admins, message)


def _step_state():
	"""Qadam metodlari: faqat himoyalangan, hali tasdiqlanmagan sessiya."""
	if not is_protected(frappe.session.user):
		raise frappe.PermissionError(_("Bu sahifa himoyalangan omborchilar uchun"))
	state = _state()
	if state.get("verified"):
		frappe.throw(_("Kirish allaqachon tasdiqlangan"))
	return state


def _approved_passkeys(user, turi=None):
	filters = {"user": user, "holat": APPROVED}
	filters["turi"] = turi if turi == passkey.KALIT else ["!=", passkey.KALIT]
	return frappe.get_all(passkey.DOCTYPE, filters=filters, pluck="name")


def _usul(user):
	"""Akkaunt qaysi usulda kiradi: faceid | kalit | None (hali telefon bog'lanmagan)."""
	turlar = set(frappe.get_all(passkey.DOCTYPE, filters={"user": user}, pluck="turi"))
	if not turlar:
		return None
	return "kalit" if turlar == {passkey.KALIT} else "faceid"


# ---------------------------------------------------------------- qadamlar ------------------


@frappe.whitelist()
def status():
	if frappe.session.user == "Guest":
		raise frappe.PermissionError
	state = _state()
	protected = is_protected(frappe.session.user)
	user = frappe.session.user
	usul = _usul(user)
	approved = _approved_passkeys(user, passkey.KALIT if usul == "kalit" else None)
	return {
		"protected": protected,
		"verified": (not protected) or bool(state.get("verified")),
		"location": state.get("lat") is not None,
		"selfie": bool(state.get("selfie")),
		"has_passkey": bool(usul),
		"usul": usul,
		"pending": bool(usul) and not approved,
		"home": HOME,
	}


def _per_user_limit(limit, seconds=600):
	"""Urinishlar chegarasi — akkaunt bo'yicha (2026-12-10). Frappe'ning rate_limit'i IP bo'yicha sanaydi:
	ombordagi hamma telefon bitta Wi-Fi / operator IP'sidan chiqadi, admin tasdig'ini kutib tugmani
	qayta-qayta bosgan bitta omborchi hammasini "rate limit" bilan bloklab qo'yardi."""

	def decorator(fn):
		@wraps(fn)
		def wrapper(*args, **kwargs):
			if getattr(frappe.local, "request", None):
				key = frappe.cache().make_key(f"ombor_kirish_rl:{fn.__name__}:{frappe.session.user}")
				count = frappe.cache().incrby(key, 1)
				if count == 1:
					frappe.cache().expire(key, seconds)
				if count > limit:
					frappe.throw(
						_("Juda ko'p urinish — {0} daqiqadan keyin qayta urinib ko'ring.").format(seconds // 60),
						frappe.RateLimitExceededError,
					)
			return fn(*args, **kwargs)

		return wrapper

	return decorator


@frappe.whitelist(methods=["POST"])
@_per_user_limit(30)
def save_location(lat, lng, accuracy=None):
	state = _step_state()
	lat, lng = flt(lat), flt(lng)
	if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
		frappe.throw(_("Joylashuv noto'g'ri"))
	state.update({"lat": lat, "lng": lng, "accuracy": flt(accuracy)})
	_update_log(state, lat=lat, lng=lng, aniqlik=flt(accuracy))
	_save_state(state)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
@_per_user_limit(20)
def save_selfie(data):
	"""data — "data:image/jpeg;base64,..." (brauzer kamerasidan, kichraytirilgan)."""
	from logistika.erp_for_logistics.fayl import attach_private
	from PIL import Image

	state = _step_state()
	if state.get("lat") is None:
		frappe.throw(_("Avval joylashuvni bering"))
	match = re.match(r"^data:image/(jpeg|jpg|png|webp);base64,(.+)$", data or "", re.S)
	if not match:
		frappe.throw(_("Selfi rasmi kerak"))
	try:
		content = base64.b64decode(match.group(2), validate=False)
		Image.open(BytesIO(content)).verify()
	except Exception:
		frappe.throw(_("Selfi rasmi kerak"))
	if not content or len(content) > MAX_SELFIE:
		frappe.throw(_("Selfi rasmi juda katta yoki bo'sh"))
	_update_log(state)
	url = attach_private(f"selfi-{frappe.generate_hash(length=10)}.jpg", content, LOG, state["log"]).file_url
	state["selfie"] = url
	_update_log(state, selfi=url)
	_save_state(state)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
@_per_user_limit(30)
def begin_passkey():
	state = _step_state()
	if state.get("lat") is None or not state.get("selfie"):
		frappe.throw(_("Avval joylashuv va selfi kerak"))
	user = frappe.session.user
	usul = _usul(user)
	if not usul:
		return {"mode": "create", "options": passkey.registration_options(user, scope=frappe.session.sid)}
	if usul == "kalit":
		frappe.throw(_("Bu akkaunt Face ID'siz — telefon kaliti bilan kiradi: \"Shu telefon bilan kirish\" tugmasini bosing."))
	if not _approved_passkeys(user):
		frappe.throw(_("Telefoningiz admin tasdig'ini kutmoqda. Admin tasdiqlagach qayta kiring."))
	return {"mode": "get", "options": passkey.assertion_options(user, scope=frappe.session.sid, only=_approved_passkeys(user))}


@frappe.whitelist(methods=["POST"])
@_per_user_limit(20)
def finish_passkey(credential, qurilma=None):
	state = _step_state()
	if state.get("lat") is None or not state.get("selfie"):
		frappe.throw(_("Avval joylashuv va selfi kerak"))
	user = frappe.session.user
	new_device = not frappe.db.exists(passkey.DOCTYPE, {"user": user})
	try:
		if new_device:
			name = passkey.verify_registration(user, credential, qurilma, scope=frappe.session.sid, holat=PENDING)
		else:
			name = passkey.verify_assertion(user, credential, scope=frappe.session.sid)
			if frappe.db.get_value(passkey.DOCTYPE, name, "holat") != APPROVED:
				passkey._fail(_("telefon admin tomonidan tasdiqlanmagan"))
	except Exception as e:
		# Har rad etilgan urinish — alohida yozuv; so'rov bekor qilinishidan oldin saqlanadi.
		reason = str(e)[:140] if isinstance(e, frappe.ValidationError) else _("noto'g'ri javob")
		_new_log(state, natija="Rad etildi", sabab=reason)
		frappe.db.commit()
		if isinstance(e, frappe.ValidationError):
			raise
		frappe.throw(_("Face ID tasdiqlanmadi: {0}").format(reason))
	if new_device:
		_update_log(state, passkey=name, yangi_qurilma=1, sabab=_("Yangi telefon — admin tasdig'i kutilmoqda"))
		_save_state(state)
		_notify_admins(_("{0} yangi telefon bog'ladi — tasdiqlang").format(frappe.utils.get_fullname(user)), name)
		return {"ok": False, "pending": True}
	state["verified"] = 1
	_update_log(state, natija="Muvaffaqiyatli", passkey=name, sabab=None)
	_save_state(state)
	return {"ok": True, "redirect": HOME}


# ---------------------------------------------------------------- Face ID'siz: telefon kaliti ----


def _hash(token):
	return "kalit:" + hashlib.sha256(token.encode()).hexdigest()


def _cookie_token():
	request = getattr(frappe.local, "request", None)
	return request.cookies.get(COOKIE) if request is not None and getattr(request, "cookies", None) else None


def _set_cookie_token(token):
	frappe.local.cookie_manager.set_cookie(COOKIE, token, max_age=COOKIE_MAX_AGE, httponly=True, samesite="Lax")


@frappe.whitelist(methods=["POST"])
@_per_user_limit(20)
def device_login(qurilma=None):
	"""Face ID'siz kirish: shu telefonning kaliti (cookie) tasdiqlangan bo'lsa — kiradi. Akkauntda hali
	telefon yo'q bo'lsa — yangi kalit beriladi, admin tasdig'ini kutadi."""
	state = _step_state()
	if state.get("lat") is None or not state.get("selfie"):
		frappe.throw(_("Avval joylashuv va selfi kerak"))
	user = frappe.session.user
	token = _cookie_token()
	row = (
		frappe.db.get_value(passkey.DOCTYPE, {"user": user, "turi": passkey.KALIT, "credential_id": _hash(token)}, ["name", "holat"], as_dict=True)
		if token and isinstance(token, str)
		else None
	)
	if row:
		if row.holat != APPROVED:
			frappe.throw(_("Telefoningiz admin tasdig'ini kutmoqda. Admin tasdiqlagach qayta kiring."))
		frappe.db.set_value(passkey.DOCTYPE, row.name, "oxirgi_ishlatilgan", now_datetime(), update_modified=False)
		state["verified"] = 1
		_update_log(state, natija="Muvaffaqiyatli", passkey=row.name, sabab=None)
		_save_state(state)
		return {"ok": True, "redirect": HOME}
	if _usul(user):
		reason = _("bu telefon akkauntga bog'lanmagan")
		_new_log(state, natija="Rad etildi", sabab=reason)
		frappe.db.commit()
		frappe.throw(
			_("Kirish rad etildi: {0}. Telefon almashgan bo'lsa — admin eski telefonni o'chirsin, keyin qayta bog'laysiz.").format(reason)
		)
	token = secrets.token_urlsafe(32)
	name = (
		frappe.get_doc(
			{
				"doctype": passkey.DOCTYPE,
				"user": user,
				"turi": passkey.KALIT,
				"credential_id": _hash(token),
				"holat": PENDING,
				"qurilma": (qurilma or "")[:140] or None,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)
	_set_cookie_token(token)
	_update_log(state, passkey=name, yangi_qurilma=1, sabab=_("Yangi telefon (Face ID'siz) — admin tasdig'i kutilmoqda"))
	_save_state(state)
	_notify_admins(_("{0} yangi telefon bog'ladi (Face ID'siz, telefon kaliti) — tasdiqlang").format(frappe.utils.get_fullname(user)), name)
	return {"ok": False, "pending": True}


@frappe.whitelist(methods=["POST"])
def approve_passkey(name):
	"""Admin yangi telefonni tasdiqlaydi (selfi va joylashuvni Omborchi Kirish'da ko'rib)."""
	if "System Manager" not in frappe.get_roles():
		raise frappe.PermissionError(_("Faqat System Manager tasdiqlaydi"))
	if not frappe.db.exists(passkey.DOCTYPE, name):
		frappe.throw(_("Telefon topilmadi"))
	frappe.db.set_value(passkey.DOCTYPE, name, {"holat": APPROVED, "tasdiqladi": frappe.session.user}, update_modified=True)
	return {"ok": True}
