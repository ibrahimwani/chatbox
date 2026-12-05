import re
import hashlib
import os
import streamlit as st
from engine import EXAMPLES, answer, database, ingest
from sample import sample_bytes
from document_index import DocumentIndex

st.set_page_config(page_title="Factory Desk",page_icon="⚙️",layout="centered")
st.title("⚙ Factory Desk")
st.html("""<style>
[data-testid="stChatMessage"] {max-width:90%; margin:0 auto 1rem 0; padding:1rem; border-radius:1rem;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {width:fit-content; margin:0 0 1rem auto; background:rgba(85,135,220,.14); flex-direction:row-reverse;}
</style>""")
st.caption("Smart manufacturing · Work orders, quality, inventory and payments")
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
    st.caption("Uploads are kept for this browser session. General questions send selected records to the configured AI provider.")
    provider = (setting("AI_PROVIDER") or ("gemini" if setting("GEMINI_API_KEY") else "openai" if setting("OPENAI_API_KEY") else "gemini")).lower()
    key = setting("OPENAI_API_KEY" if provider == "openai" else "GEMINI_API_KEY")
    model = setting("OPENAI_MODEL" if provider == "openai" else "GEMINI_MODEL")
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
            scope = tuple(sorted((name,s.hashes.get(name,"demo")) for name in files))
            request = q
            previous = s.get("last_answer_context")
            followup = re.search(r"\b(how did you|how was (?:that|this)|show (?:me )?(?:the |your )?(?:work|calculation)|(?:put|show|give) (?:it|this|that|these|the results?) (?:in|as) (?:a )?table|compare (?:them|these|those)|explain (?:it|that|this|your answer))\b", q, re.I)
            if followup and previous and previous[0] == scope:
                request = f"Previous question: {previous[1]}\nPrevious answer: {previous[2]}\nFollow-up: {q}"
            cache_id = ("table-v2", provider, model, scope, request)
            if cache_id not in s.answers:
                reply, refs = answer(s.db, request, files, key, model, [s.indexes[name] for name in files], provider)
                s.answers[cache_id] = (reply.split("\n\nUsage notice:")[0], refs)
            else:
                reply, refs = s.answers[cache_id]
            if not followup:
                s.last_answer_context = (scope, q, reply)
        except Exception as exc:
            reply, refs = str(exc), []
        show_reply(reply, refs)
    s.history.append((q, reply, refs))
