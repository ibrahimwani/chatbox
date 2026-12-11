import re
from html import escape
import hashlib
import os
from pathlib import Path
import streamlit.components.v1 as components
import streamlit as st
from engine import EXAMPLES, answer, database, gemini, ingest
from sample import sample_bytes
from document_index import DocumentIndex
from factory_records import factory_page, connect, initialize
from contextlib import closing
import sqlite3

st.set_page_config(page_title="FactoryDesk | Drawing Room",page_icon="⚙️",layout="wide")
st.html("""<style>
.stApp{background:#092630}.stMainBlockContainer{max-width:1800px;padding:4.25rem 1.3rem 1.2rem}.stAppHeader{background:#092630}
.brand{font:750 26px system-ui;color:white;letter-spacing:-1px}.brand b{color:#ff7969}
.st-key-nav button{color:white;background:#163945;border-color:#375763}.st-key-nav button[aria-pressed=true]{background:#506772}
.st-key-deskchat,.st-key-dataarea{background:white;color:#152630;border-radius:14px;padding:20px;border:1px solid #dae3e5}
/* Match text to the light chat surfaces in both Streamlit themes. */
.st-key-deskchat [data-testid="stChatMessage"] :is(p,li,pre,code,span,td,th),
.st-key-deskchat [data-testid="stText"],
.st-key-deskchat [data-testid="stText"] pre{color:#162734}
.st-key-deskchat [data-testid="stText"] pre{white-space:pre-wrap;overflow-wrap:anywhere}
.part{display:flex;align-items:center;gap:14px;border:1px solid #dde5e8;border-radius:12px;background:#f6f8fa;padding:14px}.part i{font-size:29px;background:#e3ebee;border-radius:8px;padding:12px}.part strong{font:700 24px system-ui}.part small{color:#476674}
[data-testid=stChatMessage]{max-width:95%;background:#f2f4f5;margin-bottom:14px;border-radius:14px;color:#162734}
[data-testid=stChatMessage]:has([data-testid=stChatMessageAvatarUser]){margin-left:auto;background:#dfecff;flex-direction:row-reverse;width:fit-content}
[data-testid=stChatInputSubmitButton]{background:#ff7969!important;color:white!important;border-radius:8px}
@media(max-width:740px){.stMainBlockContainer{padding:4.25rem .65rem .65rem}.st-key-deskchat{padding:.7rem}}
</style>""")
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

if s.pop("open_upload_chat", False):
    s.nav = "Chat"
brand, navigation, docs = st.columns([1.4,3.5,1])
with brand:
    st.html('<div class="brand"><b>◢</b> FactoryDesk</div>')
with navigation:
    page=st.segmented_control("Workspace",["Chat","Drawing Room","BOM","Records","Factory"],default="Drawing Room",label_visibility="collapsed",key="nav") or "Drawing Room"
with docs:
    menu=st.popover("Documents",icon=":material/description:")
provider = (setting("AI_PROVIDER") or ("gemini" if setting("GEMINI_API_KEY") else "openai" if setting("OPENAI_API_KEY") else "gemini")).lower()
key = setting("OPENAI_API_KEY" if provider == "openai" else "GEMINI_API_KEY")
model = setting("OPENAI_MODEL" if provider == "openai" else "GEMINI_MODEL")

factory_path = setting("FACTORY_DB_PATH")
allowed = {email.strip().casefold() for email in (setting("FACTORY_ADMIN_EMAILS") or "").split(",") if email.strip()}
factory_access = bool(factory_path and allowed and st.user.is_logged_in
                      and str(st.user.get("email", "")).casefold() in allowed
                      and st.user.get("email_verified") is True)

