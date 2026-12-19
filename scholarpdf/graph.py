"""Offline graph generation: direct bibliography and co-occurrence evidence only."""
from collections import Counter, defaultdict
from itertools import combinations
import re
import unicodedata
from .extract import doi_from

STOP=set(("a an and are as at be been being but by can could did do does for from had has have how i if in into is it its may more most no not of on or our out over paper presented proposes results show showed than that the their them then there these they this those through to under use used using very was we were what when where which who will with would you study method methods approach model data based analysis new also two one each other such figure table university section introduction conclusion abstract").split())
TOKEN=re.compile(r"[a-z][a-z-]{2,}|[\u4e00-\u9fff]{2,12}",re.I)

def canon(s):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",s).casefold(),re.UNICODE))

def terms(doc, max_keywords):
    if doc["keywords"]:
        return [(k,1,"declared") for k in doc["keywords"][:max_keywords]]
    # No claimed NLP segmentation; English word frequency, contiguous Han spans.
    content=" ".join([doc["title"],doc["abstract"]]+[x["text"] for s in doc["sections"] for x in s["content"] if x["type"]=="text"])
    c=Counter(x.lower() for x in TOKEN.findall(content) if x.lower() not in STOP)
    return [(k,v,"frequency") for k,v in sorted(c.items(),key=lambda x:(-x[1],x[0]))[:max_keywords]]

def build_graphs(documents,max_keywords=12):
    if max_keywords<1: raise ValueError("max_keywords must be positive")
    docs=list({d["document_id"]:d for d in documents}.values())
    cnodes={};cedges=[]
    local_titles=defaultdict(list);local_dois=defaultdict(list)
    for d in docs:
        did=d["document_id"]
        cnodes[did]={"id":did,"type":"document","label":d["title"] or d["source_file"],"source_file":d["source_file"]}
        if d["title"]: local_titles[canon(d["title"])].append(did)
        # Only self metadata/preamble DOI; never use DOI in bibliography or body.
        doi=doi_from(" ".join([d["metadata"].get("/Subject","")]+[x["text"] for x in d["preamble"]]))
        if doi:local_dois[doi.casefold()].append(did)
    external={}
    for d in docs:
        did=d["document_id"]
        mention_count=Counter(r for c in d["citation_mentions"] for r in c["reference_ids"])
        for ref in d["references"]:
            matches=set();method=None
            if ref["doi"]:
                matches=set(local_dois[ref["doi"].casefold()])-{did}
                if matches: method="doi"
            if not matches:
                raw=" "+canon(ref["text"])+" "
                for title, ids in local_titles.items():
                    if ((len(title.split())>=3 and len(title)>=14) or (len(title)>=8 and re.search(r"[\u4e00-\u9fff]",title))) and " "+title+" " in raw:
                        matches.update(set(ids)-{did})
                if matches:method="title_in_reference"
            if len(matches)==1:
                target=next(iter(matches));resolved=True
            else:
                key=("doi:"+ref["doi"].casefold()) if ref["doi"] else ("raw:"+canon(ref["text"]))
                if key not in external:
                    import hashlib
                    target="ref-"+hashlib.sha256(key.encode()).hexdigest()[:24]
                    external[key]=target
                    cnodes[target]={"id":target,"type":"external_reference","label":ref["title_hint"] or ref["text"],"doi":ref["doi"],"text":ref["text"]}
                target=external[key];resolved=False
                method="ambiguous" if len(matches)>1 else "unresolved"
            cedges.append({"source":did,"target":target,"type":"cites","reference_id":ref["id"],"reference_label":ref["label"],
                           "resolution":method,"resolved_to_local":resolved,"inline_mentions":mention_count[ref["id"]],
                           "evidence":ref["evidence"]})
    knodes={};kedges=[];co=Counter()
    for d in docs:
        did=d["document_id"]
        knodes[did]={"id":did,"type":"document","label":d["title"] or d["source_file"]}
        ids=[]
        for term,count,method in terms(d,max_keywords):
            k="kw:"+canon(term)
            if k in ids: continue
            ids.append(k)
            if k not in knodes:knodes[k]={"id":k,"type":"keyword","label":term,"document_frequency":0}
            knodes[k]["document_frequency"]+=1
            kedges.append({"source":did,"target":k,"type":"has_keyword","weight":count,"method":method})
        for a,b in combinations(sorted(ids),2):co[(a,b)]+=1
    kedges.extend({"source":a,"target":b,"type":"co_occurs","weight":n} for (a,b),n in sorted(co.items()))
    return ({"schema_version":"1.0","directed":True,"nodes":list(cnodes.values()),"edges":cedges},
            {"schema_version":"1.0","directed":False,"nodes":list(knodes.values()),"edges":kedges})
