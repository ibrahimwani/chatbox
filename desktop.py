import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from engine import EXAMPLES, answer, database, ingest
from sample import sample_bytes

def main():
    root=tk.Tk()
    root.title("Factory Desk | Smart Manufacturing")
    root.geometry("860x735")
    box=ttk.Frame(root,padding=18)
    box.pack(fill="both",expand=True)
    folder=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"FactoryDesk"
    folder.mkdir(exist_ok=True)
    db=database(folder/"records.sqlite")
    ingest(db,"Factory demo.xlsx",sample_bytes())
    pool=ThreadPoolExecutor(max_workers=1)
    ttk.Label(box,text="Factory Desk",font=("Segoe UI",22,"bold")).pack(anchor="w")
    ttk.Label(box,text="Select the records to use. General questions send the selected records to Gemini.").pack(anchor="w")
    sources=tk.Listbox(box,height=5,selectmode="extended",exportselection=False)
    sources.pack(fill="x",pady=5)
    def refresh(selected):
        sources.delete(0,"end")
        for i,(name,) in enumerate(db.execute("SELECT DISTINCT file FROM evidence ORDER BY file")):
            sources.insert("end",name)
            if name in selected:
                sources.selection_set(i)
    refresh(["Factory demo.xlsx"])
    def upload():
        selected=[]
        for path in filedialog.askopenfilenames(filetypes=[("Factory documents","*.xlsx *.docx *.pdf")]):
            try:
                file=Path(path)
                ingest(db,file.name,file.read_bytes())
                selected.append(file.name)
            except Exception as exc:
                messagebox.showerror("Upload",str(exc))
        if selected:
            refresh(selected)
    ttk.Button(box,text="Add documents",command=upload).pack(anchor="w")
    ttk.Label(box,text="Gemini API key (optional for examples, kept only for this session)").pack(anchor="w",pady=(10,0))
    key=ttk.Entry(box,show="*")
    key.pack(fill="x")
    output=ScrolledText(box,wrap="word",font=("Segoe UI",10))
    output.pack(fill="both",expand=True,pady=10)
    output.insert("end","Choose a sample question below or type your own.\n")
    output.configure(state="disabled")
    question=ttk.Combobox(box,values=EXAMPLES)
    question.current(0)
    question.pack(fill="x")
    def log(text):
        output.configure(state="normal")
        output.insert("end",text)
        output.see("end")
        output.configure(state="disabled")
    def ask():
        q=question.get()
        files=[sources.get(i) for i in sources.curselection()]
        submit.configure(state="disabled")
        log("\nYou: "+q+"\n")
        task=pool.submit(answer,db,q,files,key.get() or os.getenv("GEMINI_API_KEY",""),os.getenv("GEMINI_MODEL"))
        def poll():
            if not task.done():
                root.after(150,poll)
                return
            try:
                reply,refs=task.result()
                log(reply+"\n"+"\n".join(f"[{i}] {f} � {loc}\n{body}" for i,(f,loc,body) in refs)+"\n")
            except Exception as exc:
                log(str(exc)+"\n")
            submit.configure(state="normal")
        poll()
    submit=ttk.Button(box,text="Ask",command=ask)
    submit.pack(anchor="e",pady=5)
    root.mainloop()

if __name__=="__main__":
    main()