with menu:
    st.header("Source files")
    st.caption("Readable formats: CSV, XLSX, PDF, DOCX, DOC, ODT, RTF, TXT, Markdown, LOG and JSON.")
    uploads = st.file_uploader("Add factory records", accept_multiple_files=True)
    uploaded = []
    for f in uploads:
        raw=f.getvalue()
        digest=hashlib.sha256(raw).hexdigest()
        if s.hashes.get(f.name)!=digest:
            try:
                with st.spinner("Analyzing document…"):
                    ingest(s.db,f.name,raw)
                    s.indexes[f.name] = DocumentIndex(s.db, f.name)
                    s.answers.clear()
                    rows = s.indexes[f.name].rows
                    details = f"{Path(f.name).suffix.upper().lstrip('.')} · {len(raw):,} bytes · {len(rows):,} extracted records"
                    s.history.append((None, f"**{escape(f.name)}**\n\n{details}", list(enumerate(rows, 1))))
                    uploaded.append(f.name)
                s.hashes[f.name]=digest
            except Exception as exc:
                st.error(f"{f.name}: {exc}")
    if uploaded:
        s.selected_sources = list(dict.fromkeys([n for n in s.get("selected_sources", []) if n != "Factory demo.xlsx"] + uploaded))
    if uploaded and page != "Chat":
        s.open_upload_chat = True
        st.rerun()
    available=[r[0] for r in s.db.execute("SELECT DISTINCT file FROM evidence")]
    if "selected_sources" not in s:
        s.selected_sources = [n for n in available if n != "Factory demo.xlsx"] or available
    files = st.multiselect("Use these files", available, key="selected_sources")
    for name in files:
        ix = s.indexes[name]
        st.success(f"{name}: analyzed {len(ix.rows):,} readable records. Ready for questions.")
    st.download_button("Download demo workbook",sample_bytes(),"Factory demo.xlsx")
    st.caption("Uploads are kept for this browser session. General questions send selected records to the configured AI provider.")
    if st.button("Clear session records and chat"):
        s.db.close()
        s.clear()
        st.rerun()

def machine_count(question):
    intent = re.fullmatch(r"(?:(?:how many|count|number of|total)\s+)(?:(registered|running|idle|maintenance|breakdown)\s+)?machines?(?: (?:are )?(running|idle|under maintenance|in breakdown|registered|there))?[?.!]*", question.strip(), re.I)
    if not intent:
        return None
    if not factory_access:
        return "Factory machine counts require a configured database and an approved sign-in.", []
    status = next((value.lower() for value in intent.groups() if value), "")
    status = {"under maintenance": "maintenance", "in breakdown": "breakdown"}.get(status, status)
    try:
        initialize(factory_path)
        with closing(connect(factory_path)) as db:
            if status in ("", "registered", "there"):
                count = db.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
                return f"Registered machines: {count}.", []
            count = db.execute("SELECT COUNT(*) FROM machines WHERE lower(status)=?", (status,)).fetchone()[0]
            return f"Machines with status {status}: {count}.", []
    except sqlite3.Error:
        return "The Factory database is currently unavailable.", []

def show_reply(reply, refs, uploaded=False):
    st.write(reply)
    if uploaded and refs:
        st.text("\n\n".join(f"{loc}\n{body}" for _, (_, loc, body) in refs))
        return
    if refs:
        with st.expander("Show source records"):
            for i, (name, loc, body) in refs:
                st.text(f"[{i}] {name} - {loc}\n{body}")

if page == "Factory":
    with st.container(key="dataarea"):
        st.caption("Machine registry and readings. Uploaded workbooks are available in Records.")
        if factory_path and allowed:
            if not st.user.is_logged_in:
                if st.button("Sign in for factory records"):
                    st.login()
            elif factory_access:
                factory_page(st, factory_path)
                if st.button("Sign out"):
                    st.logout()
            else:
                st.error("Factory records access requires an approved, verified email.")
        else:
            st.info("Factory records require a database path and an administrator allowlist.")
    st.stop()

