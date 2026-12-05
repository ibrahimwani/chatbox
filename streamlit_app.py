import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import hashlib
import os
import streamlit as st
from engine import EXAMPLES, answer, database, ingest
from sample import sample_bytes
from document_index import DocumentIndex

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

if "indexes" not in s:
    s.indexes = {name: DocumentIndex(s.db, name) for (name,) in s.db.execute("SELECT DISTINCT file FROM evidence")}
    s.answers = {}

with st.sidebar:
    st.header("Source files")
    uploads = st.file_uploader("Add factory records", type=["xlsx","pdf","docx"],accept_multiple_files=True)
    for f in uploads:
        raw=f.getvalue()
        digest=hashlib.sha256(raw).hexdigest()
        if s.hashes.get(f.name)!=digest:
            try:
                with st.spinner("Analyzing document…"):
                    ingest(s.db,f.name,raw)
                    s.indexes[f.name] = DocumentIndex(s.db, f.name)
                    s.answers.clear()
                s.hashes[f.name]=digest
            except Exception as exc:
                st.error(f"{f.name}: {exc}")
    available=[r[0] for r in s.db.execute("SELECT DISTINCT file FROM evidence")]
    files=st.multiselect("Use these files",available,default=[n for n in available if n!="Factory demo.xlsx"] or available)
    for name in files:
        ix = s.indexes[name]
        st.success(f"{name}: analyzed {len(ix.rows):,} readable records. Ready for questions.")
    st.download_button("Download demo workbook",sample_bytes(),"Factory demo.xlsx")
    st.caption("Uploads are kept for this browser session. General questions send the selected records to Gemini.")
    key = setting("GEMINI_API_KEY")
    if not key:
        with st.form("key_form"):
            key = st.text_input("Gemini API key for this session", type="password").strip()
            validate = st.form_submit_button("Validate key")
        if validate:
            if not key:
                s.key_status = ("warning", "Enter your Gemini key.")
            else:
                request = Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", headers={"x-goog-api-key": key})
                try:
                    with urlopen(request, timeout=12) as response:
                        json.load(response)
                    s.key_status = ("success", "Gemini key is valid.")
                except HTTPError as err:
                    if err.code == 400:
                        s.key_status = ("error", "Key rejected. Check and re-enter it.")
                    elif err.code == 403:
                        s.key_status = ("error", "Gemini denied access. Check key permissions.")
                    else:
                        s.key_status = ("warning", "Check unavailable. Try again.")
                except (OSError, ValueError):
                    s.key_status = ("warning", "Check unavailable. Try again.")
        if "key_status" in s:
            level, message = s.key_status
            getattr(st, level)(message)
    if st.button("Clear session records and chat"):
        s.db.close()
        s.clear()
        st.rerun()

def show_reply(reply, refs):
    st.write(reply)
    if refs:
        with st.expander("Show source records"):
            for i, (name, loc, body) in refs:
                st.text(f"[{i}] {name} - {loc}\n{body}")

choice = None
if files == ["Factory demo.xlsx"]:
    st.caption("Try a verified example")
    for example in EXAMPLES:
        if st.button(example):
            choice = example

for question, reply, refs in s.history:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        show_reply(reply, refs)

q = st.chat_input("Ask about the selected records") or choice
if q:
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        try:
            cache_id = (tuple(sorted(files)), " ".join(q.split()))
            if cache_id not in s.answers:
                reply, refs = answer(s.db, q, files, key, setting("GEMINI_MODEL"), [s.indexes[name] for name in files])
                s.answers[cache_id] = (reply, refs)
            reply, refs = s.answers[cache_id]
        except Exception as exc:
            reply, refs = str(exc), []
        show_reply(reply, refs)
    s.history.append((q, reply, refs))
