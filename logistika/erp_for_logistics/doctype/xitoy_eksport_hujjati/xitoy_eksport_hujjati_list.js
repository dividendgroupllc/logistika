// Xitoy Eksport Hujjati ro'yxati (2026-12-03): holat rangi va butun qator foni — Yakunlandi yashil,
// qo'shimcha hujjat kerak — to'q sariq, brokerda / to'lov kutilmoqda — ko'k, qoralama — oddiy.
const XEH_STATUS = {
	Qoralama: { color: "gray" },
	Brokerda: { color: "blue", bg: "var(--bg-blue, #eef4ff)" },
	"Qo'shimcha hujjat kerak": { color: "orange", bg: "var(--bg-orange, #fff4e6)" },
	"To'lov kutilmoqda": { color: "purple", bg: "var(--bg-purple, #f3edff)" },
	Yakunlandi: { color: "green", bg: "var(--bg-green, #e9f9ee)" },
};

frappe.listview_settings["Xitoy Eksport Hujjati"] = {
	add_fields: ["status"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		const s = XEH_STATUS[doc.status] || { color: "gray" };
		return [__(doc.status || "Qoralama"), s.color, `status,=,${doc.status}`];
	},
	refresh(listview) {
		const status = {};
		(listview.data || []).forEach((d) => (status[d.name] = d.status));
		listview.$result.find(".list-row-container").each((i, el) => {
			const $row = $(el);
			const raw = $row.find(".list-row-checkbox").attr("data-name") || "";
			let name = raw;
			try {
				name = decodeURIComponent(raw);
			} catch (e) {
				/* nom o'zi */
			}
			const bg = (XEH_STATUS[status[name]] || {}).bg || "";
			$row.find(".list-row").css("background-color", bg);
		});
	},
};
