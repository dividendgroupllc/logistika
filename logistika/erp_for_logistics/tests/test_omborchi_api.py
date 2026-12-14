"""Omborchi telefon sahifasi API (2026-11-29): fura tanlash → qoralama hujjat, vazn va fakt
sonlarini saqlash, rasm qo'shish, tasdiqlash."""

from unittest.mock import patch

import frappe
from frappe.utils.file_manager import save_file

from logistika.erp_for_logistics import omborchi
from logistika.erp_for_logistics.tests import test_tannarx as base

KZ = base.KZ_A


class TestOmborchiApi(base.TestTannarx):
	def photo(self, doctype, name, label="r.jpg"):
		from io import BytesIO

		from PIL import Image

		buf = BytesIO()
		Image.new("RGB", (4, 4), (len(name) % 255, sum(map(ord, label)) % 255, 20)).save(buf, "JPEG")  # har rasm har xil
		return save_file(label, buf.getvalue(), doctype, name, is_private=1).file_url

	def test_start_intake_pulls_items_and_reuses_draft(self):
		od = self._od(20)
		self.assertIn(base.PLATE, omborchi.home()["trucks"])
		name = omborchi.start_intake(base.PLATE)
		doc = omborchi.get_doc("Warehouse Intake", name)
		self.assertEqual(doc["fura"], base.PLATE)
		self.assertTrue(doc["rows"])
		self.assertEqual(doc["rows"][0]["order"], od.name)
		self.assertEqual(omborchi.start_intake(base.PLATE), name)  # qoralama qayta ochiladi
		self.assertIn(name, [d["name"] for d in omborchi.home()["drafts"]])

	# 2026-12-14: telefon bosh sahifasi — kelayotgan furalar (mijoz, sana, qoralama), KZ, bugun.
	def _set_kelish(self, od, sana):
		frappe.db.set_value("Order Detail Fura", self._row(od).name, "kelish_sanasi", sana)

	def test_home_arriving_client_date_draft(self):
		od = self._od(20)
		self._set_kelish(od, "2026-12-20")
		row = next(r for r in omborchi.home()["arriving"] if r["fura"] == base.PLATE)
		self.assertEqual(row["kliyent"], "_T Tannarx Mijoz")
		self.assertEqual(str(row["sana"]), "2026-12-20")
		self.assertIsNone(row["draft"])
		name = omborchi.start_intake(base.PLATE)
		row = next(r for r in omborchi.home()["arriving"] if r["fura"] == base.PLATE)
		self.assertEqual(row["draft"], name)

	def test_arriving_two_clients_one_row_and_undated_last(self):
		from logistika.erp_for_logistics.tests.utils import make_order

		od = self._od(20)
		self._set_kelish(od, "2026-12-20")
		self._od(10, order=make_order(kliyent="_T Tannarx Mijoz 2"))
		self._od(5, xitoy_mashina_nomeri="粤Z00000")  # sanasiz
		arriving = omborchi.home()["arriving"]
		mine = [r for r in arriving if r["fura"] == base.PLATE]
		self.assertEqual(len(mine), 1)
		self.assertIn("_T Tannarx Mijoz", mine[0]["kliyent"])
		self.assertIn("_T Tannarx Mijoz 2", mine[0]["kliyent"])
		plates = [r["fura"] for r in arriving]
		self.assertLess(plates.index(base.PLATE), plates.index("粤Z00000"))

	def test_home_today_and_kz_keys(self):
		data = omborchi.home()
		self.assertEqual(data["today"]["intake"], frappe.db.count("Warehouse Intake", {"docstatus": 1, "sana": frappe.utils.today()}))
		self.assertEqual(data["today"]["loading"], frappe.db.count("KZ Truck Loading", {"docstatus": 1, "sana": frappe.utils.today()}))
		self.assertEqual(data["kz"], omborchi.kz_options())
		self.assertTrue(data["user"])

	# v16'da "Omborchi" workspace'i /desk/omborchi ni egallaydi — telefon sahifasi alohida manzilda.
	def test_phone_page_route_not_shadowed_by_workspace(self):
		import json

		from logistika.erp_for_logistics import ombor_kirish
		from logistika.patches.v1_1 import omborchi_page_kochirish

		self.assertEqual(ombor_kirish.HOME, "/app/omborchi-telefon")
		page = json.load(open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.json")))
		self.assertEqual((page["name"], page["page_name"]), ("omborchi-telefon", "omborchi-telefon"))
		self.assertFalse(frappe.db.exists("Workspace", {"name": ["in", ["omborchi-telefon", "Omborchi Telefon"]]}))
		js = open(frappe.get_app_path("logistika", "public", "js", "omborchi_mobil.js")).read()
		self.assertNotIn('set_route("omborchi"', js)
		self.assertIn('"desktop"', js)  # v16 bosh sahifasi ham telefon sahifasiga o'tkaziladi
		if not frappe.db.exists("Page", "omborchi"):
			frappe.get_doc({"doctype": "Page", "page_name": "omborchi", "title": "Ombor", "module": "Erp for logistics", "standard": "No", "roles": [{"role": "Omborchi"}]}).insert()
		frappe.db.set_value("Page", "omborchi", "standard", "Yes")  # prod'dagidek — developer mode'siz o'chirib bo'lmaydi
		omborchi_page_kochirish.execute()
		self.assertFalse(frappe.db.exists("Page", "omborchi"))
		self.assertFalse(frappe.db.exists("Has Role", {"parenttype": "Page", "parent": "omborchi"}))

	def test_page_home_shows_arriving_kz_today(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		home = js[js.index("	home() {"):js.index("	pick_truck() {")]
		for needle in ("data.arriving", "data.kz", "data.today", "data-refresh", 'data-fura="', 'data-kz="', 'data-new="factory"'):
			self.assertIn(needle, home)

	# 2026-12-14: ombor filtri — fura / KZ fura qaysi omborga kirishi (Order Detail.ombor).
	def test_arriving_and_kz_carry_warehouses(self):
		from logistika.erp_for_logistics.tests.utils import ensure_ombor, make_order

		od = self._od(20)
		self._od(5, order=make_order(kliyent="_T Tannarx Mijoz 2"), xitoy_mashina_nomeri="粤Z00001", ombor=ensure_ombor("_T Ombor 2"))
		data = omborchi.home()
		by_plate = {r["fura"]: r for r in data["arriving"]}
		self.assertEqual(by_plate[base.PLATE]["omborlar"], [self.ombor])
		self.assertEqual(by_plate["粤Z00001"]["omborlar"], ["_T Ombor 2"])
		self.assertIn("_T Ombor 2", data["omborlar"])
		fake = [{"kz_truck": KZ, "orders": [{"order": od.order, "client": "_T Tannarx Mijoz"}]}]
		with patch("logistika.erp_for_logistics.api.open_kz_trucks", return_value=fake):
			self.assertEqual(omborchi.kz_options()[0]["omborlar"], [self.ombor])

	def test_filter_limited_to_assigned_warehouses(self):
		from logistika.erp_for_logistics.tests.utils import ensure_ombor

		ombor = frappe.get_doc("Ombor", ensure_ombor("_T Ombor 2"))
		ombor.append("omborchilar", {"user": frappe.session.user})
		ombor.save(ignore_permissions=True)
		self.assertEqual(omborchi.home()["omborlar"], ["_T Ombor 2"])

	def test_page_home_filter_and_lists(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		home = js[js.index("	home() {"):js.index("	pick_truck() {")]
		self.assertIn("omb-ombor", home)
		for dt in ("Warehouse Intake", "KZ Truck Loading", "Egasiz Yuk"):
			self.assertIn(f'data-list="{dt}"', home)

	# 2026-12-14: kompyuterda telefon sahifasiga majburan o'tkazilmaydi; telefonda "Kompyuter oynasi" tugmasi.
	def test_redirect_only_on_phone_and_desktop_switch(self):
		js = open(frappe.get_app_path("logistika", "public", "js", "omborchi_mobil.js")).read()
		handler = js[js.index('$(document).on("page-change"'):js.index("// Formada")]
		self.assertIn("logistika.omborchi.phone()", handler)
		self.assertIn("logistika.omborchi.desktop_mode()", handler)
		page = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertIn("data-desktop", page)
		self.assertIn("logistika.omborchi.set_mode(", page)

	def test_save_values_whitelist_only(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		row = omborchi.get_doc("Warehouse Intake", name)["rows"][0]
		omborchi.save_values("Warehouse Intake", name, frappe.as_json({"fields": {"kirish_vazni": 41.5, "ombor": "X", "tannarx_je": "Y"}, "rows": {row["name"]: 7}}))
		doc = frappe.get_doc("Warehouse Intake", name)
		self.assertEqual(doc.kirish_vazni, 41.5)
		self.assertNotEqual(doc.ombor, "X")
		self.assertFalse(doc.tannarx_je)
		self.assertEqual(doc.items[0].fakt_qty, 7)

	def test_add_photo_requires_own_attached_file(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		url = self.photo("Warehouse Intake", name)
		omborchi.add_photo("Warehouse Intake", name, "Kirish", url, 43.2, 76.9)
		photos = omborchi.get_doc("Warehouse Intake", name)["rasmlar"]
		self.assertEqual([(p["bosqich"], p["rasm"]) for p in photos], [("Kirish", url)])
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photo("Warehouse Intake", name, "Kirish", "/private/files/begona.jpg")
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photo("Warehouse Intake", name, "Noma'lum", url)

	# 2026-12-13: tushirish va ortishda "Yuk rasmi" — bir yo'la 20–30 tagacha (galereyadan ham).
	def test_bulk_cargo_photos(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		urls = [self.photo("Warehouse Intake", name, f"y{i}.jpg") for i in range(3)]
		data = omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": u, "lat": 43.2, "lng": 76.9} for u in urls]))
		self.assertEqual([p["rasm"] for p in data["rasmlar"] if p["bosqich"] == omborchi.YUK_RASMI], urls)
		self.assertIn(omborchi.YUK_RASMI, omborchi.BOSQICHLAR["KZ Truck Loading"])
		self.assertIn(omborchi.YUK_RASMI, frappe.get_meta("Ombor Rasm").get_field("bosqich").options.split("\n"))
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": "/private/files/begona.jpg"}]))
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photos("Warehouse Intake", name, "Noma'lum", frappe.as_json([{"url": urls[0]}]))

	def test_bulk_cargo_photos_limit(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		urls = [self.photo("Warehouse Intake", name, f"y{i}.jpg") for i in range(3)]
		with patch.object(omborchi, "YUK_RASMI_MAX", 2):
			omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": urls[0]}, {"url": urls[1]}]))
			with self.assertRaises(frappe.ValidationError):
				omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": urls[2]}]))

	def test_page_uploads_many_cargo_photos(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertIn("logistika.erp_for_logistics.omborchi.add_photos", js)
		self.assertIn('class="omb-gallery" accept="image/*" multiple', js)

	def test_submit_intake_then_loading(self):
		od = self._od(20)
		name = omborchi.start_intake(base.PLATE)
		omborchi.submit("Warehouse Intake", name)
		self.assertTrue(frappe.db.exists("Ombor Harakati", {"reference_name": name}))
		frappe.get_doc({"doctype": "Truck Dispatch", "order": od.order, "mashina_raqami": KZ}).insert(ignore_permissions=True)
		self.assertIn({"order": od.order, "kz_truck": KZ}, [{"order": o["order"], "kz_truck": o["kz_truck"]} for o in omborchi.kz_options()])
		kzl = omborchi.start_loading(od.order, KZ)
		data = omborchi.get_doc("KZ Truck Loading", kzl)
		self.assertTrue(data["rows"])
		omborchi.save_values("KZ Truck Loading", kzl, frappe.as_json({"fields": {"bosh_vazn": 15, "chiqish_vazn": 30}, "rows": {r["name"]: r["quantity"] for r in data["rows"]}}))
		data = omborchi.get_doc("KZ Truck Loading", kzl)
		self.assertEqual(data["tarozi_yuk_vazni"], 15)
		self.assertGreater(data["hisob_tonna"], 0)
		omborchi.submit("KZ Truck Loading", kzl)
		self.assertEqual(frappe.db.get_value("KZ Truck Loading", kzl, "docstatus"), 1)

	# 2026-12-14: telefonda KZ ortishda haydovchi hujjatlari (pasport, skat) rasmi — Truck Dispatch'ga (10 tagacha).
	def _kzl_with_td(self):
		od = self._od(20)
		omborchi.submit("Warehouse Intake", omborchi.start_intake(base.PLATE))
		td = frappe.get_doc({"doctype": "Truck Dispatch", "order": od.order, "mashina_raqami": KZ}).insert(ignore_permissions=True)
		return omborchi.start_loading(od.order, KZ), td.name

	def test_loading_driver_document_photos_go_to_dispatch(self):
		from logistika.erp_for_logistics import td_hujjat

		kzl, td = self._kzl_with_td()
		self.assertEqual(omborchi.get_doc("KZ Truck Loading", kzl)["td"], td)
		urls = [self.photo("KZ Truck Loading", kzl, f"p{i}.jpg") for i in range(2)]
		data = omborchi.add_td_photos(kzl, frappe.as_json([{"url": u} for u in urls]))
		self.assertEqual(data["td_rasmlar"], urls)
		self.assertEqual([r.rasm for r in frappe.get_doc("Truck Dispatch", td).hujjat_rasmlari], urls)
		for u in urls:  # fayl endi Truck Dispatch'niki — LD / paket orqali ochiladi
			self.assertEqual(frappe.db.get_value("File", {"file_url": u}, ["attached_to_doctype", "attached_to_name"]), ("Truck Dispatch", td))
		ld_like = frappe._dict(order=frappe.db.get_value("Truck Dispatch", td, "order"), kz_truck=KZ)
		self.assertEqual([u for _l, u in td_hujjat._files(ld_like)[1]], urls)
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_td_photos(kzl, frappe.as_json([{"url": "/private/files/begona.jpg"}]))

	def test_loading_driver_document_photos_limit(self):
		from logistika.erp_for_logistics.doctype.truck_dispatch import truck_dispatch

		kzl, td = self._kzl_with_td()
		urls = [self.photo("KZ Truck Loading", kzl, f"p{i}.jpg") for i in range(3)]
		with patch.object(truck_dispatch, "MAX_RASM", 2):
			omborchi.add_td_photos(kzl, frappe.as_json([{"url": urls[0]}, {"url": urls[1]}]))
			with self.assertRaises(frappe.ValidationError):
				omborchi.add_td_photos(kzl, frappe.as_json([{"url": urls[2]}]))
		self.assertEqual(len(frappe.get_doc("Truck Dispatch", td).hujjat_rasmlari), 2)

	def test_loading_driver_document_photos_need_dispatch(self):
		kzl, td = self._kzl_with_td()
		frappe.db.delete("Truck Dispatch", td)  # keyin o'chirilgan
		self.assertIsNone(omborchi.get_doc("KZ Truck Loading", kzl)["td"])
		url = self.photo("KZ Truck Loading", kzl)
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_td_photos(kzl, frappe.as_json([{"url": url}]))

	def test_page_has_driver_document_upload(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertIn("logistika.erp_for_logistics.omborchi.add_td_photos", js)
		self.assertIn('class="omb-td-gallery" accept="image/*" multiple', js)

	def test_role_required(self):
		with patch.object(omborchi.frappe, "get_roles", return_value=["Zakaz oluvchi"]):
			with self.assertRaises(frappe.PermissionError):
				omborchi.home()


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestOmborchiApi.__dict__:
		setattr(TestOmborchiApi, _name, None)


class TestOmborchiKutilayotgan(base.TestTannarx):
	"""2026-12-14: telefonda omborchi ro'yxatida yo'lga chiqqanlar turmasin — Warehouse Intake'da yuki hali to'liq
	ortilmaganlar, KZ Truck Loading'da KZ furasi hali yo'lga chiqmaganlar (qoralamalar har doim)."""

	def _depart(self, kz):
		kzt = self._transit(kz)
		frappe.db.set_value("KZ Transit", kzt.name, {"holati": "Yo'lda", "yolga_chiqqan_vaqt": frappe.utils.now_datetime()})

	def test_intake_stays_until_fully_loaded(self):
		od = self._od(20)
		wi = self._intake([(od, 100)])
		self.assertIn(wi.name, omborchi.kutilayotgan("Warehouse Intake"))
		self._loading(od, 60, KZ)
		self.assertIn(wi.name, omborchi.kutilayotgan("Warehouse Intake"))  # 40 tasi hali omborda
		self._loading(od, 40, base.KZ_B)
		self.assertNotIn(wi.name, omborchi.kutilayotgan("Warehouse Intake"))

	def test_loading_stays_until_truck_departs(self):
		od = self._od(20)
		self._intake([(od, 100)])
		kzl = self._loading(od, 100, KZ)
		self.assertIn(kzl.name, omborchi.kutilayotgan("KZ Truck Loading"))
		self._depart(KZ)
		self.assertNotIn(kzl.name, omborchi.kutilayotgan("KZ Truck Loading"))

	def test_phone_home_has_no_dosmotr_list(self):
		"""2026-12-14: telefon bosh sahifasida "Ortilgan — dosmotr kutilmoqda" ro'yxati yo'q — kerak bo'lsa
		KZ Truck Loading formasidagi "🛃 Dosmotrga tushdi" tugmasi."""
		self.assertNotIn("dosmotr", omborchi.home())
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertNotIn("data-dosmotr", js)
		form = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_truck_loading", "kz_truck_loading.js")).read()
		self.assertIn('"logistika.erp_for_logistics.omborchi.mark_dosmotr"', form)

	def test_other_doctype_refused(self):
		self.assertRaises(frappe.ValidationError, omborchi.kutilayotgan, "Order")

	def test_phone_lists_filter_by_plate_and_show_plate(self):
		for dt, field in (("warehouse_intake", "fura"), ("kz_truck_loading", "kz_truck")):
			js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", dt, f"{dt}_list.js")).read()
			self.assertIn("logistika.omborchi.phone_list(", js)
		mobil = open(frappe.get_app_path("logistika", "public", "js", "omborchi_mobil.js")).read()
		self.assertIn('"logistika.erp_for_logistics.omborchi.kutilayotgan"', mobil)
		# Telefonda qator ostida Order emas, sana va mashina raqami (prodda saqlangan ustun sozlamasidan qat'i nazar).
		self.assertIn("listview.get_mobile_columns = function", mobil)


for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestOmborchiKutilayotgan):
		setattr(TestOmborchiKutilayotgan, _name, None)
