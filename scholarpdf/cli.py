"""Batch CLI. No network, no PDF-embedded actions, no OCR."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import sys
from . import __version__
from .extract import extract_pdf
from .graph import build_graphs
from .render import markdown

def json_write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def discover(paths,recursive):
    result=[];errors=[]
    for item in paths:
        p=Path(item)
        if p.is_file() and p.suffix.lower()==".pdf":result.append(p.resolve())
        elif p.is_dir():
            result.extend(x.resolve() for x in (p.rglob("*") if recursive else p.glob("*")) if x.is_file() and x.suffix.lower()==".pdf")
        else:errors.append({"source":str(p),"error":"文件不存在或并非 PDF"})
    return sorted(set(result)), errors

def run(args):
    paths, errors=discover(args.inputs,not args.no_recursive)
    if not paths:
        print("未找到 PDF。",file=sys.stderr)
        for e in errors:print(e["source"]+": "+e["error"],file=sys.stderr)
        return 2
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    docs=[];seen=set();items=[]
    for p in paths:
        try: source=os.path.relpath(p, Path.cwd())
        except ValueError: source=str(p)
        try:
            d=extract_pdf(p,args.mode)
            if d["document_id"] in seen:
                items.append({"source":source,"document_id":d["document_id"],"status":"duplicate_skipped"});continue
            stem=re.sub(r"[^\w.\-]+","_",p.stem,flags=re.UNICODE).strip("._")[:80] or "paper"
            base=stem+"-"+d["document_id"][4:16]
            json_write(out/(base+".json"),d)
            (out/(base+".md")).write_text(markdown(d),encoding="utf-8")
            docs.append(d);seen.add(d["document_id"])
            items.append({"source":source,"document_id":d["document_id"],"status":d["status"],
                          "json":base+".json","markdown":base+".md","warnings":d["warnings"]})
            if d["status"]!="ok":errors.append({"source":source,"error":"无可提取文本"})
            print(f"[{d['status']}] {p.name}: {len(d['sections'])} 章节 / {len(d['references'])} 参考文献",file=sys.stderr)
        except Exception as exc:
            errors.append({"source":source,"error":f"{type(exc).__name__}: {exc}"})
            items.append({"source":source,"status":"error"})
            print(f"[error] {p}: {type(exc).__name__}: {exc}",file=sys.stderr)
    citation,keyword=build_graphs(docs,args.max_keywords)
    json_write(out/"citation_graph.json",citation)
    json_write(out/"keyword_graph.json",keyword)
    json_write(out/"manifest.json",{"schema_version":"1.0","inputs":len(paths),"processed_unique":len(docs),
                                   "items":items,"errors":errors,"citation_graph":"citation_graph.json","keyword_graph":"keyword_graph.json"})
    print(f"输出: {out.resolve()}；成功解析 {sum(d['status']=='ok' for d in docs)} 篇，错误 {len(errors)} 项",file=sys.stderr)
    return 1 if errors else 0

def main(argv=None):
    p=argparse.ArgumentParser(prog="scholarpdf",description="学术 PDF 结构化提取（离线、文本层）")
    p.add_argument("--version",action="version",version=__version__)
    p.add_argument("inputs",nargs="+",help="一个或多个 PDF / 目录")
    p.add_argument("-o","--output",default="output",help="输出目录（默认 output）")
    p.add_argument("--mode",choices=["plain","layout"],default="plain",help="pypdf 文字提取模式；复杂双栏可比较两种模式")
    p.add_argument("--no-recursive",action="store_true",help="不递归扫描目录")
    p.add_argument("--max-keywords",type=int,default=12,help="每篇图谱关键词数，默认 12")
    a=p.parse_args(argv)
    if a.max_keywords<1:p.error("--max-keywords 必须大于 0")
    return run(a)

if __name__=="__main__":raise SystemExit(main())
