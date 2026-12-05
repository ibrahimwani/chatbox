import hashlib
import os
import streamlit as st
from engine import EXAMPLES, answer, database, ingest
from sample import sample_bytes

st.set_page_config(page_title="Factory Desk",page_icon="?",layout="centered")
st.title("Factory Desk")
st.caption("Smart manufacturing � Work orders, quality, inventory and payments")
s = st.session_state
if "db" not in s:
    s.db = database()
    s.history = []
    s.hashes = {}
    ingest(s.db,"Factory demo.xlsx",sample_bytes())

def setting(name):
    try:
        return st.secrets.get(name) or os.getenv(name)
    except FileNotFoundError:
        return os.getenv(name)

with st.sidebar:
    st.header("Source files")
    uploads = st.file_uploader("Add factory records", type=["xlsx","pdf","docx"],accept_multiple_files=True)
    for f in uploads:
        raw=f.getvalue()
        digest=hashlib.sha256(raw).hexdigest()
        if s.hashes.get(f.name)!=digest:
            try:
                ingest(s.db,f.name,raw)
                s.hashes[f.name]=digest
            except Exception as exc:
                st.error(f"{f.name}: {exc}")
    available=[r[0] for r in s.db.execute("SELECT DISTINCT file FROM evidence")]
    files=st.multiselect("Use these files",available,default=[n for n in available if n!="Factory demo.xlsx"] or available)
    st.download_button("Download demo workbook",sample_bytes(),"Factory demo.xlsx")
    st.caption("Uploads are kept for this browser session. General questions send the selected records to Gemini.")
    key=setting("GEMINI_API_KEY") or st.text_input("Gemini API key for this session",type="password")
    if st.button("Clear session records and chat"):
        s.db.close()
        s.clear()
        st.rerun()

def show(item):
    q,reply,refs=item
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        st.write(reply)
        with st.expander("Show source records"):
            for i,(name,loc,body) in refs:
                st.text(f"[{i}] {name} � {loc}\n{body}")
for item in s.history:
    show(item)
choice=None
if files==["Factory demo.xlsx"]:
    st.caption("Try a verified example")
    for q in EXAMPLES:
        if st.button(q):
            choice=q
q=st.chat_input("Ask about the selected records") or choice
if q:
    try:
        with st.spinner("Checking the records."):
            reply,refs=answer(s.db,q,files,key,setting("GEMINI_MODEL"))
        item=(q,reply,refs)
        s.history.append(item)
        show(item)
    except Exception as exc:
        st.error(str(exc))
