"""Exact-match evaluation against manually specified gold fixtures."""
from pathlib import Path
from collections import Counter
import argparse
import json
import sys
import unicodedata
import re
from datetime import date
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scholarpdf.extract import normalize
from scholarpdf.graph import canon
def norm(v):
    if isinstance(v,list):return tuple(norm(x) for x in v)
    if v is None:return None
    return normalize(str(v))

def fields(d):
    return {"pages":[d["page_count"]],"title":[d["title"]] if d["title"] else [],
            "authors":d["authors"],"abstract":[d["abstract"]] if d["abstract"] else [],"keywords":d["keywords"],
            "sections":[s["heading"] for s in d["sections"]],"captions":[[c["kind"],c["label"],c["caption"]] for c in d["captions"]],
            "equations":[[e["label"],e["raw_text"]] for e in d["equations"]],"references":[r["text"] for r in d["references"]]}
def scores(actual,expected):
    a=Counter(norm(x) for x in actual);e=Counter(norm(x) for x in expected)
    return sum((a&e).values()),sum((a-e).values()),sum((e-a).values())
def metrics(triple):
    tp,fp,fn=triple
    p=tp/(tp+fp) if tp+fp else 1.0
    r=tp/(tp+fn) if tp+fn else 1.0
    return {"tp":tp,"fp":fp,"fn":fn,"precision":p,"recall":r,"f1":2*p*r/(p+r) if p+r else 0.0}
def evaluate(out):
    gold=json.loads((ROOT/"samples/gold.json").read_text())
    docs={}
    for f in out.glob("*.json"):
        d=json.loads(f.read_text())
        if "source_file" in d and "document_id" in d: docs[d["source_file"]]=d
    per=[]; totals={}
    for g in gold:
        p={"file":g["file"],"fields":{}}
        d=docs.get(g["file"])
        a=fields(d) if d else {}
        for k in ["pages","title","authors","abstract","keywords","sections","captions","equations","references"]:
            exp=[g[k]] if k in {"pages","title","abstract"} else g[k]
            got=a.get(k,[])
            triple=scores(got,exp)
            p["fields"][k]=metrics(triple)
            # Order is checked separately: exact sequence comparison after normalization.
            p["fields"][k]["ordered_exact"]=norm(got)==norm(exp)
            if triple[1:]!=(0,0) or not p["fields"][k]["ordered_exact"]:
                p["fields"][k]["expected"]=exp;p["fields"][k]["actual"]=got
            totals[k]=tuple(x+y for x,y in zip(totals.get(k,(0,0,0)),triple))
        p["warnings"]=d["warnings"] if d else ["missing document"]
        per.append(p)
    cite=json.loads((out/"citation_graph.json").read_text())
    kw=json.loads((out/"keyword_graph.json").read_text())
    names={n["id"]:n["label"] for n in cite["nodes"] if n["type"]=="document"}
    actual_edges=[[names[e["source"]],names[e["target"]]] for e in cite["edges"] if e["resolved_to_local"]]
    gold_edges=[[g["title"],t] for g in gold for t in g["local_targets"]]
    # Gold keyword co-occurrence counts are calculated from the annotated sets, not output.
    from itertools import combinations
    expected_co=Counter()
    for g in gold:
        for a,b in combinations(sorted("kw:"+canon(k) for k in g["keywords"]),2):
            expected_co[(a,b)]+=1
    actual_co={(e["source"],e["target"]):e["weight"] for e in kw["edges"] if e["type"]=="co_occurs"}
    exp_kw=[[g["title"],"kw:"+canon(k)] for g in gold for k in g["keywords"]]
    got_kw=[[names[e["source"]],e["target"]] for e in kw["edges"] if e["type"]=="has_keyword"]
    graph={"local_citation_edges":metrics(scores(actual_edges,gold_edges)),
           "document_keyword_edges":metrics(scores(got_kw,exp_kw)),
           "co_occurrence_edges":metrics(scores([[a,b,n] for (a,b),n in actual_co.items()],[[a,b,n] for (a,b),n in expected_co.items()])),
           "citation_edges_total":len(cite["edges"]),"external_edges":sum(not e["resolved_to_local"] for e in cite["edges"])}
    micro=metrics(tuple(sum(v[i] for v in totals.values()) for i in range(3)))
    return {"fixture_type":"3 original synthetic text-layer PDFs; not real papers","normalization":"NFKC + whitespace normalization; field items exact matching",
            "per_document":per,"per_field":{k:metrics(v) for k,v in totals.items()},"micro":micro,"graphs":graph}

