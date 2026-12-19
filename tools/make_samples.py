"""Generate three ORIGINAL synthetic academic PDF fixtures and independent expected fields.
Test-only dependency: reportlab. No actual studies or factual research results.
"""
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

ROOT=Path(__file__).resolve().parents[1]
S=ROOT/"samples";S.mkdir(exist_ok=True)
pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
A="Graph Signals for Document Retrieval"
B="Sparse Indexing for Research Archives"
C="学术文档检索的融合评估"
def make(name,title=None,author=None,keywords=None):
    c=canvas.Canvas(str(S/name),pagesize=letter,invariant=1)
    if title:c.setTitle(title)
    if author:c.setAuthor(author)
    if keywords:c.setKeywords(keywords)
    c.setSubject("Synthetic fixture; not a real research paper")
    return c
def lines(c,items,x=50,y=742,step=18,font="Helvetica",size=11):
    for item in items:
        if isinstance(item,tuple):
            txt,sz=item
            c.setFont(font,sz)
        else:
            txt=item;c.setFont(font,size)
        c.drawString(x,y,txt);y-=step
    return y
def chart(c,x,y,w=160,h=45):
    c.saveState();c.setStrokeColorRGB(.2,.3,.4)
    c.line(x,y,x+w,y);c.line(x,y,x,y+h)
    for i,v in enumerate([12,25,30,42]):c.rect(x+13+i*35,y,19,v,stroke=1,fill=0)
    c.restoreState()

absA="We evaluate a synthetic graph signal for document retrieval. A sparse benchmark illustrates the test pipeline without empirical claims."
rA1="Lin, R. (2025). Sparse Indexing for Research Archives. Fixture Notes."
rA2="Rivera, P. (2024). Synthetic ranking primer. Fixture Notes."
c=make("01_graph_signals.pdf",A,"Mira Chen; Daniel Park")
lines(c,[(A,20),"Mira Chen; Daniel Park","Department of Computer Science, Example University",
         "Abstract: We evaluate a synthetic graph signal for document retrieval.",
         "A sparse benchmark illustrates the test pipeline without empirical claims.",
         "Keywords: graph retrieval; sparse indexing; evaluation","1 Introduction",
         "The sparse approach is described in [1]. A ranking overview is in [2].",
         "2 Methods","We define a score using two input values.","s = x + y (1)","2.1 Evaluation",
         "Four fixture values are plotted in the chart."])
chart(c,55,450)
lines(c,["Figure 1: Synthetic retrieval scores","Table 1: Fixture parameter settings","Parameters: x = 1; y = 2."],y=430)
lines(c,["1"],y=38);c.showPage()
lines(c,["3 Results","The illustrative values demonstrate parsing, not scientific findings.",
         "4 Conclusion","The fixture shows that [1, 2] may share a research vocabulary.","References",
         "[1] "+rA1,"[2] "+rA2],y=742)
lines(c,["2"],y=38);c.save()
absB="This fixture uses a sparse index to organize research archives. Its goal is to test two-column text extraction."
rB1="Chen, M. (2025). Graph Signals for Document Retrieval. Fixture Notes."
rB2="Khan, S. (2023). Synthetic archive design. Fixture Notes."
c=make("02_sparse_index.pdf")
# Full-width preamble; two columns are written column-major (PDF content stream order).
lines(c,[(B,19),"Authors: Rui Lin; Alex Ortiz","Example University",
         "Abstract - This fixture uses a sparse index to organize research archives.",
         "Its goal is to test two-column text extraction.","Keywords: sparse indexing, archives, evaluation"],y=750)
lines(c,["Introduction","A sparse index stores selected terms.","Methods","The score combines two signals.","q = a * b (2)","Results",
         "This diagram illustrates a fixture."],x=40,y=620)
chart(c,45,420,140,50)
lines(c,["Fig. 2. Two-column fixture diagram"],x=40,y=400)
lines(c,["Discussion","See Chen (2025) for another fixture.","Table 2: Index example","Term    Frequency","alpha   3","Conclusion",
         "The fixture supports structural tests.","References", "Chen, M. (2025). Graph Signals for","Document Retrieval. Fixture Notes.",
         "Khan, S. (2023). Synthetic archive design.","Fixture Notes."],x=315,y=620)
c.save()
absC="本样本用于检验中文标题、摘要及章节的结构化提取。 所有内容均为人工构造，不代表真实实验结论。"
rC1="Chen, M. (2025). Graph Signals for Document Retrieval. Fixture Notes."
rC2="Lin, R. (2025). Sparse Indexing for Research Archives. Fixture Notes."
c=make("03_chinese_eval.pdf",C,"张明；李华")
lines(c,[(C,20),"张明；李华","示例大学 信息学院","摘要：本样本用于检验中文标题、摘要及章节的结构化提取。",
         "所有内容均为人工构造，不代表真实实验结论。","关键词：文档检索；融合评估；sparse indexing",
         "一、引言","本文使用两个虚构参考文献[1-2]检验引用图谱。",
         "二、方法","定义虚构得分如下。","z = x + y (3)","三、结果"],font="STSong-Light",step=19)
chart(c,55,435)
lines(c,["图1：融合得分示意","表1：虚构变量设置","四、结论","本测试不用于推断真实科研质量。","参考文献",
         "[1] "+rC1,"[2] "+rC2],y=410,font="STSong-Light",step=19)
c.save()
gold=[
 {"file":"01_graph_signals.pdf","pages":2,"title":A,"authors":["Mira Chen","Daniel Park"],"abstract":absA,"keywords":["graph retrieval","sparse indexing","evaluation"],
  "sections":["1 Introduction","2 Methods","2.1 Evaluation","3 Results","4 Conclusion"],"captions":[["figure","1","Synthetic retrieval scores"],["table","1","Fixture parameter settings"]],
  "equations":[["1","s = x + y (1)"]],"references":[rA1,rA2],"local_targets":[B]},
 {"file":"02_sparse_index.pdf","pages":1,"title":B,"authors":["Rui Lin","Alex Ortiz"],"abstract":absB,"keywords":["sparse indexing","archives","evaluation"],
  "sections":["Introduction","Methods","Results","Discussion","Conclusion"],"captions":[["figure","2","Two-column fixture diagram"],["table","2","Index example"]],
  "equations":[["2","q = a * b (2)"]],"references":[rB1,rB2],"local_targets":[A]},
 {"file":"03_chinese_eval.pdf","pages":1,"title":C,"authors":["张明","李华"],"abstract":absC,"keywords":["文档检索","融合评估","sparse indexing"],
  "sections":["一、引言","二、方法","三、结果","四、结论"],"captions":[["figure","1","融合得分示意"],["table","1","虚构变量设置"]],
  "equations":[["3","z = x + y (3)"]],"references":[rC1,rC2],"local_targets":[A,B]}
]
(S/"gold.json").write_text(json.dumps(gold,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Generated",len(gold),"synthetic papers")
