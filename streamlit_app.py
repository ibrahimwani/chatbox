import re
from html import escape
import hashlib
import os
from pathlib import Path
import streamlit.components.v1 as components
import streamlit as st
from engine import EXAMPLES, answer, database, gemini, ingest
from sample import sample_bytes
from factory_modules import MODULES, show_module, show_records
from document_index import DocumentIndex

st.set_page_config(page_title="FactoryDesk | Drawing Room",page_icon="⚙️",layout="wide")
st.html("""<style>
.stApp{background:#f1f5f9}.stMainBlockContainer{max-width:1800px;padding:4.25rem 1.3rem 1.2rem}.stAppHeader{background:#f1f5f9}
.brand{font:750 26px system-ui;color:#152630;letter-spacing:-1px}.brand b{color:#ff7969}
.st-key-nav button{color:white;background:#163945;border-color:#375763}.st-key-nav button[aria-pressed=true]{background:#506772}
.st-key-deskchat,.st-key-dataarea{background:white;color:#152630;border-radius:14px;padding:20px;border:1px solid #dae3e5}
.st-key-deskchat [data-testid="stChatMessage"] :is(p,pre,code,li,td,th){color:#162734}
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
with st.sidebar:
    st.header("FactoryDesk 2.0")
    page = st.radio("Workspace", ("Chat", "Drawing Room", "BOM", "Records", *MODULES), index=1, key="nav")
with docs:
    menu=st.popover("Documents",icon=":material/description:")
provider = (setting("AI_PROVIDER") or ("gemini" if setting("GEMINI_API_KEY") else "openai" if setting("OPENAI_API_KEY") else "gemini")).lower()
key = setting("OPENAI_API_KEY" if provider == "openai" else "GEMINI_API_KEY")
model = setting("OPENAI_MODEL" if provider == "openai" else "GEMINI_MODEL")

with menu:
    st.header("Source files")
    st.caption("Readable formats: CSV, XLSX, PDF, DOCX, DOC, ODT, RTF, TXT, Markdown, LOG and JSON.")
    uploads = st.file_uploader("Add factory records", accept_multiple_files=True)
    uploaded = []
    failed = False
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
                failed = True
                s.history.append((None, f"**{escape(f.name)}** could not be read.\n\n{escape(str(exc))}", []))
                s.hashes[f.name] = digest
    if uploaded:
        s.source_files = list(dict.fromkeys([name for name in s.get("source_files", []) if name != "Factory demo.xlsx"] + uploaded))
    if (uploaded or failed) and page != "Chat":
        s.open_upload_chat = True
        st.rerun()
    available=[r[0] for r in s.db.execute("SELECT DISTINCT file FROM evidence")]
    if "source_files" not in s:
        s.source_files = [name for name in available if name != "Factory demo.xlsx"] or available
    files = st.multiselect("Use these files", available, key="source_files")
    for name in files:
        ix = s.indexes[name]
        st.success(f"{name}: analyzed {len(ix.rows):,} readable records. Ready for questions.")
    st.download_button("Download demo workbook",sample_bytes(),"Factory demo.xlsx")
    st.caption("Uploads are kept for this browser session. General questions send selected records to the configured AI provider.")
    if st.button("Clear session records and chat"):
        s.db.close()
        s.clear()
        st.rerun()

def show_reply(reply, refs, uploaded=False):
    st.write(reply)
    if uploaded and refs:
        report = "\n\n".join(f"{loc}\n{body}" for _, (_, loc, body) in refs)
        st.html(f'<pre style="color:#162734;background:#f2f4f5;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;margin:0">{escape(report)}</pre>')
        return
    if refs:
        with st.expander("Show source records"):
            for i, (name, loc, body) in refs:
                st.text(f"[{i}] {name} - {loc}\n{body}")

if page in MODULES and page != "AI Factory Manager":
    with st.container(key="dataarea"):
        selected_indexes = [s.indexes[name] for name in files]
        source_rows = [row for index in selected_indexes for row in index.rows]
        show_module(st, page, source_rows)
        if source_rows:
            with st.expander(f"All selected document records ({len(source_rows):,})"):
                show_records(st, source_rows, f"{page}_all")
            scope = tuple((name, s.hashes.get(name)) for name in files)
            question = st.chat_input("Ask this module about your documents", key="module_question")
            if question:
                try:
                    reply, refs = answer(s.db, question, files, key, model, selected_indexes, provider)
                except (ValueError, OSError) as exc:
                    reply, refs = str(exc), []
                s.module_reply = (page, scope, question, reply, refs)
                s.history.append((question, reply, refs))
            result = s.get("module_reply")
            if result and result[:2] == (page, scope):
                with st.chat_message("user"):
                    st.write(result[2])
                with st.chat_message("assistant"):
                    show_reply(result[3], result[4])
    st.stop()

if page in ("BOM","Records"):
    with st.container(key="dataarea"):
        if page=="BOM":
            st.subheader("Bill of materials")
            st.caption("See which components go into a product and the quantity required per assembly.")
            bom_rows = [
                {"File": name, "Location": location, "Record": body}
                for filename in files
                for name, location, body in s.indexes[filename].rows
                if re.search(r"\b(?:bom|bill of materials)\b", location.replace("_", " "), re.I)
            ]
            if bom_rows:
                st.dataframe(bom_rows, hide_index=True)
                st.stop()
            if any(name != "Factory demo.xlsx" for name in files):
                st.info("The selected files have no sheet named BOM or Bill of Materials.")
            st.caption("Built-in example · FL-1001 flange assembly")
            st.dataframe([{"Part":part,"Description":label,"Quantity":qty} for part,label,qty in [("FL-10","Flange body",1),("BR-20","Bolt, M10 × 20",4),("WS-10","Washer, M10",4)]],hide_index=True)
        else:
            st.subheader("Source records")
            st.caption("Browse the extracted rows and sections from your selected documents.")
            st.dataframe([{"File":r[0],"Location":r[1],"Record":r[2]} for name in files for r in s.indexes[name].rows],hide_index=True)
    st.stop()
if page=="Drawing Room":
    st.subheader("Drawing Room")
    st.caption("Explore the demo assembly drawing and find source records for its highlighted part.")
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
        st.subheader("AI Factory Manager" if page == "AI Factory Manager" else "Chat")
        st.caption(MODULES[page][1] if page in MODULES else "Ask a question by text or voice and see the source records behind the answer.")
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
