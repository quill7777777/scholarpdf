"""Markdown rendering; PDF-extracted text is treated as text, not active HTML."""
import html
import re

def escape(s):
    # Avoid embedded active HTML and accidental Markdown syntax from input.
    s=html.escape(str(s),quote=False)
    return re.sub(r'([\\`*_{}\[\]#|])',r'\\\1',s)
def markdown(doc):
    out=[f"# {escape(doc['title'] or '未识别标题')}", "",
         f"**作者：** {escape('；'.join(doc['authors']) or '未识别')}",
         f"**来源：** {escape(doc['source_file'])} · {doc['page_count']} 页",
         f"**标题 / 作者来源：** {doc['title_source']} / {doc['authors_source']}","",
         "## 摘要","",escape(doc["abstract"] or "（未识别）"),""]
    if doc["keywords"]: out.extend(["**关键词：** "+escape("；".join(doc["keywords"])),""])
    for s in doc["sections"]:
        out.extend(["#"*min(6,s["level"]+1)+" "+escape(s["heading"]),""])
        for b in s["content"]:
            if b["type"]=="caption":out.append("**"+escape(b["text"])+"**")
            elif b["type"]=="equation":
                out.append(b["text"]+"（原始文本与位置见 JSON）")
            else:out.append(escape(b["text"]))
        out.append("")
    out.extend(["## 参考文献",""])
    for r in doc["references"]:
        out.append(f"- [{r['label'] or r['id']}] {escape(r['text'])}")
    if not doc["references"]:out.append("（未识别）")
    if doc["warnings"]:
        out.extend(["","## 提取备注",""]+[f"- {escape(w)}" for w in doc["warnings"]])
    return "\n".join(out)+"\n"