def md(report):
    import platform,pypdf
    rows=["# 提取质量报告","",
          "本报告由 tools/evaluate.py 从实际 CLI 输出计算。三篇为人工原创、预先标注的合成学术样本（非已发表科研论文）；不代表真实语料泛化准确率。",
          "",f"环境：Python {platform.python_version()}，pypdf {pypdf.__version__}。评估采用 NFKC、空白归一后的项目级精确匹配；不是模糊相似度。",
          "","","## 字段微平均","",
          "| 字段 | TP | FP | FN | Precision | Recall | F1 |","|---|---:|---:|---:|---:|---:|---:|"]
    for field,m in list(report["per_field"].items())+[("总计",report["micro"])]:
        rows.append(f"| {field} | {m['tp']} | {m['fp']} | {m['fn']} | {m['precision']:.2%} | {m['recall']:.2%} | {m['f1']:.2%} |")
    rows+=["","## 样本级结果","","| PDF | 精确字段项 | 顺序一致字段 |","|---|---:|---:|"]
    for p in report["per_document"]:
        vals=list(p["fields"].values());rows.append(f"| {p['file']} | {sum(x['tp'] for x in vals)}/{sum(x['tp']+x['fn'] for x in vals)} | {sum(x['ordered_exact'] for x in vals)}/{len(vals)} |")
    rows+=["","## 图谱质量","","| 关系类型 | TP | FP | FN | F1 |","|---|---:|---:|---:|---:|"]
    for key,m in report["graphs"].items():
        if isinstance(m,dict):rows.append(f"| {key} | {m['tp']} | {m['fp']} | {m['fn']} | {m['f1']:.2%} |")
    rows.extend(["",f"引用边总数：{report['graphs']['citation_edges_total']}；未在批内解析的外部引用边：{report['graphs']['external_edges']}。","",
                 "## 警告与差异",""])
    for p in report["per_document"]:
        rows.append(f"- {p['file']}："+("；".join(p["warnings"]) if p["warnings"] else "无解析警告。"))
        for field,m in p["fields"].items():
            if "expected" in m:rows.append(f"  - {field}：期望 {m['expected']}；实际 {m['actual']}")
    rows.extend(["","## 局限","",
                 "- 样本均为文本型 PDF，只有 4 个页面；双栏样本按栏顺序写入内容流。未覆盖扫描版、复杂乱序双栏、真实出版物、跨页公式或超复杂参考文献。 ",
                 "- 公式评估只验证占位识别和原始文本，不验证数学语义或 LaTeX 还原。图表评估只验证标题，未验证图像/表格单元格。",
                 "- 图谱评估为批内标题匹配及关键词共现，未使用外部索引或验证 DOI 的真实存在。",
                 "- 完整 JSON（quality_report.json）包含逐字段精确匹配及顺序一致性；本报告不能用于声称普适准确率。"])
    return "\n".join(rows)+"\n"

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,default=ROOT/"example_output");p.add_argument("--report-dir",type=Path,default=ROOT)
    a=p.parse_args();r=evaluate(a.output);a.report_dir.mkdir(parents=True,exist_ok=True)
    (a.report_dir/"quality_report.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (a.report_dir/"提取质量报告.md").write_text(md(r),encoding="utf-8")
    print(json.dumps({"micro":r["micro"],"graphs":r["graphs"]},ensure_ascii=False,indent=2))
    raise SystemExit(0 if r["micro"]["f1"]==1 and all(v["f1"]==1 for v in r["graphs"].values() if isinstance(v,dict)) and all(m["ordered_exact"] for p in r["per_document"] for m in p["fields"].values()) else 1)
