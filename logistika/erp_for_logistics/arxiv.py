# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Arxivni yuklab olmasdan ochish (2026-12-11): peregruz ma'lumoti (换装信息) ko'pincha .zip / .rar / .7z — bosilsa
# brauzer kompyuterga yuklab olardi. Endi ichidagi fayllar oynada: rasm / PDF shu yerda ochiladi, Excel — jadval.
# Huquq — Frappe File huquqi (yopiq fayl: biriktirilgan hujjatni o'qiy olsa).
# ZIP — Python o'zi; RAR / 7z — serverdagi `bsdtar` (Ubuntu: `sudo apt install libarchive-tools`).

import io
import os
import shutil
import subprocess
import zipfile

import frappe
from frappe import _

ARXIV = (".zip", ".rar", ".7z")
MAX_BYTES = 50 * 1024 * 1024  # bitta ichki fayl
MAX_FAYL = 1000
MAX_QATOR, MAX_USTUN = 500, 40
TURLAR = {
	"rasm": (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"),
	"pdf": (".pdf",),
	"jadval": (".xlsx", ".xlsm", ".xls", ".csv"),
	"matn": (".txt",),
}


def _ext(name):
	return os.path.splitext(name or "")[1].lower()


def _tur(name):
	ext = _ext(name)
	return next((tur for tur, exts in TURLAR.items() if ext in exts), "boshqa")


def _file(file_url):
	if _ext(file_url) not in ARXIV:
		frappe.throw(_("Bu arxiv fayl emas"))
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not name:
		raise frappe.DoesNotExistError(_("Fayl topilmadi"))
	f = frappe.get_doc("File", name)
	if not frappe.has_permission("File", "read", doc=f):
		raise frappe.PermissionError(_("Bu faylni ochishga ruxsat yo'q"))
	return f


def _zip_name(info):
	"""Windows (Xitoy) arxivchilari nomni GBK'da yozadi, UTF-8 belgisisiz — Python uni cp437 deb o'qiydi."""
	if info.flag_bits & 0x800:
		return info.filename
	try:
		return info.filename.encode("cp437").decode("gbk")
	except (UnicodeEncodeError, UnicodeDecodeError):
		return info.filename


def _bsdtar():
	tool = shutil.which("bsdtar")
	if not tool:
		frappe.throw(_("Serverda RAR / 7z ochuvchi dastur yo'q (sudo apt install libarchive-tools) — faylni yuklab oling"))
	return tool


def _run(args):
	env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")
	return subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)


def _names(f):
	path = f.get_full_path()
	if _ext(f.file_url) == ".zip":
		with zipfile.ZipFile(path) as z:
			return [(_zip_name(i), i.file_size) for i in z.infolist() if not i.is_dir()][:MAX_FAYL]
	proc = _run([_bsdtar(), "-tf", path])
	out, _err = proc.communicate(timeout=60)
	names = [n for n in out.decode("utf-8", "replace").splitlines() if n and not n.endswith("/")]
	return [(n, None) for n in names[:MAX_FAYL]]


def _read(f, i):
	"""i-chi ichki fayl: (nom, baytlar)."""
	i = int(i)
	path = f.get_full_path()
	if _ext(f.file_url) == ".zip":
		with zipfile.ZipFile(path) as z:
			infos = [x for x in z.infolist() if not x.is_dir()]
			if not 0 <= i < len(infos):
				frappe.throw(_("Arxivda bunday fayl yo'q"))
			if infos[i].file_size > MAX_BYTES:
				frappe.throw(_("Fayl juda katta — arxivni yuklab oling"))
			return _zip_name(infos[i]), z.read(infos[i])
	names = _names(f)
	if not 0 <= i < len(names):
		frappe.throw(_("Arxivda bunday fayl yo'q"))
	name = names[i][0]
	proc = _run([_bsdtar(), "-xOf", path, name])
	data = proc.stdout.read(MAX_BYTES + 1)
	proc.kill()
	proc.wait()
	if len(data) > MAX_BYTES:
		frappe.throw(_("Fayl juda katta — arxivni yuklab oling"))
	return name, data


@frappe.whitelist()
def tarkib(file_url):
	f = _file(file_url)
	return {
		"nom": f.file_name,
		"yuklab_olish": f.file_url,
		"fayllar": [{"i": i, "nom": name, "hajm": size, "tur": _tur(name)} for i, (name, size) in enumerate(_names(f))],
	}


@frappe.whitelist(methods=["GET"])
def ochish(file_url, i):
	"""Ichki fayl brauzerda (rasm, PDF); boshqa turlarni brauzer o'zi yuklab oladi."""
	name, data = _read(_file(file_url), i)
	frappe.local.response.filename = os.path.basename(name)
	frappe.local.response.filecontent = data
	frappe.local.response.type = "download"
	frappe.local.response.display_content_as = "inline"


def _cell(v):
	if v is None:
		return ""
	if isinstance(v, float) and v.is_integer():
		v = int(v)
	return str(v)


def _clip(rows):
	return [[_cell(v) for v in row[:MAX_USTUN]] for row in rows[:MAX_QATOR]]


@frappe.whitelist()
def jadval(file_url, i):
	"""Excel / CSV — varaqlar jadval bo'lib (oynada ko'rsatish uchun)."""
	name, data = _read(_file(file_url), i)
	ext = _ext(name)
	sheets = []
	if ext in (".xlsx", ".xlsm"):
		from openpyxl import load_workbook

		wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
		for ws in wb.worksheets:
			rows = []
			for row in ws.iter_rows(values_only=True):
				rows.append(list(row))
				if len(rows) >= MAX_QATOR:
					break
			sheets.append({"nom": ws.title, "qatorlar": _trim(_clip(rows))})
	elif ext == ".xls":
		try:
			import xlrd
		except ImportError:
			frappe.throw(_("Eski .xls formatini ko'rsatib bo'lmadi — faylni oching yoki yuklab oling"))
		book = xlrd.open_workbook(file_contents=data)
		for sh in book.sheets():
			sheets.append({"nom": sh.name, "qatorlar": _trim(_clip([sh.row_values(r) for r in range(min(sh.nrows, MAX_QATOR))]))})
	elif ext == ".csv":
		import csv

		for enc in ("utf-8-sig", "gbk", "latin-1"):
			try:
				text = data.decode(enc)
				break
			except UnicodeDecodeError:
				continue
		sheets.append({"nom": os.path.basename(name), "qatorlar": _trim(_clip(list(csv.reader(io.StringIO(text)))))})
	else:
		frappe.throw(_("Bu fayl jadval emas"))
	return {"nom": name, "varaqlar": sheets}


def _trim(rows):
	"""Oxiridagi bo'sh qator / ustunlar tushadi."""
	while rows and not any(rows[-1]):
		rows.pop()
	width = max((max((k + 1 for k, v in enumerate(r) if v), default=0) for r in rows), default=0)
	return [r[:width] for r in rows]
