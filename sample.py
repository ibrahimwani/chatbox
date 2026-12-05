from io import BytesIO
from openpyxl import Workbook

def sample_bytes():
    book = Workbook()
    book.remove(book.active)
    tables = [
        ("Orders", ["Job","Vendor","Part","Assigned","Quantity"], ["J-104","Vendor A","Shaft","2026-06-01",10]),
        ("Production", ["Job","Completed","Operation"], ["J-104","2026-06-05","Grinding"]),
        ("Inspection", ["Job","Accepted","Rework","Reason"], ["J-104",8,2,"oversize diameter"]),
        ("Invoices", ["Customer","Invoice","Quantity","Unit price INR","Paid INR"], ["Customer A","INV-42",10,500,3000]),
        ("Inventory", ["Part","Opening","Received","Issued"], ["BR-20",12,20,10])
    ]
    for title,header,row in tables:
        sheet = book.create_sheet(title)
        sheet.append(header)
        sheet.append(row)
    data = BytesIO()
    book.save(data)
    return data.getvalue()
