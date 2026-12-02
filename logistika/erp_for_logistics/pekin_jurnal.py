# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Pekin list o'qish jurnali (2026-12-02): har Kimi o'qishi uchun "Pekin Oqish Jurnali" yozuvi —
# navbatga qo'yilgan / boshlangan / tugagan vaqt, fayl turi va hajmi, bo'laklar, har bo'lak necha
# soniya olgani, qayta urinishlar (vaqt tugadi, Kimi band) va xato. Fon vazifasi har qadamda
# commit qiladi — o'qish cho'zilsa, qaysi bosqichda turgani darhol ko'rinadi.

import time

import frappe
from frappe.utils import now_datetime, time_diff_in_seconds

JURNAL = "Pekin Oqish Jurnali"
MAX_TEXT = 60_000


def _commit():
	if not frappe.flags.in_test:
		frappe.db.commit()  # nosemgrep — fon vazifasi oralig'ida holat ko'rinsin


def queued(token, user, kind, file_extension=None):
	"""start_pekin_parse: navbatga qo'yildi."""
	doc = frappe.get_doc(
		{
			"doctype": JURNAL,
			"token": token,
			"foydalanuvchi": user,
			"fayl_turi": f"{kind} ({file_extension})" if file_extension else kind,
			"holat": "Navbatda",
			"navbatga_qoyildi": now_datetime(),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


class Jurnal:
	"""run_pekin_parse ichida: boshlanish, bo'laklar, qayta urinishlar, natija."""

	def __init__(self, token):
		self.name = frappe.db.get_value(JURNAL, {"token": token})
		self.lines = []
		self.chunk_started = None
		self.chunk_label = None

	def _set(self, **values):
		if not self.name:
			return
		if self.lines:
			values["tafsilot"] = "\n".join(self.lines)[-MAX_TEXT:]
		frappe.db.set_value(JURNAL, self.name, values, update_modified=True)
		_commit()

	def _line(self, text):
		self.lines.append(f"{now_datetime().strftime('%H:%M:%S')} {text}")

	def start(self):
		started = now_datetime()
		queued_at = frappe.db.get_value(JURNAL, self.name, "navbatga_qoyildi") if self.name else None
		self._line("boshlandi")
		self._set(holat="O'qilmoqda", boshlandi=started, navbat_kutish=max(0, time_diff_in_seconds(started, queued_at)) if queued_at else 0)
		self.t0 = time.monotonic()

	def size(self, hajm):
		self._line(f"matn tayyor: {hajm}")
		self._set(hajm=hajm)

	def _close_chunk(self):
		if self.chunk_started is not None:
			self._line(f"{self.chunk_label}: {time.monotonic() - self.chunk_started:.1f} s")
			self.chunk_started = None

	def chunk(self, index, total):
		self._close_chunk()
		self.chunk_started, self.chunk_label = time.monotonic(), f"{index}/{total}"
		self._set(bolaklar=total, joriy_bolak=index)

	def note(self, text):
		label = f"{self.chunk_label} " if self.chunk_label else ""
		self._line(f"{label}{text}")
		self._set()

	def _finish(self, **values):
		self._close_chunk()
		values.update(tugadi=now_datetime(), davomiylik=round(time.monotonic() - getattr(self, "t0", time.monotonic()), 1))
		self._set(**values)

	def done(self, rows):
		self._line(f"tayyor: {rows} qator")
		self._finish(holat="Tayyor", qatorlar=rows)

	def fail(self, error):
		self._line(f"xato: {error}")
		self._finish(holat="Xato", xato=str(error)[:1000])


def note(text):
	"""Ichki joylardan (qayta urinish, Kimi band) — faol jurnal bo'lsa yoziladi."""
	jurnal = getattr(frappe.local, "pekin_jurnal", None)
	if jurnal:
		jurnal.note(text)
