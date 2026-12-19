# ScholarPDF Struct — 科研 PDF 结构化命令行工具

> 我把学术 PDF 拆成能直接喂给程序的结构：标题、作者、摘要、章节、图表题注、公式、参考文献，还有引用图和关键词共现图。离线跑，不调任何在线 API，唯一依赖是 pypdf。
>
> 我在本地跑通了 16 个测试（`python -m unittest discover -s tests -v`，scholarpdf 需先 `pip install -r requirements.txt`）。觉得有用麻烦点个 Star ⭐，这是我继续做下去的动力；有问题直接开 Issue。


版本 1.0.0 · Python 3.10+ · MIT · 离线运行

这是一款从**可选中文字的学术 PDF** 中提取结构信息的命令行工具。不是大模型演示，不调用任何在线 API；解析、分类、引用匹配及共现统计均在本机真实执行。运行依赖只有 pypdf。

## 1. 安装与快速开始

在 ZIP 解压后的 `scholarpdf/` 目录打开终端：

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell 可改用：.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scholarpdf samples -o output
```

不需要安装本项目即可用 `python -m scholarpdf`。也可以安装为标准 CLI：

```bash
python -m pip install .
scholarpdf --help
scholarpdf ./papers -o ./results
```

安装依赖通常需要连接软件包仓库；解析阶段不主动联网。

### 单篇、批量、替代版式

```bash
python -m scholarpdf paper.pdf -o result
python -m scholarpdf paper1.pdf paper2.pdf ./paper_dir -o result
python -m scholarpdf ./paper_dir -o result --no-recursive
python -m scholarpdf paper.pdf -o result_layout --mode layout
python -m scholarpdf ./paper_dir -o result --max-keywords 20
```

默认递归处理目录下 PDF（大小写后缀均支持），按文件内容 SHA256 去重。同名不同内容不会互相覆盖。输出使用 UTF-8，可在任意文本编辑器阅读；建议为每次独立批处理指定新输出目录，避免旧文件残留。参数使用 `--help` 查看。

退出码：0＝本批全部有文本的 PDF 成功处理；1＝至少一项错误（例如损坏、加密或无文字层）；2＝无 PDF 输入或参数错误。部分失败时正常文件仍有输出，具体看 manifest.json；识别不完整的字段通过 warnings 提醒，不等同于异常退出。

## 2. 输出

每个 PDF 生成一份 Markdown 和一份 JSON，文件名为原文件名 + 内容哈希前缀。批次级另含三份 JSON：

| 文件 | 用途 |
|---|---|
| `<name>-<hash>.md` | 便于阅读的结构化正文、摘要、作者、章节、图表标题、公式占位、参考文献 |
| `<name>-<hash>.json` | 机器可读全部字段、识别来源、位置证据、警告 |
| `citation_graph.json` | 有向引用图（本批文档 + 外部参考条目节点） |
| `keyword_graph.json` | 文档—关键词二部边、关键词—关键词共现边 |
| `manifest.json` | 输入、输出、去重、错误、警告、批次摘要 |

### 结构化 JSON 字段

| 字段 | 含义 |
|---|---|
| schema_version, document_id, sha256, source_file, page_count | 格式版本及来源标识 |
| status, extraction_mode, extracted_line_count, warnings | 运行状态、模式与识别风险 |
| title, title_source, title_evidence | 标题、来源（pdf_metadata/heuristic/missing）与证据 |
| authors, authors_raw, authors_source, authors_evidence | 分割后的作者、原作者文本、来源及证据 |
| metadata, preamble | PDF 内建元数据及首页正文前文字 |
| abstract, abstract_evidence | 摘要及原文证据 |
| keywords, keywords_evidence | 声明关键词（没有则留空；图谱另行按词频生成） |
| sections | 章节数组：id、heading、level、heading_evidence、content |
| captions | 图/表分类、编号、说明、所属章节、原文证据 |
| equations | 公式编号、原始提取文本、所属章节、证据 |
| references | 文献条目 id、编号、原文、年、DOI、标题提示、证据数组 |
| citation_mentions | 正文数字引用（含范围）和常见作者-年份引用、绑定条目 ID、不确定编号或姓名年份、所在章节及证据 |

证据对象：`{"page": 1, "line": 11, "text": "s = x + y (1)"}`。页码和行号均从 1 起算；行号指 pypdf 相应模式的**提取文本行**，不是 PDF 印刷行，也不是字形坐标。文本经 Unicode NFKC 与空白归一化。PDF 元数据可能没有对应页面证据；该字段允许为空。Markdown 中公式为 `[公式 1]`，公式原始文本在 JSON 保存。

章节以平面列表保存 level（如 2.1 的 level=2）而非强制树，以避免对不规则编号误构层级。图表只提取标题，不检测图形像素或重建表格。

## 3. 引用关系图

`citation_graph.json` 的核心结构示意（ID 为说明用）：

```json
{
  "schema_version": "1.0",
  "directed": true,
  "nodes": [
    {"id": "pdf-a", "type": "document", "label": "论文 A"},
    {"id": "ref-x", "type": "external_reference", "label": "未解析文献"}
  ],
  "edges": [
    {"source": "pdf-a", "target": "ref-x", "type": "cites", "reference_id": "r1", "resolution": "unresolved", "resolved_to_local": false, "inline_mentions": 1}
  ]
}
```

算法：每个可提取参考文献产生一条**文档 → 被引用对象**的边；先尝试参考条目 DOI 和本批文档前言/Subject 中的 DOI 精确匹配，再尝试归一化完整标题出现在参考条目中。只在唯一候选时连接批内文档，否则保留外部参考节点；相同 DOI 或归一原文可合并外部节点。边记录证据、匹配策略和正文引用次数。批内标题匹配依旧是启发式，不能用于证明文献身份；不会联网校验 DOI，不会凭空补全文献。作者-年份只在参考文献中存在唯一首位姓氏+年份匹配时绑定。

## 4. 关键词图谱

`keyword_graph.json` 使用 `nodes` 与 `edges`，可自行导入 ECharts、Cytoscape、Gephi 或 NetworkX（本项目不附这些可视化依赖）。节点 type 为 document / keyword；边 type：

- `has_keyword`：文档与关键词连接；声明关键词 weight=1，频率候选 weight=词频；method 指示 declared/frequency。
- `co_occurs`：两个词在同一篇文档内出现；weight=共同出现的文档数量（非全文相邻词次数）。

优先使用文档内声明的关键词或 PDF 元数据；缺失时使用标题、摘要和正文的词频，过滤一组英文停用词。中文回退为连续汉字片段，不是高质量中文分词或专业名词识别。每篇图谱最多默认 12 个关键词，可通过参数修改。

## 5. 解析原理与边界

1. pypdf 读取文字层及元数据，按页保留提取文本行；过滤边缘页码及重复页眉页脚的后续出现。
2. 标题/作者先用非通用 PDF 元数据，否则由摘要、关键词或第一节前的文本启发式推断并标注来源。
3. 识别中英文常见摘要、关键词、数字编号和章节名；使用状态机处理摘要、正文、参考文献。
4. 图表标题以 Figure/Fig./Table/图/表及编号识别；短的、含数学符号的独立表达式转为占位；原始文字保留。
5. 依据编号或常见作者年份格式合并换行参考条目，抽取年份、DOI 和可选标题提示。
6. 构建引用图与关键词图，结构化保存本机。

**注意：** 这是规则型解析器，不是 GROBID、OCR、版面神经网络或公式识别引擎。适合常见文本型文章。扫描件、缺少正确 ToUnicode 映射、自定义字体、公式以图像/路径绘制、数学多行/矩阵、内联公式、复杂跨栏、混合语言作者、没有标准编号/章节名的论文可能识别不完整或错序。长标题、作者姓名/机构和多行图注不保证精确拆分；参考文献之后的附录可能被归入参考文献。可对复杂 PDF 尝试 `--mode layout`，但该模式也不是通用双栏阅读顺序重建。双栏样本特意按阅读顺序写入 PDF 内容流。作者名的拆分不做 ORCID 身份确认。需要高可靠成果请抽查证据、对比原 PDF。

输入仅作为数据文本处理；不会打开其中的链接、执行 PDF 内嵌动作或发送文件到外部服务。不可信/超大 PDF 仍应在受限进程中解析，本工具未设置进程内存或时间上限。

## 6. 样本与可复现测试

`samples/` 包含 **3 篇原创合成学术样本**（非真实发表论文、没有真实研究结论）：
- 01_graph_signals.pdf：英文双页、有元数据，数字引用及子章节。
- 02_sparse_index.pdf：英文双栏、无有效标题/作者元数据、作者—年份型参考文献。
- 03_chinese_eval.pdf：中文正文、中文标题、数字范围引用。

`samples/gold.json` 为独立预定义标注；`example_output/` 是实际运行输出，含每篇 Markdown、JSON 与两个图谱。质量报告基于样本实测而非预计。以下命令可复现：

```bash
python -m unittest discover -s tests -v
python -m scholarpdf samples -o verify_output
python tools/evaluate.py --output verify_output --report-dir verify_output
```

可选：重新生成 PDF 测试夹具（运行依赖之外，需 reportlab）。

```bash
python -m pip install reportlab
python tools/make_samples.py
```

评估将字段归一为精确匹配项，计算 TP/FP/FN、Precision/Recall/F1，另比对顺序和图谱关系。执行结果和局限见 `提取质量报告.md`、`quality_report.json`、`test_run.log`。本测试仅覆盖 3 篇合成文本层样本，不能外推真实论文准确率。

## 7. 代码目录

```text
scholarpdf/
├── scholarpdf/
│   ├── extract.py      # PDF 文本与结构解析规则
│   ├── graph.py        # 引用图及关键词共现
│   ├── render.py       # Markdown 输出
│   ├── cli.py          # 批量、错误隔离及输出
│   └── __main__.py
├── samples/            # 三篇样本及标准答案
├── tests/              # unittest 测试（无需 pytest）
├── tools/              # 样本生成与评估
├── example_output/     # 真实运行结果
├── 提取质量报告.md
├── quality_report.json
├── test_run.log
├── pyproject.toml
├── requirements.txt
├── LICENSE
└── README.md
```

扩展规则：在 extract.py 中调整 ABSTRACT / KEYWORDS / NAMED / NUMBERED / CAPTION / REFS 等正则；在 equation_info() 增加独立公式判断，在 parse_refs() 适配参考文献风格；修改后添加对应 PDF/测试，再重跑质量评估。图谱解析策略见 graph.py。
