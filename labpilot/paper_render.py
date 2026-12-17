"""One set of reviewed fields, two editable renderings. Never splice unescaped TeX."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import panel
from .brief import _link, escape
from .manuscript import TOKEN, is_reference
from .study import local_file

PREAMBLE = r"""\documentclass[UTF8,zihao=5,a4paper,fontset=fandol]{ctexart}
\usepackage[margin=24mm,top=23mm,bottom=24mm]{geometry}
\usepackage{xcolor,booktabs,tabularx}
\definecolor{ink}{HTML}{142D3A}
\definecolor{accent}{HTML}{006960}
\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt plus 0.6pt}
\setlength{\emergencystretch}{3em}
\linespread{1.19}
\raggedbottom
\newcommand{\blocktitle}[1]{\par\addvspace{8pt}\noindent{\large\bfseries\color{accent}#1}\par\nobreak}
\begin{document}
\pagestyle{plain}
\color{ink}
{\small\color{accent}\textbf{LABPILOT} \quad / \quad RESEARCH DRAFT \hfill 实验研究初稿}\par
{\color{accent}\hrule height 0.7pt}\vspace{8pt}
"""

TE = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "_": r"\_",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    "−": r"$-$",
    "→": r"$\rightarrow$",
    "×": r"$\times$",
    "≤": r"$\leq$",
    "≥": r"$\geq$",
    "±": r"$\pm$",
    "·": r"$\cdot$",
    "|": r"\textbar{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
}


def tex(value) -> str:
    return "".join(TE.get(c, c) for c in str(value))


def _wrap(value):
    return r"\allowbreak{}".join(tex(s) for s in re.split(r"(?<=[./_-])", value))


def _url(source):
    u = urlsplit(source)
    if u.scheme in ("http", "https") and u.netloc and not u.username and not u.password:
        return quote(source, safe=":/?#&=.+~_%@-")
    return None


def _bib(refs):
    blocks = []
    for i, ref in enumerate(refs, 1):
        if not is_reference(ref):
            continue
        fields = {
            "title": "{" + tex(ref["title"]) + "}",
            "author": " and ".join("{" + tex(n) + "}" for n in ref["authors"]),
            "year": str(ref["year"]),
        }
        if "doi" in ref:
            fields["doi"] = tex(ref["doi"])
        if url := _url(ref["source"]):
            fields["url"] = tex(url)
        blocks.append(
            "@misc{work"
            + str(i)
            + ",\n"
            + ",\n".join("  " + k + " = {" + v + "}" for k, v in fields.items())
            + "\n}\n"
        )
    return "\n".join(blocks) or "% No complete bibliographic records supplied.\n"


class Draft:
    def __init__(self, title, content, folder, dest, view):
        self.folder = folder
        self.target = dest / "paper.md"
        self.view = view
        self.md = [
            "# " + escape(title),
            "",
            "> **研究初稿**　正文中的实验读数可在文末逐项复核。",
            "",
        ]
        self.latex = [PREAMBLE, r"{\LARGE\bfseries " + tex(title) + r"\par}"]
        self.sections = []
        self.content = content

    def heading(self, name, depends_on=()):
        self.md.extend(["## " + name, ""])
        self.latex.append(r"\blocktitle{" + tex(name) + "}")
        self.sections.append(
            {"heading": name, "depends_on": list(depends_on), "markdown_line": len(self.md) - 1}
        )

    def p(self, text):
        self.md.extend([escape(text), ""])
        self.latex.append(tex(text) + r"\par")

    def numeric_link(self, key, value, field=None, line=None):
        fact = self.view["facts"][key]
        path = local_file(self.folder, fact["source"]["path"])
        if "paired" in fact:
            example = {"gains": "gain", "losses": "loss"}.get(field)
            line = fact["paired"]["examples"].get(example, {}).get("line")
            if not example:
                # Totals come from the full set of scored pairs, not one illustrative CSV row.
                index = self.view["timeline"]
                event = next(e for e in index if e["revision"] == fact["revision"])
                path = self.folder / "history" / f"{event['number']:06}.json"
        elif line is None:
            line = fact["line"]
        return _link(path, self.target, value, line)

    def author_markdown(self, paragraph):
        src = paragraph["source"]
        out = []
        offset = 0
        for item, m in zip(paragraph["bindings"], TOKEN.finditer(src)):
            out.append(escape(src[offset : m.start()]))
            if "reference" in item:
                note = self.view["plan"]["prior_work"][item["reference"] - 1]
                link = _url(note["source"])
                number = escape(item["rendered"])
                out.append(f"[{number}]({link})" if link else number)
            else:
                out.append(
                    self.numeric_link(
                        item["experiment"], item["rendered"], item.get("field"), item.get("line")
                    )
                )
            offset = m.end()
        return "".join(out) + escape(src[offset:])

    def prose(self, section):
        found = False
        for p in self.content:
            if p["section"] == section:
                found = True
                self.p(p["text"])
                self.md[-2] = self.author_markdown(p)
                keys = self.sections[-1]["depends_on"]
                for binding in p["bindings"]:
                    if (key := binding.get("experiment")) and key not in keys:
                        keys.append(key)
        return found

    def paired_table(self, pairs):
        columns = ["比较", "样本量", "候选", "参照", "新增", "丢失", "净差", "百分点", "p 值"]
        self.md.extend(["| " + " | ".join(columns) + " |", "|---|" + "---:|" * 8])
        self.latex.extend(
            [
                r"\par\smallskip\begingroup\small\setlength{\tabcolsep}{7pt}",
                r"\begin{tabularx}{\linewidth}{@{}Xrrrrrrrr@{}}\toprule",
                " & ".join(map(tex, columns)) + r" \\ \midrule",
            ]
        )
        for key, f in pairs.items():
            data = f["paired"]
            row = [
                key,
                str(data["n"]),
                str(data["candidate"]),
                str(data["reference"]),
                str(data["gains"]),
                str(data["losses"]),
                f"{f['value']:+d}",
                f"{data['net_pp']:+.2f}",
                f"{data['mcnemar_p']:.4g}",
            ]
            fields = (
                "n",
                "candidate",
                "reference",
                "gains",
                "losses",
                "value",
                "net_pp",
                "mcnemar_p",
            )
            links = [self.numeric_link(key, v, field) for field, v in zip(fields, row[1:])]
            self.md.append("| " + " | ".join([escape(key), *links]) + " |")
            self.latex.append(" & ".join([_wrap(key), *map(tex, row[1:])]) + r" \\")
        self.latex.extend([r"\bottomrule\end{tabularx}\par\endgroup"])
        self.md.append("")
        self.p(
            "候选与参照列为同一批样本中得分为 1 的数量。p 值来自各行的双侧精确 McNemar 检验，未作多重比较校正。它们依赖配对单位之间的独立性，不检验行间的差异。"
        )


def _references(draft, refs):
    if not refs:
        return
    draft.heading("参考文献与数据来源")
    draft.latex.append(r"\begingroup\small")
    for i, ref in enumerate(refs, 1):
        source = ref["source"]
        locator = ref.get("locator", "原文位置待补")
        title = ref.get("title") or locator
        byline = ""
        if "authors" in ref:
            byline = ", ".join(ref["authors"][:4])
            if len(ref["authors"]) > 4:
                byline += " et al."
        if ref.get("year"):
            byline += f" ({ref['year']})"
        md = f"**[{i}]** " + (escape(byline) + ". " if byline else "")
        link = _url(source)
        md += f"[{escape(title)}]({link})" if link else escape(title) + " · " + escape(source)
        if title != locator:
            md += " · " + escape(locator)
        draft.md.extend([md, ""])
        short = byline + ". " + title if byline else title
        origin = "DOI " + ref["doi"] if ref.get("doi") else source
        if "github.com/" in source:
            origin = re.sub(r"/blob/([0-9a-f]{8})[0-9a-f]{32}/", r"/blob/\1/", source)
        draft.latex.append(
            r"\noindent [" + str(i) + "] " + tex(short) + r" \quad " + _wrap(origin) + r"\par"
        )
    draft.latex.append(r"\endgroup")


def _trace(draft, folder, target, view):
    draft.md.extend(
        [
            "## 复核原始证据",
            "",
            _link(folder / "plan.json", target, "研究方案")
            + " · "
            + _link(target.parent / "evidence.json", target, "段落与证据索引")
            + " · "
            + _link(target.parent / "paper.tex", target, "LaTeX 源稿")
            + " · "
            + _link(target.parent / "references.bib", target, "BibTeX"),
            "",
        ]
    )
    for key, f in view["facts"].items():
        src = f["source"]
        path = local_file(folder, src["path"])
        if pair := f.get("paired"):
            links = [_link(path, target, "完整配对表")]
            for k, word in (("gain", "新增样本"), ("loss", "丢失样本")):
                if sample := pair["examples"].get(k):
                    links.append(_link(path, target, word, sample["line"]))
        else:
            links = [_link(path, target, src.get("pointer", "引用原文"), f["line"])]
        if run := f.get("run"):
            links.append(_link(local_file(folder, run["receipt"]), target, "执行收据"))
        draft.md.append(f"- **{escape(key)}**　" + " · ".join(links))
    for p in draft.sections:
        for key in p["depends_on"]:
            if key not in view["facts"]:
                raise ValueError("段落依赖未知证据")
    draft.md.extend(
        ["", "该初稿依据固定版本生成。表格与绑定字段可复算，文字解释和引文含义须由作者核准。"]
    )
    draft.latex.append(r"\vfill\smallskip{\color{accent}\hrule height 0.4pt}")
    draft.latex.append(
        r"{\small LabPilot \quad / \quad "
        + tex(view["revision"][:12])
        + r"\hfill "
        + tex("逐项依据见同目录的 evidence.json")
        + r"}"
    )


def render(folder: Path, dest: Path, view: dict, title: str, content: list[dict]):
    plan, facts, conclusion = view["plan"], view["facts"], view["conclusion"]
    refs = plan.get("prior_work", [])
    d = Draft(title, content, folder, dest, view)
    d.heading("摘要", facts)
    if not d.prose("摘要"):
        d.p(conclusion["statement"])
    d.heading("研究问题与已有工作")
    if title != plan["question"]:
        d.p(plan["question"])
    d.prose("动机")
    for i, ref in enumerate(refs, 1):
        if "factors" not in ref:
            d.p(f"{ref['finding']} [{i}] {ref['gap']}")
    if not refs:
        d.p("当前方案未登记已读文献。此稿只能描述本次观察，相关工作和新颖性有待核实。")
    d.heading("实验设计")
    d.p(plan["scope"])
    d.p(plan["origin"])
    authored_method = d.prose("方法")
    d.p(plan["decision"])
    for key, test in plan["experiments"].items():
        if key in facts and not authored_method:
            d.p(key + "　" + test["action"])
        elif key not in facts:
            d.p(key + "　" + ("未满足执行条件。" if key in view["skipped"] else "尚无有效读数。"))
    d.heading("实验结果", facts)
    if pairs := {k: f for k, f in facts.items() if "paired" in f}:
        d.paired_table(pairs)
    for key, f in facts.items():
        if "paired" in f:
            continue
        if f["method"] == "interpretation":
            d.p(f"{key}　原文片段为「{f['source']['quote']}」。研究者判读依据为「{f['why']}」。")
        else:
            meaning = plan["experiments"][key]["outcomes"][f["outcome"]]
            d.p(f"{key}　记录值为 {f['value']}，对应预定结果「{meaning}」。")
    d.prose("结果")
    d.heading("竞争解释与反证", facts)
    for h, text in plan["hypotheses"].items():
        reason = view["challenged"].get(h)
        d.p(
            text
            + (
                "这一预测与 " + ", ".join(reason) + " 的读数冲突。"
                if reason
                else "目前与观察相容。"
            )
        )
    if review := view.get("panel"):
        d.heading("评审预测与实测", facts)
        d.p("评审在各自的任务上给出预测，以下仅比较与证据的相容性。预测本身不计作实验结果。")
        for line in (
            panel.describe(review) if review["state"] == "revealed" else ["尚无齐备的预测。"]
        ):
            d.p(line)
    d.heading("讨论与局限", facts)
    d.prose("讨论")
    d.p(conclusion["limit"])
    d.prose("局限")
    d.heading("结论", facts)
    d.p(conclusion["statement"])
    if view["gate"]:
        d.p("原方案的决策规则给出以下建议。" + view["gate"]["action"])
    d.p(conclusion["reopen"])
    _references(d, refs)
    _trace(d, folder, dest / "paper.md", view)
    return {
        "paper.md": "\n".join(d.md) + "\n",
        "paper.tex": "\n".join(d.latex) + "\n\\end{document}\n",
        "references.bib": _bib(refs),
    }, d.sections
