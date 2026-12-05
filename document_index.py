import re
from collections import Counter, defaultdict

STOP = set("the and for with what which how does this that from are was were have about give tell please document workbook file sheet records of is me in to a an".split())

def words(text):
    return set(re.findall(r"[^\W_]+(?:-[^\W_]+)*", text.casefold())) - STOP

class DocumentIndex:
    def __init__(self, db, name):
        self.rows = list(db.execute("SELECT file,location,body FROM evidence WHERE file=? ORDER BY rowid", (name,)))
        self.terms = defaultdict(list)
        self.sections = {}
        self.months = defaultdict(list)
        for i, (_, location, body) in enumerate(self.rows):
            section = location.rsplit(" row ", 1)[0]
            self.sections.setdefault(section, i)
            for term in words(location+" "+body):
                self.terms[term].append(i)
            for month in re.findall(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d\d\b",body,re.I):
                self.months[month.title()].append(i)

    def ranked(self, question):
        scores = Counter()
        for term in words(question):
            hits = self.terms.get(term, ())
            for i in hits:
                scores[i] += 1 / len(hits)
        return [self.rows[i] for i,_ in scores.most_common(24)]


def fast_answer(ix, q):
    clean = re.sub(r"[^\w\s-]", " ", q)
    clean = " ".join(clean.split())
    obj = r"(?:(?:this|the|my|uploaded|this uploaded) )?(?:doc|document|workbook|file|spreadsheet|excel|pdf|data|it)"
    overview = rf"(?:(?:what (?:is|s) |whats ){obj} (?:all )?about|{obj} is about|(?:summari[sz]e|describe|explain) (?:{obj})|(?:give me (?:a |an )?)?(?:brief )?(?:summary|overview)(?: of {obj})?)"
    if re.fullmatch(overview, clean) and ix.rows:
        first = ix.rows[0]
        if first[0].lower().endswith(".xlsx"):
            names = list(ix.sections)
            refs = [(i,ix.rows[ix.sections[n]]) for i,n in enumerate(names[:12],1)]
            fields = dict(p.split(": ",1) for p in first[2].split(" | ") if ": " in p)
            details = [f"{k}: {v}" for k,v in fields.items() if k.casefold() in ("industry","period","project","title","subject")]
            desc = ", ".join(f"{n} [{i}]" for i,n in enumerate(names[:12],1))
            msg = "The workbook covers " + desc + "."
            if details:
                msg += " " + ". ".join(details) + " [1]."
            return msg, refs
        refs = [(i,r) for i,r in enumerate(ix.rows[:3],1)]
        return "Opening passages:\n\n" + "\n\n".join(f"{r[2][:250]} [{i}]" for i,r in refs), refs
    metric = re.fullmatch(r"(?:what (?:is|was) (?:the )?)?(?:total|sum of|average|maximum|minimum) (.+?)(?: (?:in|on) (?:the )?(.+?) sheet)?",clean)
    if metric and ix.rows and ix.rows[0][0].lower().endswith(".xlsx"):
        target, section = metric.groups()
        series = defaultdict(list)
        for r in ix.rows:
            sheet = r[1].rsplit(" row ",1)[0]
            if section and sheet.casefold() != section:
                continue
            for field in r[2].split(" | "):
                label, sep, value = field.partition(": ")
                if sep and label.casefold().strip() == target:
                    series[sheet].append((value,r))
        if len(series)==1:
            entries = next(iter(series.values()))
            if all(re.fullmatch(r"-?\d+(?:\.\d+)?",v) for v,_ in entries):
                from decimal import Decimal
                values = [Decimal(v) for v,_ in entries]
                if "average " in clean:
                    value = sum(values)/len(values)
                elif "maximum " in clean:
                    value = max(values)
                elif "minimum " in clean:
                    value = min(values)
                else:
                    value = sum(values)
                return f"{target.capitalize()}: {value:,f} across {len(values)} numeric records.", [(i,r) for i,(_,r) in enumerate(entries,1)]
    return None

def lookup(indexes, question):
    q = " ".join(question.casefold().split()).rstrip("?.!")
    if len(indexes)==1:
        ix = indexes[0]
        result = fast_answer(ix, q)
        if result:
            return result
        if ix.rows and ix.rows[0][0].lower().endswith(".xlsx"):
            sections = list(ix.sections)
            if re.fullmatch(r"(?:what (?:is|are) (?:the )?(?:name|names) of |list |show )?(?:the |all )?(?:first sheet|sheets|sheet names)(?: in (?:this|the) workbook)?(?:[?.].*)?",q):
                picks = sections[:1] if "first sheet" in q else sections
                refs = [(i,ix.rows[ix.sections[s]]) for i,s in enumerate(picks,1)]
                return ", ".join(f"{s} [{i}]" for i,s in enumerate(picks,1)), refs
        if re.fullmatch(r"(?:which|what) month does (?:this|the) (?:workbook|document|file) cover(?:[?.].*)?",q) and len(ix.months)==1:
            month, hits = next(iter(ix.months.items()))
            for i in hits:
                if re.search(r"\b(period|reporting month|report month)\b",ix.rows[i][2],re.I):
                    return f"The reporting period is {month} [1].", [(1,ix.rows[i])]
    return None

def evidence_for(indexes, question):
    all_rows = [r for ix in indexes for r in ix.rows]
    # Counts and comparisons need the complete population. Keep small selections intact.
    if len(all_rows)<=35 or re.search(r"\b(all|total|sum|average|count|many|most|least|maximum|minimum|highest|lowest|overdue|overall|summary|summarize|about|compare|any|every|stock|balance|pending|percentage|trend)\b",question,re.I):
        return all_rows
    matched = [r for ix in indexes for r in ix.ranked(question)]
    return matched or all_rows
