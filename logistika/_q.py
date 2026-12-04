import frappe
def run():
    print(frappe.db.sql("select count(*), count(distinct sales_invoice) from `tabXitoy Eksport Hujjati` where ifnull(sales_invoice,'')!=''"))
