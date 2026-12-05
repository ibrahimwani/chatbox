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


def lowest_stock(ix, question):
    from decimal import Decimal
    simple = re.fullmatch(r"(?:please )?(?:(?:which|what) (?:product|item|material)(?: has| with| is)?|(?:show|find|give me)(?: the)? (?:product|item) with) (?:the )?(?:lowest|least|minimum) (?:current )?stock(?: and (?:what is )?its reorder level)?", question.strip(" ?."))
    if not simple:
        return None
    candidates = []
    groups = set()
    for row in ix.rows:
        fields = {}
        for field in row[2].split(" | "):
            label, sep, value = field.partition(": ")
            if sep:
                fields[re.sub(r"[^a-z0-9]+"," ",label.lower()).strip()] = value.strip()
        name = next((fields[k] for k in ("product name","item name","material name","product","item","material","description") if k in fields), None)
        if not name:
            continue
        stock = next((fields[k] for k in ("current stock","current stock units","current stock qty","stock on hand","on hand","available stock") if k in fields), None)
        if stock is None:
            continue
        if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", stock):
            return None
        sku = next((fields[k] for k in ("product code","item code","material code","product id","sku") if k in fields), "")
        title = name + (" " + sku if sku and sku.casefold() not in name.casefold() else "")
        groups.add(row[1].rsplit(" row ",1)[0])
        candidates.append((Decimal(stock.replace(",","")),title,fields.get("reorder level"),row))
    if len(groups)!=1 or len({r[1] for r in candidates})!=len(candidates):
        return None
    least = min(r[0] for r in candidates)
    winners = [r for r in candidates if r[0]==least]
    names = ", ".join(r[1] for r in winners)
    reply = f"{names} {'has' if len(winners)==1 else 'share'} the lowest current stock: {least:,}."
    if "reorder level" in question:
        reply += " " + " ".join(f"{r[1]} reorder level: {r[2] or 'not recorded'}." for r in winners)
    return reply, [(i,r[3]) for i,r in enumerate(winners,1)]

def lookup(indexes, question):
    q = " ".join(question.casefold().split()).rstrip("?.!")
    if len(indexes)==1:
        ix = indexes[0]
        result = lowest_stock(ix, q) or fast_answer(ix, q)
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
