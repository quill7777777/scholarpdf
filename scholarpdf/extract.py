"""Text-layer extraction. All evidence locations use 1-based extracted lines."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import unicodedata
from pypdf import PdfReader

@dataclass(frozen=True)
class Line:
    page: int
    line: int
    text: str
    def evidence(self):
        return {"page": self.page, "line": self.line, "text": self.text}

def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()

ABSTRACT = re.compile(r"^(?:abstract|summary|摘要|摘\s*要)\s*(?:[:：.\-–—]\s*|$)", re.I)
KEYWORDS = re.compile(r"^(?:key\s*words?|index terms|关键词|关键字)\s*[:：.\-–—]\s*", re.I)
REFS = re.compile(r"^(?:(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+)?(?:references|bibliography|works cited|参考文献|引用文献)\s*[:：.]?$", re.I)
NAMED = re.compile(r"^(?:introduction|background|related work|literature review|materials and methods|methods?|methodology|experimental setup|experiments?|results(?: and discussion)?|discussion|conclusions?|summary|limitations|future work|acknowledg(?:e)?ments?|appendix(?:\s+[A-Z])?|引言|绪论|背景|相关工作|研究方法|材料与方法|方法|实验|实验结果|结果与讨论|结果|讨论|结论|总结|局限性|致谢|附录)\s*[:：.]?$", re.I)
NUMBERED = re.compile(r"^(?P<n>\d+(?:\.\d+)*[.)]?|[IVX]+\.|[一二三四五六七八九十]+[、．.])\s*(?P<t>[^\d\W].{1,100})$", re.UNICODE)
CAPTION = re.compile(r"^(?P<kind>fig(?:ure)?\.?|table|图|表)\s*(?P<label>\d+(?:[.\-]\d+)*[a-z]?|[IVX]+)\s*(?:[:：.\-–—]\s*|\s+)(?P<content>.+)$", re.I)
AFFILIATION = re.compile(r"\b(?:university|institute|department|laboratory|school of|faculty|college|affiliation|email|corresponding author)\b|@|大学|学院|研究院|实验室|通信作者", re.I)
AUTHOR_PREFIX = re.compile(r"^(?:authors?|by|作者)\s*[:：]\s*", re.I)
REF_START = re.compile(r"^\s*(?:\[(?P<a>\d+)\]|(?P<b>\d+)[.)])\s*(?P<body>.+)")
AUTHOR_YEAR = re.compile(r"^[A-ZÀ-ÖØ-Þ][\w'’\-]+,\s*(?:[A-Z]\.?|[A-Z][a-z]+)[\s\S]{0,180}?\b(?:19|20)\d{2}[a-z]?\b")
DOI = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
MATH = re.compile(r"[=≈≠≤≥∑∫√∏∞±∂∇⁄]|\\(?:frac|sum|int|sqrt)\b|[α-ωΑ-Ω]")
PAGE_NO = re.compile(r"^(?:page\s+)?\d+\s*(?:of\s+\d+)?$", re.I)
CITE = re.compile(r"\[(\d+(?:\s*[-–,;]\s*\d+)*)\]")
YEAR = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b", re.I)
PAREN_CITE = re.compile(r"\(([^()]{2,160}\b(?:19|20)\d{2}[a-z]?[^()]*)\)")
NARR_CITE = re.compile(r"\b([A-Z][\w’'\-]+(?:\s+et al\.)?)\s*\(((?:19|20)\d{2}[a-z]?)\)")

def metadata_value(meta, key):
    value = normalize(str(meta.get(key, "") or ""))
    if value.lower() in {"untitled", "anonymous", "unknown", "none", "microsoft word", "(anonymous)"}:
        return ""
    return value

def extract_lines(reader, mode):
    pages = []
    warnings = []
    for idx, page in enumerate(reader.pages, 1):
        try:
            raw = page.extract_text(extraction_mode=mode) or ""
        except Exception as exc:
            warnings.append(f"第 {idx} 页文字提取失败: {type(exc).__name__}")
            raw = ""
        ls = [Line(idx, n, normalize(s)) for n,s in enumerate(raw.splitlines(),1) if normalize(s)]
        if not ls:
            warnings.append(f"第 {idx} 页无可提取文本；可能是扫描页，需要 OCR。")
        pages.append(ls)
    # Repeated short header/footer on the edges of multiple pages; preserve first occurrence.
    counts = Counter()
    for lines in pages:
        counts.update({l.text for l in lines[:2]+lines[-2:] if len(l.text) <= 100})
    repeated = {s for s,n in counts.items() if n >= 2 and n >= len(pages)*0.6}
    out = []
    for lines in pages:
        edge = set(lines[:2]+lines[-2:])
        for l in lines:
            if l in edge and (PAGE_NO.fullmatch(l.text) or (l.text in repeated and l.page != 1)):
                continue
            out.append(l)
    return out, warnings

def heading(text):
    if not text or len(text)>112 or CAPTION.match(text) or AFFILIATION.search(text):
        return None
    if NAMED.fullmatch(text):
        return (1,text.rstrip(":.："))
    m = NUMBERED.fullmatch(text)
    if m and not re.search(r"[!?;。！？；]$",text) and not MATH.search(text):
        # Reject prose-like list items; accept short numbered titles.
        t=m["t"].strip()
        if len(t.split())<=13 and not t.endswith("."):
            n=m["n"].rstrip(".)、．")
            return (min(5, n.count(".")+1),text)
    return None

def author_names(raw):
    raw = AUTHOR_PREFIX.sub("",raw)
    # Remove common footnote markers, superscript digits after NFKC, ORCID URLs.
    raw=re.sub(r"https?://orcid\.org/\S+", "", raw, flags=re.I)
    raw=re.sub(r"(?<=[^\W\d_])[0-9*†‡]+\b|[*†‡]", "", raw)
    parts=re.split(r"\s*(?:;|；|、|，|&|\band\b|\b和\b)\s*|\s*,\s*(?=[A-Z\u4e00-\u9fff])",raw)
    return [p.strip(" ,;") for p in parts if 1<len(p.strip(" ,;"))<=100 and not AFFILIATION.search(p)]

def equation_info(text):
    if not MATH.search(text) or len(text)>180 or CAPTION.match(text):
        return None
    # Display-like equation only: short symbolic line, not prose mentioning an equation.
    no_label=re.sub(r"\s*\(\s*\d+(?:\.\d+)?[a-z]?\s*\)$","",text)
    words=re.findall(r"\b[A-Za-z]{3,}\b",no_label)
    allowed={"sin","cos","tan","log","exp","max","min","arg","lim","sqrt","frac","sum","int","mathrm","text","softmax"}
    if len([w for w in words if w.lower() not in allowed])>1 or re.search(r"[。！？;!?]",no_label):
        return None
    if not re.search(r"[=≈≠≤≥∑∫√∏∂∇]|\\(?:frac|sum|int|sqrt)",no_label):
        return None
    label=re.search(r"\((\d+(?:\.\d+)?[a-z]?)\)\s*$",text)
    return label.group(1) if label else ""

def doi_from(text):
    m=DOI.search(text)
    return m.group(0).rstrip(".,;:").rstrip(")") if m else ""

def parse_refs(lines):
    groups=[]
    for l in lines:
        m=REF_START.match(l.text)
        if m:
            groups.append({"label":m["a"] or m["b"],"lines":[l],"parts":[m["body"]]})
        elif AUTHOR_YEAR.match(l.text) or not groups:
            groups.append({"label":None,"lines":[l],"parts":[l.text]})
        else:
            groups[-1]["lines"].append(l);groups[-1]["parts"].append(l.text)
    out=[]
    for i,g in enumerate(groups,1):
        raw=" ".join(g["parts"])
        year=YEAR.search(raw)
        # Title hints are optional: quoted titles or first long sentence after year.
        quote=re.search(r'["“]([^"”]{8,})["”]',raw)
        title=quote.group(1) if quote else ""
        if not title and year:
            rest=raw[year.end():].lstrip(")., :;")
            first=re.split(r"\.(?:\s|$)",rest,1)[0]
            if len(first.split())>=3 and len(first)<=240 and not first.startswith("http"):
                title=first
        out.append({"id":f"r{i}","label":g["label"],"text":raw,"year":year.group(0) if year else None,
                    "doi":doi_from(raw) or None,"title_hint":title or None,
                    "evidence":[l.evidence() for l in g["lines"]]})
    return out

def citation_labels(text):
    for m in CITE.finditer(text):
        labels=[]
        for chunk in re.split(r"[,;]",m[1]):
            nums=re.split(r"[-–]",chunk.strip())
            if len(nums)==2:
                start,end=map(int,nums)
                if 0<=end-start<=100:
                    labels.extend(str(n) for n in range(start,end+1))
                else: labels.extend([str(start),str(end)])
            else: labels.append(str(int(nums[0])))
        yield m[0],list(dict.fromkeys(labels))

def extract_pdf(path, mode="plain"):
    path=Path(path)
    if mode not in {"plain","layout"}: raise ValueError("mode must be plain or layout")
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    reader=PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("PDF 已加密，须先解密。")
    lines,warnings=extract_lines(reader,mode)
    meta=reader.metadata or {}
    metadata={k:metadata_value(meta,k) for k in ("/Title","/Author","/Keywords","/Subject")}
    # Header ends at abstract, keywords, or the first recognizable section.
    bound=next((i for i,l in enumerate(lines) if ABSTRACT.match(l.text) or KEYWORDS.match(l.text) or REFS.match(l.text) or heading(l.text)),min(len(lines),12))
    pre=lines[:bound]
    title=metadata["/Title"]
    title_evidence=[]
    title_source="pdf_metadata" if title else "heuristic"
    title_match=next((i for i,l in enumerate(pre) if l.text.casefold()==title.casefold()),None) if title else None
    if title_match is not None: title_evidence=[pre[title_match].evidence()]
    elif not title and pre:
        candidates=[(i,l) for i,l in enumerate(pre[:6]) if not AFFILIATION.search(l.text) and not AUTHOR_PREFIX.match(l.text) and not re.match(r"^(?:arxiv:|doi:|preprint|journal of\b|vol\.\s*\d)",l.text,re.I)]
        if candidates:
            title_match,l=candidates[0]
            title=l.text
            title_evidence=[l.evidence()]
            # Wrapped titles: join a second line only when followed by explicit authors,
            # or when previous ends with a colon.
            if title_match+1<len(pre) and not AFFILIATION.search(pre[title_match+1].text):
                nxt=pre[title_match+1]
                if not AUTHOR_PREFIX.match(nxt.text) and (title.endswith(":") or (title_match+2<len(pre) and AUTHOR_PREFIX.match(pre[title_match+2].text))):
                    title+=" "+nxt.text;title_evidence.append(nxt.evidence())
    if not title:
        title_source="missing";warnings.append("未识别标题。")
    elif title_source=="heuristic":
        warnings.append("标题由版面顺序启发式推断，请核对。")
    author_raw=metadata["/Author"]
    author_source="pdf_metadata" if author_raw else "missing"
    author_evidence=[]
    if not author_raw:
        author_candidates=[l for l in pre if AUTHOR_PREFIX.match(l.text)]
        if not author_candidates:
            start=title_match+len(title_evidence) if title_match is not None else 0
            next_lines=pre[start:start+3]
            author_candidates=[l for l in next_lines if not AFFILIATION.search(l.text) and not DOI.search(l.text) and not re.search(r"\b(?:copyright|published|volume|journal|preprint)\b",l.text,re.I)
                               and len(l.text)<150 and 1<len(l.text.split())<18 and not l.text.endswith(".")]
            author_candidates=author_candidates[:1]
        if author_candidates:
            author_raw="; ".join(AUTHOR_PREFIX.sub("",l.text) for l in author_candidates)
            author_evidence=[l.evidence() for l in author_candidates];author_source="heuristic"
    else:
        author_evidence=[l.evidence() for l in pre if normalize(AUTHOR_PREFIX.sub("",l.text))==author_raw]
    authors=author_names(author_raw) if author_raw else []
    if not authors: warnings.append("未识别作者。")
    elif author_source=="heuristic": warnings.append("作者由启发式推断，请核对姓名及机构。")

    sections=[]; captions=[]; equations=[]; refs_lines=[]; abs_lines=[]; keywords=[]; keyword_evidence=[]
    cites=[]; in_abs=False; in_refs=False; active=None
    def add_section(name,level,evidence=None):
        s={"id":f"s{len(sections)+1}","heading":name,"level":level,"heading_evidence":evidence,
           "content":[]}
        sections.append(s);return s
    def add_keyword_text(s):
        keywords.extend(p.strip(" .。") for p in re.split(r"[,;，；、|]",s) if p.strip(" .。"))
    for l in lines[bound:]:
        t=l.text
        if in_refs:
            refs_lines.append(l);continue
        if REFS.fullmatch(t): in_refs=True;in_abs=False;continue
        m=ABSTRACT.match(t)
        if m:
            in_abs=True
            if t[m.end():].strip(): abs_lines.append({"text":t[m.end():].strip(),"evidence":l.evidence()})
            continue
        m=KEYWORDS.match(t)
        if m:
            in_abs=False;add_keyword_text(t[m.end():]);keyword_evidence.append(l.evidence());continue
        h=heading(t)
        if h:
            in_abs=False;active=add_section(h[1],h[0],l.evidence());continue
        if in_abs:
            abs_lines.append({"text":t,"evidence":l.evidence()});continue
        if active is None: active=add_section("正文（未命名）",1)
        cap=CAPTION.match(t)
        equation=equation_info(t)
        if cap:
            kind="figure" if cap["kind"].lower().startswith("fig") or cap["kind"]=="图" else "table"
            obj={"id":f"c{len(captions)+1}","kind":kind,"label":cap["label"],"caption":cap["content"],
                 "text":t,"section_id":active["id"],"evidence":l.evidence()}
            captions.append(obj)
            active["content"].append({"type":"caption","ref":obj["id"],"text":t,"evidence":l.evidence()})
        elif equation is not None:
            obj={"id":f"e{len(equations)+1}","label":equation or None,"raw_text":t,"section_id":active["id"],"evidence":l.evidence()}
            equations.append(obj)
            active["content"].append({"type":"equation","ref":obj["id"],"text":f"[公式 {equation or obj['id']}]","evidence":l.evidence()})
        else:
            active["content"].append({"type":"text","text":t,"evidence":l.evidence()})
        for marker, labels in citation_labels(t):
            cites.append({"type":"numeric","marker":marker,"labels":labels,"section_id":active["id"],"evidence":l.evidence()})
    references=parse_refs(refs_lines)
    label_map={r["label"]:r["id"] for r in references if r["label"]}
    for c in cites:
        c["reference_ids"]=[label_map[x] for x in c["labels"] if x in label_map]
        c["unresolved_labels"]=[x for x in c["labels"] if x not in label_map]
    # Conservative author-year mentions: only unique surname+year combinations
    # present in the extracted bibliography. Ambiguous or unmatched mentions are kept.
    author_year_map={}
    for r in references:
        first=re.match(r"([A-ZÀ-ÖØ-Þ][\w'’\-]+)",r["text"])
        if first and r["year"]:
            author_year_map.setdefault((first[1].casefold(), r["year"].casefold()), []).append(r["id"])
    for section in sections:
        for block in section["content"]:
            t=block["text"]
            candidates=[]
            for m in PAREN_CITE.finditer(t):
                for part in m[1].split(";"):
                    surname=re.match(r"\s*([A-ZÀ-ÖØ-Þ][\w'’\-]+)",part)
                    yr=YEAR.search(part)
                    if surname and yr:
                        candidates.append((m[0],surname[1],yr[0]))
            for m in NARR_CITE.finditer(t):
                candidates.append((m[0],m[1].split()[0],m[2]))
            for marker,surname,year in dict.fromkeys(candidates):
                matches=author_year_map.get((surname.casefold(),year.casefold()),[])
                cites.append({"type":"author_year","marker":marker,"labels":[],"section_id":section["id"],
                              "evidence":block["evidence"],"reference_ids":matches if len(matches)==1 else [],
                              "unresolved_labels":[] if len(matches)==1 else [surname+" "+year]})
    if not abs_lines: warnings.append("未识别摘要。")
    if not references: warnings.append("未识别参考文献。")
    if not sections: warnings.append("未识别正文章节。")
    if not keywords and metadata["/Keywords"]: add_keyword_text(metadata["/Keywords"])
    keywords=list(dict.fromkeys(k.lower() for k in keywords))
    return {"schema_version":"1.0","document_id":"pdf-"+digest[:24],"sha256":digest,
            "source_file":path.name,"page_count":len(reader.pages),"extraction_mode":mode,
            "status":"ok" if lines else "no_text","metadata":metadata,
            "title":title,"title_source":title_source,"title_evidence":title_evidence,
            "authors":authors,"authors_raw":author_raw,"authors_source":author_source,"authors_evidence":author_evidence,
            "preamble":[l.evidence() for l in pre],
            "abstract":" ".join(l["text"] for l in abs_lines),"abstract_evidence":[l["evidence"] for l in abs_lines],
            "keywords":keywords,"keywords_evidence":keyword_evidence,"sections":sections,"captions":captions,
            "equations":equations,"references":references,"citation_mentions":cites,"warnings":warnings,
            "extracted_line_count":len(lines)}
