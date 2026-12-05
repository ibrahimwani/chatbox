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

def lookup(indexes, question):
    q = " ".join(question.casefold().split()).rstrip("?.!")
    if len(indexes)==1:
        ix = indexes[0]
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
