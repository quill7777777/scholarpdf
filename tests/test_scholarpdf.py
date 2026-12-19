import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from pypdf import PdfWriter
from scholarpdf import extract_pdf,build_graphs
from scholarpdf.extract import citation_labels, equation_info, normalize, doi_from
from scholarpdf.render import markdown
from tools.evaluate import evaluate

ROOT=Path(__file__).resolve().parents[1]
SAMPLES=ROOT/"samples"

class ScholarPDFTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs=[extract_pdf(p) for p in sorted(SAMPLES.glob("*.pdf"))]
    def cli(self,*args):
        return subprocess.run([sys.executable,"-m","scholarpdf",*map(str,args)],cwd=ROOT,capture_output=True,text=True)
    def test_gold_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            r=self.cli(SAMPLES,"-o",td)
            self.assertEqual(r.returncode,0,r.stderr)
            report=evaluate(Path(td))
            self.assertEqual(report["micro"],{"tp":53,"fp":0,"fn":0,"precision":1.0,"recall":1.0,"f1":1.0})
            self.assertTrue(all(m["ordered_exact"] for p in report["per_document"] for m in p["fields"].values()))
            self.assertTrue(all(m["f1"]==1 for m in report["graphs"].values() if isinstance(m,dict)))
            m=json.loads((Path(td)/"manifest.json").read_text())
            self.assertEqual(m["processed_unique"],3)
            for item in m["items"]:
                self.assertTrue((Path(td)/item["markdown"]).exists())
                self.assertTrue((Path(td)/item["json"]).exists())
    def test_evidence(self):
        for d in self.docs:
            for x in d["captions"]+d["equations"]:
                self.assertIn("text",x["evidence"])
                self.assertTrue(1<=x["evidence"]["page"]<=d["page_count"])
                self.assertGreaterEqual(x["evidence"]["line"],1)
            for r in d["references"]:
                self.assertTrue(r["evidence"])
    def test_markdown_contains_placeholders_and_sections(self):
        md=markdown(self.docs[0])
        self.assertIn("### 2.1 Evaluation",md)
        self.assertIn("[公式 1]",md)
        self.assertIn("Figure 1: Synthetic retrieval scores",md)
        self.assertIn("参考文献",md)
    def test_numeric_range(self):
        self.assertEqual(list(citation_labels("see [1-3, 5; 7]")),[("[1-3, 5; 7]",["1","2","3","5","7"])])
        self.assertEqual(self.docs[2]["citation_mentions"][0]["reference_ids"],["r1","r2"])
    def test_author_year(self):
        mentions=[x for x in self.docs[1]["citation_mentions"] if x["type"]=="author_year"]
        self.assertEqual(mentions[0]["reference_ids"],["r1"])
    def test_formula_filter(self):
        self.assertIsNone(equation_info("The estimated value of x equals y in this study."))
        self.assertIsNone(equation_info("We found that x = y in the experiment."))
        self.assertEqual(equation_info("f(x) = x + 1 (9)"),"9")
    def test_graph_valid_edges(self):
        c,k=build_graphs(self.docs)
        for graph in [c,k]:
            ids={n["id"] for n in graph["nodes"]}
            for e in graph["edges"]:
                self.assertIn(e["source"],ids);self.assertIn(e["target"],ids)
        self.assertEqual(sum(e["resolved_to_local"] for e in c["edges"]),4)
        self.assertEqual(sum(e["inline_mentions"] for e in c["edges"]),7)
    def test_graph_doi_match(self):
        docs=copy.deepcopy(self.docs[:2])
        docs[1]["metadata"]["/Subject"]="DOI: 10.0000/fixture-b"
        docs[0]["references"][0]["doi"]="10.0000/fixture-b"
        c,_=build_graphs(docs)
        self.assertEqual(c["edges"][0]["resolution"],"doi")
        self.assertEqual(doi_from("doi: 10.0000/fixture-b."),"10.0000/fixture-b")
    def test_duplicate_input(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);a=t/"one.pdf";b=t/"two.pdf"
            a.write_bytes((SAMPLES/"01_graph_signals.pdf").read_bytes());b.write_bytes(a.read_bytes())
            r=self.cli(t,"-o",t/"out")
            self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads((t/"out/manifest.json").read_text())
            self.assertEqual(d["processed_unique"],1)
            self.assertEqual({i["status"] for i in d["items"]},{"ok","duplicate_skipped"})
    def test_mixed_valid_corrupt(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td);bad=t/"bad.pdf";bad.write_bytes(b"invalid")
            r=self.cli(bad,SAMPLES/"01_graph_signals.pdf","-o",t/"out")
            self.assertEqual(r.returncode,1,r.stderr)
            d=json.loads((t/"out/manifest.json").read_text())
            self.assertEqual(d["processed_unique"],1);self.assertEqual(len(d["errors"]),1)
    def test_blank_page_warning(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"blank.pdf"
            w=PdfWriter();w.add_blank_page(width=200,height=200);w.write(p)
            d=extract_pdf(p)
            self.assertEqual(d["status"],"no_text")
            self.assertTrue(any("OCR" in x for x in d["warnings"]))
            r=self.cli(p,"-o",Path(td)/"out")
            self.assertEqual(r.returncode,1,r.stderr)
    def test_no_input(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(self.cli(td,"-o",Path(td)/"out").returncode,2)
    def test_layout_mode_single_column(self):
        d=extract_pdf(SAMPLES/"01_graph_signals.pdf",mode="layout")
        self.assertEqual(d["title"],self.docs[0]["title"])
        self.assertTrue(d["sections"])
    def test_keyword_fallback(self):
        d=copy.deepcopy(self.docs[0]);d["keywords"]=[]
        _,k=build_graphs([d],max_keywords=4)
        edges=[e for e in k["edges"] if e["type"]=="has_keyword"]
        self.assertEqual(len(edges),4)
        self.assertTrue(all(e["method"]=="frequency" for e in edges))
    def test_untrusted_html_escaped(self):
        d=copy.deepcopy(self.docs[0]);d["title"]="<script>bad</script>"
        md=markdown(d)
        self.assertNotIn("<script>",md);self.assertIn("&lt;script&gt;",md)
    def test_recursive_flag_and_same_basename(self):
        with tempfile.TemporaryDirectory() as td:
            t=Path(td)
            for i,p in enumerate(sorted(SAMPLES.glob("*.pdf"))[:2]):
                d=t/str(i);d.mkdir();(d/"same.pdf").write_bytes(p.read_bytes())
            r=self.cli(t,"--no-recursive","-o",t/"out")
            self.assertEqual(r.returncode,2)
            r=self.cli(t,"-o",t/"out")
            self.assertEqual(r.returncode,0,r.stderr)
            m=json.loads((t/"out/manifest.json").read_text())
            self.assertEqual(m["processed_unique"],2)
            self.assertEqual(len(list((t/"out").glob("same-*.json"))),2)

if __name__=="__main__":unittest.main()