if page in ("BOM","Records"):
    with st.container(key="dataarea"):
        if page=="BOM":
            st.subheader("FL-1001 · Bill of materials")
            st.dataframe([{"Part":part,"Description":label,"Quantity":qty} for part,label,qty in [("FL-10","Flange body",1),("BR-20","Bolt, M10 × 20",4),("WS-10","Washer, M10",4)]],hide_index=True)
        else:
            st.subheader("Source records")
            st.dataframe([{"File":r[0],"Location":r[1],"Record":r[2]} for name in files for r in s.indexes[name].rows],hide_index=True)
    st.stop()
if page=="Drawing Room":
    drawing,chat=st.columns([1.58,1],gap="small")
    with drawing:
        components.html(Path(__file__).with_name("drawing_room.html").read_text(encoding="utf-8"),height=630)
else:
    chat=st.container()
with chat,st.container(key="deskchat"):
    if page=="Drawing Room":
        st.html('<div class="part"><i>⚙</i><div><strong>BR-20</strong><br>Bolt, M10 × 20<br><small>FL-1001 · Selected in demo drawing</small></div></div>')
        with st.expander("View part record"):
            matches=[r for name in files for r in s.indexes[name].rows if re.search(r"\bBR-20\b",r[2],re.I)]
            if not matches:
                st.caption("No matching record in the selected files.")
            for name,loc,body in matches:
                st.text(f"{name} · {loc}\n{body}")
    else:
        st.subheader("Chat")
    choice = None
    if files == ["Factory demo.xlsx"]:
        with st.expander("Sample questions"):
            for example in EXAMPLES:
                if st.button(example):
                    choice = example

    transcript = st.container(height=350 if page=="Drawing Room" else 460,border=False)
    if not s.history and files==["Factory demo.xlsx"] and "Factory demo.xlsx" not in s.hashes:
        with transcript, st.chat_message("user"):
            st.write(EXAMPLES[2])
        with transcript, st.chat_message("assistant"):
            show_reply(*answer(s.db,EXAMPLES[2],files,key,model,[s.indexes[files[0]]],provider))
    for question, reply, refs in s.history:
        if question is not None:
            with transcript, st.chat_message("user"):
                st.write(question)
        with transcript, st.chat_message("assistant"):
            show_reply(reply, refs, uploaded=question is None)

    submission = st.chat_input("Ask a follow-up…", accept_audio=True)
    q = (submission.text.strip() if submission else "") or choice
    if submission and submission.audio:
        try:
            voice_key = setting("GEMINI_API_KEY")
            if not voice_key:
                raise ValueError("Voice input requires the app owner's Gemini API key.")
            audio = submission.audio.getvalue()
            if len(audio) > 4_000_000:
                raise ValueError("Recording is too long. Try a shorter question.")
            with st.spinner("Transcribing your question…"):
                spoken = gemini(voice_key, "", [], setting("GEMINI_MODEL"), audio=audio)
            if not spoken:
                raise ValueError("No speech detected. Try recording again.")
            q = " ".join(filter(None, (q, spoken)))
        except (ValueError, OSError) as exc:
            st.warning(str(exc))
            q = None
    if q:
        with transcript, st.chat_message("user"):
            st.write(q)
        with transcript, st.chat_message("assistant"):
            try:
                scope = tuple(sorted((name,s.hashes.get(name,"demo")) for name in files))
                request = q
                previous = s.get("last_answer_context")
                followup = re.search(r"\b(how did you|how was (?:that|this)|show (?:me )?(?:the |your )?(?:work|calculation)|(?:put|show|give) (?:it|this|that|these|the results?) (?:in|as) (?:a )?table|compare (?:them|these|those)|explain (?:it|that|this|your answer))\b", q, re.I)
                if followup and previous and previous[0] == scope:
                    request = f"Previous question: {previous[1]}\nPrevious answer: {previous[2]}\nFollow-up: {q}"
                cache_id = ("table-v2", provider, model, scope, request)
                factory_result = machine_count(q)
                if factory_result is not None:
                    reply, refs = factory_result
                elif cache_id not in s.answers:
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
