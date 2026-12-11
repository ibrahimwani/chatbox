import re
from io import BytesIO
from pathlib import Path
from openpyxl import Workbook

MODULES = {
    "AI Factory Manager": ("factory|machine|operation", "Ask questions about selected factory records in Chat."),
    "AI Machine Failure Prediction": ("temperature|vibration|failure|operating hours", "Review readings and failure history. Risk scoring requires labeled failure data."),
    "Smart Maintenance Management": ("maintenance|breakdown|technician", "Review maintenance and breakdown records."),
    "AI Production Analytics": ("production|planned qty|produced qty|downtime", "Review production, output targets, and downtime."),
    "Smart Inventory Management": ("inventory|stock|spare parts", "Review stock balances and movements."),
    "AI Factory Safety Assistant": ("safety|hazard|incident|ppe", "Review safety records and inspection evidence."),
    "Intelligent Factory Automation": ("notification|reminder|alert", "Review logged alerts. Scheduled delivery requires an automation service."),
    "Advanced Factory Dashboard": ("machine|production|inventory|maintenance|breakdown", "Review selected factory records or open the machine registry."),
    "User Management and Security": ("activity log|audit log", "The machine registry uses administrator sign-in. Role administration is pending."),
    "Advanced AI Features": ("manual|inspection|production|maintenance", "Chat supports document questions and voice transcription."),
    "AI Digital Twin Factory": ("machine|temperature|vibration", "Review machine evidence and recorded readings."),
    "AI Quality Inspection": ("quality|inspection|defect|scratch|rejection", "Review inspection records. Image defect detection is pending."),
    "IoT Sensor Integration": ("sensor|temperature|vibration|pressure|humidity", "Review sensor logs. Live data requires a device connection."),
    "AI Energy Optimization": ("energy|electricity|kwh", "Review energy usage and consumption records."),
    "AI Supply Chain Management": ("supplier|procurement|purchase order|delivery", "Review supplier, purchase, and delivery records."),
    "AI Production Scheduling": ("schedule|work order|job|shift", "Review schedules and work-order records."),
    "Smart Maintenance Guide": ("manual|maintenance|checklist", "Upload manufacturer manuals and ask about procedures in Chat."),
    "AI Sustainability Monitor": ("water|waste|carbon|emissions|energy|electricity", "Review consumption and waste records.")
}

def module_records(module, rows):
    pattern = re.compile(r"\b(?:" + MODULES[module][0] + r")\b", re.I)
    return [row for row in rows if pattern.search(Path(row[0]).stem.replace("_", " ") + " " + row[1] + " " + row[2])]

def excel_export(records):
    book = Workbook()
    sheet = book.active
    sheet.title = "Source records"
    sheet.append(("File", "Location", "Record"))
    for record in records:
        sheet.append(record)
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"
    output = BytesIO()
    book.save(output)
    return output.getvalue()

def show_records(st, records, key):
    if not records:
        return
    page_size = 20
    pages = (len(records) + page_size - 1) // page_size
    page = st.selectbox("Record page", range(1, pages + 1),
                        format_func=lambda number: f"{number} of {pages}", key=f"{key}_page")
    start = (page - 1) * page_size
    visible = records[start:start + page_size]
    st.caption(f"Records {start + 1:,}–{start + len(visible):,} of {len(records):,}")
    st.dataframe([{"File": name, "Location": location, "Record": body}
                  for name, location, body in visible], hide_index=True, height=440)
    row = st.selectbox("Read a full record", range(len(visible)), index=None,
                       format_func=lambda i: f"{start + i + 1}. {visible[i][1]}",
                       key=f"{key}_row_{page}")
    if row is not None:
        name, location, body = visible[row]
        st.text(f"{name} · {location}")
        st.text(body)

def show_module(st, module, rows):
    st.subheader(module)
    st.caption(MODULES[module][1])
    records = module_records(module, rows)
    st.metric("Matching source records", len(records))
    if not records:
        st.info("Use Documents to upload and select source files for this module.")
        return
    show_records(st, records, module)
    st.download_button("Download source records (.xlsx)", lambda: excel_export(records),
                       "factorydesk-records.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
