// Rangli ro'yxatlar (2026-12-03): hujjat holati yorlig'i (indicator) va butun qator foni bir xil
// rangda; kulrang yo'q — qoralama sariq, jarayon ko'k/binafsha/moviy, muammo qizil/to'q sariq,
// tayyor yashil. Har doctype'ning *_list.js fayli logistika.rangli.list(...) ni chaqiradi.
frappe.provide("logistika.rangli");

logistika.rangli.COLORS = ["green", "blue", "orange", "red", "yellow", "purple", "pink", "cyan", "light-blue"];
const RANG_BG = {
	green: "#e4f5e9",
	blue: "#e8f0fe",
	orange: "#fff1e7",
	red: "#fde8e8",
	yellow: "#fff8db",
	purple: "#f1ebff",
	pink: "#fde8f3",
	cyan: "#e2f7fb",
	"light-blue": "#e8f4fd",
};
const DOCSTATUS = { 0: ["Qoralama", "yellow"], 1: ["Tasdiqlangan", "green"], 2: ["Bekor qilingan", "red"] };

// opts: field (holat maydoni), colors ({qiymat: rang}), keep_indicator (doctype o'z indikatorini qoldiradi),
// legend ([[yorliq, rang], ...] — tepadagi ranglar izohi; berilmasa colors/docstatus'dan tuziladi)
logistika.rangli.list = function (doctype, opts = {}) {
	const s = (frappe.listview_settings[doctype] = frappe.listview_settings[doctype] || {});
	s.add_fields = Array.from(new Set([...(s.add_fields || []), ...(opts.field ? [opts.field] : []), "docstatus"]));
	s.has_indicator_for_draft = 1;
	if (!opts.keep_indicator) {
		s.get_indicator = (doc) => {
			if (doc.docstatus === 2) return [__(DOCSTATUS[2][0]), "red", "docstatus,=,2"];
			const value = opts.field ? doc[opts.field] : null;
			if (value) return [__(value), (opts.colors || {})[value] || (doc.docstatus === 1 ? "green" : "blue"), `${opts.field},=,${value}`];
			const [label, color] = DOCSTATUS[doc.docstatus || 0];
			return [__(label), color, `docstatus,=,${doc.docstatus || 0}`];
		};
	}
	const prev = s.refresh;
	s.refresh = (listview) => {
		prev && prev(listview);
		logistika.rangli.paint(listview);
		logistika.rangli.legend(listview, opts.legend || default_legend(listview, opts));
	};
};

function default_legend(listview, opts) {
	if (!opts.field) return Object.values(DOCSTATUS);
	const items = Object.entries(opts.colors || {});
	if (listview.meta && listview.meta.is_submittable) items.push(DOCSTATUS[2]);
	return items;
}

// Ranglar izohi (2026-12-07): ro'yxat tepasida — qaysi rang nimani bildiradi.
logistika.rangli.legend = function (listview, items) {
	if (!items || !items.length || listview.$frappe_list.find(".rangli-izoh").length) return;
	const esc = frappe.utils.escape_html;
	const chips = items
		.map(([label, color]) => `<span class="indicator-pill ${esc(color)}" style="margin:2px 6px 2px 0">${esc(__(label))}</span>`)
		.join("");
	listview.$result.before(
		`<div class="rangli-izoh" style="padding:8px 15px;border-bottom:1px solid var(--border-color)">
			<span class="text-muted small" style="margin-right:8px">${__("Ranglar")}:</span>${chips}</div>`
	);
};

logistika.rangli.paint = function (listview) {
	listview.$result.find(".list-row-container").each((i, el) => {
		const pill = $(el).find(".indicator-pill")[0];
		const color = pill && logistika.rangli.COLORS.find((c) => pill.classList.contains(c));
		$(el).find(".list-row").css("background-color", color ? RANG_BG[color] : "");
	});
};
