#!/usr/bin/env python3
"""Monta o artigo no modelo oficial da Revista Tópicos (modelo.docx) a partir do texto exportado."""
import re, copy, sys
import docx
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

import os
# Uso (na pasta D:\\Artigo_pmpa\\RTM):
#   python artigo\\montar_artigo.py artigo\\artigo_texto.md artigo\\modelo_artigo.docx artigo\\Artigo_RTM_CPC_I_Revista_Topicos.docx .
# O último argumento é a pasta RTM, onde estão Figura1_Fluxograma.png, Figura2_Mapa_CPC_I.png e saida_rtm\\.
# Requer: pip install python-docx   (o PDF sai ao abrir o .docx no Word e "Salvar como PDF")
MD, MODELO, SAIDA = sys.argv[1], sys.argv[2], sys.argv[3]
BASE = sys.argv[4] if len(sys.argv) > 4 else "."
# Cada figura tem PNG e SVG com o mesmo nome. O SVG (vetorial) vai para o Word e o PDF;
# o PNG fica como reserva para programas que não leem SVG.
FIGS = {1: os.path.join(BASE, "Figura1_Fluxograma.png"),
        2: os.path.join(BASE, "Figura2_Mapa_CPC_I.png"),
        3: os.path.join(BASE, "saida_rtm", "fig3_fatores_cpc1.png"),
        4: os.path.join(BASE, "saida_rtm", "fig4_terreno_risco_cpc1.png"),
        5: os.path.join(BASE, "saida_rtm", "fig5_validacao_cpc1.png")}
FIG_W = {1: 15.0, 2: 16.0, 3: 16.0, 4: 16.0, 5: 16.0}
TNR = "Times New Roman"
LARG7 = [2.9, 2.0, 2.0, 2.0, 3.2, 1.5, 2.4]            # Tabela 2 (100 repetições)
LARG = {"Quadro": [3.4, 6.2, 6.4], "Tabela": [3.6, 3.8, 1.5, 2.5, 1.7, 1.9]}
VERMELHO = RGBColor(0xC0, 0x00, 0x00)

REFS = []          # parágrafos das referências (recebem um marcador para os links das citações)
d = docx.Document(MODELO)
body = d.element.body
paras = d.paragraphs
ref_run = copy.deepcopy([r for r in paras[8]._p.iter(qn("w:r")) if r.find(qn("w:footnoteReference")) is not None][0])
# As 4 linhas em branco do início do modelo só abrem espaço para o logotipo; sem ele, o título
# começa no topo da página.
keep = set()
# sem o logotipo da revista no cabeçalho da 1ª página (a revista insere a identidade na diagramação)
for _sec in d.sections:
    for _h in (_sec.first_page_header, _sec.header):
        for _dr in list(_h._element.iter(qn("w:drawing"))):
            _r = _dr.getparent()
            _r.getparent().remove(_r)
for el in list(body):
    if el.tag == qn("w:sectPr") or id(el) in keep:
        continue
    body.remove(el)

# ---------------------------------------------------------------- texto
def limpar(s):
    s = s.replace("&#91;", "[").replace("\\[", "[").replace("\\]", "]").replace("\\*", "*").replace("\\_", "_")
    return s.strip()

lines = open(MD, encoding="utf-8").read().split("\n")
notas = {}
for ln in lines:
    m = re.match(r"\[\^(\d+)\]:\s*(.*)", ln)
    if m:
        notas[m.group(1)] = limpar(m.group(2))

# ---------------------------------------------------------------- utilidades
def runs(p, texto, size=None, color=None, italic_all=False, bold_all=False):
    """Escreve texto com **negrito** e *itálico* em linha; [^n] vira nota de rodapé no lugar."""
    if re.search(r"\[\^\d+\]", texto):
        for parte in re.split(r"(\[\^\d+\])", texto):
            m = re.fullmatch(r"\[\^(\d+)\]", parte)
            if m:
                if m.group(1) in notas: nota_rodape(p, notas[m.group(1)], int(m.group(1)))
            elif parte:
                runs(p, parte, size, color, italic_all, bold_all)
        return p
    if re.search(r"https?://", texto) and not getattr(runs, "_em_link", False):
        for parte in re.split(r"(https?://[^\s)\]]+[^\s)\].,;])", texto):
            if re.match(r"https?://", parte):
                _hiperlink(p, parte, size)
            elif parte:
                runs._em_link = True
                runs(p, parte, size, color, italic_all, bold_all)
                runs._em_link = False
        return p
    for tok in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", texto):
        if not tok:
            continue
        b = tok.startswith("**")
        i = (not b) and tok.startswith("*")
        t = tok[2:-2] if b else tok[1:-1] if i else tok
        r = p.add_run(t)
        r.font.name = TNR
        r._element.rPr.rFonts.set(qn("w:cs"), TNR)
        if size: r.font.size = Pt(size)
        if b or bold_all: r.bold = True
        if i or italic_all: r.italic = True
        if color is not None: r.font.color.rgb = color
    return p

def _hiperlink(p, url, size=None):
    """Endereço da web clicável no Word e no PDF (azul, sublinhado)."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    rid = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
    r = OxmlElement("w:r"); rp = OxmlElement("w:rPr")
    f = OxmlElement("w:rFonts")
    for a in ("w:ascii", "w:hAnsi", "w:cs"): f.set(qn(a), TNR)
    rp.append(f)
    c = OxmlElement("w:color"); c.set(qn("w:val"), "1F4E8C"); rp.append(c)
    u = OxmlElement("w:u"); u.set(qn("w:val"), "single"); rp.append(u)
    if size:
        sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(int(size * 2))); rp.append(sz)
    r.append(rp)
    t = OxmlElement("w:t"); t.text = url; t.set(qn("xml:space"), "preserve"); r.append(t)
    h.append(r); p._p.append(h)

def par(texto="", style="Texto", align=None, size=None, ls=None, after=None, before=None, fi=None,
        color=None, italic=False, keep_next=False):
    p = d.add_paragraph(style=style)
    pf = p.paragraph_format
    if align is not None: p.alignment = align
    if ls is not None: pf.line_spacing = ls
    if after is not None: pf.space_after = Pt(after)
    if before is not None: pf.space_before = Pt(before)
    if fi is not None: pf.first_line_indent = Cm(fi)
    if keep_next: pf.keep_with_next = True
    if texto: runs(p, texto, size=size, color=color, italic_all=italic)
    return p

def sem_numeracao(p):
    pPr = p._p.get_or_add_pPr()
    num = OxmlElement("w:numPr")
    il = OxmlElement("w:ilvl"); il.set(qn("w:val"), "0")
    ni = OxmlElement("w:numId"); ni.set(qn("w:val"), "0")
    num.append(il); num.append(ni)
    pPr.insert(1, num)

def titulo_secao(t):
    p = d.add_paragraph(style="Heading 1"); sem_numeracao(p)
    runs(p, t); p.paragraph_format.keep_with_next = True
    return p

def nivel(p, n):
    """Nível de tópico (vira marcador/bookmark no PDF): 0 = seção, 1 = subseção."""
    pPr = p._p.get_or_add_pPr()
    for o in pPr.findall(qn("w:outlineLvl")): pPr.remove(o)
    o = OxmlElement("w:outlineLvl"); o.set(qn("w:val"), str(n)); pPr.append(o)

def subtitulo(t):
    p = d.add_paragraph(style="Subtítulo nível 2"); sem_numeracao(p); nivel(p, 1)
    p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    runs(p, t, size=12, bold_all=True)
    return p

def legenda(t):   # título de figura/quadro/tabela, acima
    return par(t, style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, ls=1.0,
               before=6, after=4, keep_next=True)

def fonte(t):     # fonte, abaixo (não se divide entre páginas)
    p = par(t, style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, ls=1.0, after=12)
    p.paragraph_format.keep_together = True
    return p

def borda(cell, lados):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for lado in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{lado}")
        if lado in lados:
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "6"); e.set(qn("w:color"), "000000")
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)
    tcPr.append(b)

def tabela(linhas, tipo):
    cab = [limpar(c) for c in linhas[0].strip("|").split("|")]
    dados = [[limpar(c) for c in l.strip("|").split("|")] for l in linhas[2:]]
    t = d.add_table(rows=1 + len(dados), cols=len(cab))
    t.alignment = 1
    t.autofit = False
    larg = LARG[tipo] if len(LARG[tipo]) == len(cab) else LARG7 if len(cab) == 7 else \
        [4.2] + [round(11.8 / (len(cab) - 1), 2)] * (len(cab) - 1)        # outra tabela: 1ª coluna larga
    for j, w in enumerate(larg):
        t.columns[j].width = Cm(w)
    grid = t._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(larg[j] * 567)))
    for row in t.rows:
        trPr = row._tr.get_or_add_trPr(); cs = OxmlElement("w:cantSplit"); trPr.append(cs)
    for i, row in enumerate([cab] + dados):
        for j, v in enumerate(row):
            c = t.cell(i, j); c.text = ""
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(1); p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            if tipo == "Tabela" and j > (1 if len(cab) == 6 else 0): p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(v); r.font.name = TNR; r.font.size = Pt(10); r.bold = (i == 0)
            p.paragraph_format.keep_with_next = True   # inclusive a última linha: mantém a tabela junto da fonte
            c.width = Cm(larg[j])
            if tipo == "Quadro":
                borda(c, ("top", "left", "bottom", "right"))
            else:   # tabela ABNT/IBGE: laterais abertas
                lados = {"top"} if i == 0 else set()
                if i == 0: lados.add("bottom")
                if i == len(dados): lados.add("bottom")
                borda(c, tuple(lados))
    return t

def _omml(latex):
    """LaTeX -> equação nativa do Word (OMML) via pandoc; None se o pandoc não estiver disponível."""
    import shutil, subprocess, tempfile, zipfile
    exe = shutil.which("pandoc")
    if not exe:
        try:
            import pypandoc
            exe = pypandoc.get_pandoc_path()
        except Exception:
            return None
    with tempfile.TemporaryDirectory() as tmp:
        md, dx = os.path.join(tmp, "e.md"), os.path.join(tmp, "e.docx")
        open(md, "w", encoding="utf-8").write("$$" + latex + "$$\n")
        if subprocess.run([exe, md, "-o", dx], capture_output=True).returncode:
            return None
        xml = zipfile.ZipFile(dx).read("word/document.xml").decode("utf-8")
    from lxml import etree
    raiz = etree.fromstring(xml.encode("utf-8"))
    M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
    om = raiz.find(".//{%s}oMath" % M)
    return om

def _imagem_eq(latex):
    """Plano B: desenha a equação como imagem (matplotlib)."""
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt, tempfile
    tex = latex.replace("\\text{", "\\mathrm{").replace("\\mathbf{1}", "\\mathbf{1}\\,")
    tex = re.sub(r"\\le(?![a-z])", r"\\leq", re.sub(r"\\ge(?![a-z])", r"\\geq", tex)).replace("\\lvert", "|").replace("\\rvert", "|").replace("\\lVert", "\\|").replace("\\rVert", "\\|")
    fig = plt.figure(figsize=(0.01, 0.01)); fig.text(0, 0, f"${tex}$", fontsize=13)
    arq = tempfile.mktemp(suffix=".png"); fig.savefig(arq, dpi=300, bbox_inches="tight", pad_inches=0.02,
                                                       transparent=True); plt.close(fig)
    return arq

def _latex_eq(latex):
    """Compõe a equação com LaTeX de verdade (pdflatex, fonte Computer Modern) e devolve
    (png, svg, largura_pt, altura_pt) ou None se o LaTeX não estiver disponível."""
    import shutil, subprocess, tempfile, hashlib
    if not shutil.which("pdflatex") or not shutil.which("pdftocairo"):
        return None
    tex = latex.replace("\\le ", "\\leq ").replace("\\ge ", "\\geq ")
    chave = hashlib.md5(tex.encode("utf-8")).hexdigest()[:12]
    pasta = os.path.join(tempfile.gettempdir(), "rtm_eq"); os.makedirs(pasta, exist_ok=True)
    base = os.path.join(pasta, chave)
    if not os.path.exists(base + ".svg"):
        fonte = ("\\documentclass[12pt,border=2pt]{standalone}\n\\usepackage[utf8]{inputenc}\\usepackage[T1]{fontenc}"
                 "\\usepackage{lmodern}\\usepackage{amsmath,amssymb}\n\\begin{document}\n$\\displaystyle " + tex + "$\n\\end{document}\n")
        open(base + ".tex", "w", encoding="utf-8").write(fonte)
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", pasta, base + ".tex"],
                           capture_output=True, cwd=pasta)
        if r.returncode or not os.path.exists(base + ".pdf"):
            return None
        subprocess.run(["pdftocairo", "-svg", base + ".pdf", base + ".svg"], capture_output=True)
        subprocess.run(["pdftocairo", "-png", "-r", "400", "-singlefile", base + ".pdf", base], capture_output=True)
    info = subprocess.run(["pdfinfo", base + ".pdf"], capture_output=True, text=True).stdout
    m = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    if not m or not os.path.exists(base + ".png"):
        return None
    return base + ".png", base + ".svg", float(m.group(1)), float(m.group(2))

def equacao(latex="", num=None):
    m = re.search(r"\\qquad\s*\((?:\\text\{)?([A-Z]?\.?\d+)\}?\)\s*$", latex)
    if m:
        num, latex = m.group(1), latex[:m.start()].strip()
    p = d.add_paragraph(style="Normal")
    p.paragraph_format.tab_stops.add_tab_stop(Cm(8.0), WD_TAB_ALIGNMENT.CENTER)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT)
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.first_line_indent = Cm(0); p.paragraph_format.line_spacing = 1.0
    p.add_run("\t")
    img = _latex_eq(latex) if os.environ.get("EQ_MODO", "latex") == "latex" else None
    if img is not None:
        png, svg, w_pt, h_pt = img
        esc = min(1.0, 14.0 / (w_pt * 0.035278))          # cabe ao lado do número da equação
        run = p.add_run()
        shape = run.add_picture(png, width=Cm(w_pt * 0.035278 * esc), height=Cm(h_pt * 0.035278 * esc))
        _anexa_svg(shape, svg)
        subir = int(round((h_pt * esc / 2 - 3.5) * 2))       # meias-pontos: o número sobe até o meio da equação
        om = None
    else:
        om = _omml(latex)
    if img is not None:
        pass
    elif om is not None:
        p._p.append(om)
    else:
        p.add_run().add_picture(_imagem_eq(latex), height=Cm(1.0 if "frac" in latex or "sum" in latex else 0.6))
    if num:
        r = p.add_run(f"\t({num})"); r.font.name = TNR; r.font.size = Pt(12)
        if img is not None and subir > 0:
            pos = OxmlElement("w:position"); pos.set(qn("w:val"), str(subir)); r._r.get_or_add_rPr().append(pos)

def figura(n):
    p = d.add_paragraph(style="Normal"); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(2)
    shape = p.add_run().add_picture(FIGS[n], width=Cm(FIG_W[n]))
    svg = os.path.splitext(FIGS[n])[0] + ".svg"
    if os.path.exists(svg):
        _anexa_svg(shape, svg)

def _anexa_svg(shape, svg):
    """Liga o SVG à imagem (extensão asvg:svgBlip do Office): o Word e o LibreOffice
    usam o vetor, e o PNG continua como reserva."""
    from docx.opc.part import Part
    from docx.opc.packuri import PackURI
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    _anexa_svg.n = getattr(_anexa_svg, "n", 0) + 1
    parte = Part(PackURI(f"/word/media/figura_svg{_anexa_svg.n}.svg"), "image/svg+xml",
                 open(svg, "rb").read(), d.part.package)
    rid = d.part.relate_to(parte, RT.IMAGE)
    blip = shape._inline.xpath(".//a:blip")[0]
    ext_lst = OxmlElement("a:extLst")
    ext = OxmlElement("a:ext"); ext.set("uri", "{96DAC541-7B7A-43D3-8B79-37D633B846F1}")
    from lxml import etree
    svgblip = etree.SubElement(ext, "{http://schemas.microsoft.com/office/drawing/2016/SVG/main}svgBlip",
                               nsmap={"asvg": "http://schemas.microsoft.com/office/drawing/2016/SVG/main"})
    svgblip.set(qn("r:embed"), rid)
    ext_lst.append(ext); blip.append(ext_lst)

def nota_rodape(p, texto, nid):
    r = copy.deepcopy(ref_run)
    r.find(qn("w:footnoteReference")).set(qn("w:id"), str(nid))
    p._p.append(r)
    fpart = [pt for pt in d.part.package.parts if pt.partname.endswith("footnotes.xml")][0]
    xml = fpart.blob.decode("utf-8")
    modelo_fn = re.search(r'<w:footnote w:id="1">.*?</w:footnote>', xml, re.S).group(0)
    pPr = re.search(r"<w:pPr>.*?</w:pPr>", modelo_fn, re.S).group(0)
    rref = re.search(r"<w:r [^>]*>(?:(?!</w:r>).)*<w:footnoteRef/></w:r>", modelo_fn, re.S).group(0)
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    corpo = ""
    for tok in re.split(r"(\*[^*]+\*)", " " + texto):
        if not tok: continue
        it = tok.startswith("*")
        t = tok[1:-1] if it else tok
        corpo += (f'<w:r><w:rPr><w:rFonts w:ascii="{TNR}" w:hAnsi="{TNR}" w:cs="{TNR}"/>'
                  f'{"<w:i/>" if it else ""}</w:rPr><w:t xml:space="preserve">{esc(t)}</w:t></w:r>')
    novo = f'<w:footnote w:id="{nid}"><w:p>{pPr}{rref}{corpo}</w:p></w:footnote>'
    if nid == 1:
        xml = xml.replace(modelo_fn, novo)
    else:
        xml = xml.replace("</w:footnotes>", novo + "</w:footnotes>")
    fpart._blob = xml.encode("utf-8")

# ---------------------------------------------------------------- montagem
i, n = 0, len(lines)
estado = "inicio"
while i < n:
    ln = lines[i].rstrip()
    s = limpar(ln)
    if not s or ln.startswith("[^"):
        i += 1; continue
    if ln.startswith("# Artigo RTM") or re.match(r"^\w{3} \d+, \d{4} ·", ln):
        i += 1; continue
    if ln.startswith(">"):        # nota de trabalho -> estilo "Atenção" do modelo
        nota = limpar(ln.lstrip("> ")).replace("**Nota de trabalho (remover antes da submissão).**", "").strip()
        estado = "nota"; nota_texto = re.sub(r"\s*A formatação gráfica.*$", "", nota)
        i += 1; continue
    if ln.startswith("# ") and estado in ("inicio", "nota"):          # título PT
        t = limpar(ln[2:]); a, b = t.split(":", 1)
        p = par(style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, ls=1.0, after=12)
        runs(p, a + ":", size=14, bold_all=True); runs(p, b, size=12, bold_all=True)
        estado = "titulo"; i += 1; continue
    if ln.startswith("## ") and estado == "titulo":                    # título EN
        t = limpar(ln[3:]); a, b = t.split(":", 1)
        p = par(style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, ls=1.0, after=18)
        runs(p, a + ":", size=14, bold_all=True); runs(p, b, size=12, bold_all=True)
        estado = "autores"; i += 1; continue
    if estado == "autores" and not ln.startswith("##"):
        j = i; nomes = []
        while j < n and not lines[j].startswith("## RESUMO"):       # todos os autores, quantos houver
            if lines[j].strip() and not lines[j].startswith(">"): nomes.append(lines[j])
            j += 1
        for nome in nomes:
            mk = re.search(r"\[\^(\d+)\]", nome); k = int(mk.group(1)) if mk else None
            p = par(style="Normal", align=WD_ALIGN_PARAGRAPH.RIGHT, size=12, ls=1.0, after=0)
            runs(p, re.sub(r"\[\^\d+\]", "", limpar(nome)), size=12)
            if k: nota_rodape(p, notas[str(k)], k)
        while i < n and not lines[i].startswith("## RESUMO"): i += 1
        estado = "resumo"; continue
    if ln.startswith("## RESUMO") or ln.startswith("## ABSTRACT"):
        rot = "RESUMO" if "RESUMO" in ln else "ABSTRACT"
        j = i + 1
        while not lines[j].strip(): j += 1
        texto = limpar(lines[j]); j += 1
        while not lines[j].strip(): j += 1
        kw = limpar(lines[j])
        p = par(style="Normal", align=WD_ALIGN_PARAGRAPH.JUSTIFY, ls=1.0, before=12 if rot == "RESUMO" else 18, after=0)
        runs(p, rot, size=14, bold_all=True); nivel(p, 0); p.paragraph_format.keep_with_next = True
        p = par(style="Normal", align=WD_ALIGN_PARAGRAPH.JUSTIFY, ls=1.0, before=0, after=0)
        runs(p, texto, size=11)                 # resumo em 11 pt, espaço simples (modelo)
        pkw = par(kw, style="Normal", align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=11, ls=1.0, after=0)
        i = j + 1
        if rot == "ABSTRACT":
            # quebra de página no fim das keywords (sem parágrafo vazio, que gerava página em branco)
            pkw.add_run().add_break(WD_BREAK.PAGE)
            estado = "corpo"
        continue
    if ln.startswith("# REFERÊNCIAS"):
        p = d.add_paragraph(style="Título Centralizado Resumo"); runs(p, "REFERÊNCIAS"); nivel(p, 0)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT; p.paragraph_format.keep_with_next = True
        estado = "refs"; i += 1; continue
    if ln.startswith("# APÊNDICE"):                                   # apêndice: página nova, depois das referências
        pb = d.add_paragraph(style="Normal"); pb.paragraph_format.page_break_before = True
        pb.paragraph_format.space_after = Pt(0)
        p = d.add_paragraph(style="Título Centralizado Resumo"); runs(p, limpar(ln[2:])); nivel(p, 0)
        p.paragraph_format.keep_with_next = True
        estado = "corpo"; i += 1; continue
    if ln.startswith("# "):
        t = limpar(ln[2:]); t = re.sub(r"^(\d+) ", r"\1. ", t)
        titulo_secao(t); i += 1; continue
    if ln.startswith("## "):
        subtitulo(limpar(ln[3:])); i += 1; continue
    if ln.startswith("```latex"):
        i += 1; corpo = []
        while not lines[i].startswith("```"): corpo.append(lines[i]); i += 1
        equacao(" ".join(corpo).strip()); i += 1; continue
    m = re.match(r"\*\*(Figura|Quadro|Tabela) (\d+)\*\* – (.*)", ln)
    if m:
        tipo, num, tit = m.group(1), int(m.group(2)), limpar(m.group(3))
        legenda(f"**{tipo} {num}** – {tit}")
        j = i + 1
        while not lines[j].strip(): j += 1
        if tipo == "Figura":
            figura(num); j += 1
        else:
            bloco = []
            while lines[j].startswith("|"): bloco.append(lines[j]); j += 1
            tabela(bloco, tipo)
        while not lines[j].strip(): j += 1
        if lines[j].startswith("Fonte:"):
            fonte(limpar(lines[j])); j += 1
            k = j
            while k < n and not lines[k].strip(): k += 1
            if k < n and lines[k].startswith("Nota:"):          # nota da figura/tabela, logo abaixo da fonte
                fonte(limpar(lines[k])); j = k + 1
        i = j; continue
    if estado == "refs":
        if s.startswith("[Itens marcados"):
            par(s, style="Normal", size=10, ls=1.0, after=12, color=VERMELHO, italic=True)
        else:
            p = par(s, style="No Spacing", align=WD_ALIGN_PARAGRAPH.LEFT, size=12, ls=1.0, after=12)
            REFS.append(p)
        i += 1; continue
    # parágrafo comum
    if s.startswith("[") and s.endswith("]") and len(s) < 200:
        par(s, color=VERMELHO, italic=True)
    else:
        p = par(s); s_ = s
        k = i + 1
        while k < n and not lines[k].strip(): k += 1
        if k < n and lines[k].startswith("```latex") and len(s_) < 450:   # parágrafo curto que apresenta a equação fica com ela (longos podem se dividir)
            p.paragraph_format.keep_with_next = True
    i += 1

# ---------------------------------------------------------------- links das citações
import unicodedata
def _norm(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").upper()

alvo = {}                                   # (SOBRENOME, ano) -> nome do marcador
for k, p in enumerate(REFS):
    txt = p.text
    m_aut = re.match(r"\s*([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ\- ]+?)[.,;]", txt)
    m_ano = re.findall(r"\b(1[89]\d\d|20\d\d)\b", txt)
    sem_data = "[s. d.]" in txt
    if not m_aut and _norm(txt[:40]).startswith("INSTITUTO BRASILEIRO DE GEOGRAFIA"):
        m_aut = re.match(r"\s*(IBGE)", "IBGE")
    if not m_aut:
        continue
    nome = f"ref_{k + 1}"
    chave = (_norm(m_aut.group(1).split()[0]), "s.d." if sem_data and not m_ano else (m_ano[-1] if m_ano else ""))
    if "OPENSTREETMAP" in _norm(txt[:30]): chave = ("OPENSTREETMAP", chave[1])
    if "FORUM BRASILEIRO" in _norm(txt[:40]): chave = ("FORUM", chave[1])
    if "BANCO CENTRAL" in _norm(txt[:20]): chave = ("BANCO", chave[1])
    if "INSTITUTO BRASILEIRO DE GEOGRAFIA" in _norm(txt[:40]):
        _a = re.search(r"IBGE, (\d{4})\.", txt); chave = ("IBGE", _a.group(1) if _a else chave[1])
    alvo.setdefault(chave, nome)
    bs = OxmlElement("w:bookmarkStart"); bs.set(qn("w:id"), str(900 + k)); bs.set(qn("w:name"), nome)
    be = OxmlElement("w:bookmarkEnd"); be.set(qn("w:id"), str(900 + k))
    p._p.insert(1 if p._p.pPr is not None else 0, bs); p._p.append(be)

AUT = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ\-]+"
PAREN = re.compile(r"\((" + AUT + r")[^()]*?,\s*(\d{4}|\[s\. d\.\])[^()]*\)")       # (Autor, 2015) (Cohen; Felson, 1979)
NARR = re.compile("(" + AUT + r")((?:,\s" + AUT + r")*(?:\se\s" + AUT + r"|\set al\.)?)\s\((\d{4}|\[s\. d\.\])\)")  # Autor e Autor (2011)

def _chave(aut, ano, antes=""):
    a = _norm(aut)
    if a == "CONTRIBUTORS": a = "OPENSTREETMAP"
    if a == "BRASIL" and _norm(antes).rstrip().endswith("BANCO CENTRAL DO"): a = "BANCO"
    if a.startswith("FORUM"): a = "FORUM"
    if a.startswith("BANCO"): a = "BANCO"
    return (a, "s.d." if "s. d." in ano else ano)

def _link(run_el, ini, fim, nome):
    """Divide o run em três e põe o trecho [ini, fim) dentro de um hiperlink interno."""
    t = run_el.find(qn("w:t")); txt = t.text
    partes = [(txt[:ini], None), (txt[ini:fim], nome), (txt[fim:], None)]
    pai = run_el.getparent(); pos = pai.index(run_el)
    novos = []
    for texto, ancora in partes:
        if not texto: continue
        r = copy.deepcopy(run_el); r.find(qn("w:t")).text = texto
        r.find(qn("w:t")).set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        if ancora:
            h = OxmlElement("w:hyperlink"); h.set(qn("w:anchor"), ancora); h.append(r); novos.append(h)
        else:
            novos.append(r)
    pai.remove(run_el)
    for j, el in enumerate(novos): pai.insert(pos + j, el)

n_links = 0
refs_ids = {id(p._p) for p in REFS}
for p in d.paragraphs:
    if id(p._p) in refs_ids: continue
    for run_el in list(p._p.findall(qn("w:r"))):
        t = run_el.find(qn("w:t"))
        if t is None or not t.text or "(" not in t.text: continue
        achados = []
        for m in PAREN.finditer(t.text):
            achados.append((m.start(), m.end(), _chave(m.group(1), m.group(2))))
        for m in NARR.finditer(t.text):
            if not any(a <= m.start() < b for a, b, _ in achados):
                achados.append((m.start(), m.end(), _chave(m.group(1), m.group(3), t.text[max(0, m.start() - 25):m.start()])))
        achados = [(a, b, alvo[k]) for a, b, k in sorted(achados) if k in alvo]
        for a, b, nome in reversed(achados):       # de trás para frente: as posições não mudam
            _link(run_el, a, b, nome)
            run_el = None
            break                                  # um link por run de cada vez
        if achados:
            n_links += 1
# repete até não sobrar citação sem link nos runs criados
for _ in range(6):
    feitos = 0
    for p in d.paragraphs:
        if id(p._p) in refs_ids: continue
        for run_el in list(p._p.findall(qn("w:r"))):
            t = run_el.find(qn("w:t"))
            if t is None or not t.text or "(" not in t.text: continue
            ach = [(m.start(), m.end(), _chave(m.group(1), m.group(2))) for m in PAREN.finditer(t.text)]
            ach += [(m.start(), m.end(), _chave(m.group(1), m.group(3), t.text[max(0, m.start() - 25):m.start()]))
                    for m in NARR.finditer(t.text)
                    if not any(a <= m.start() < b for a, b, _ in ach)]
            ach = [(a, b, alvo[k]) for a, b, k in sorted(ach) if k in alvo]
            if ach:
                a, b, nome = ach[-1]; _link(run_el, a, b, nome); feitos += 1
    n_links += feitos
    if not feitos: break
print(f"citações com link: {n_links}; referências com marcador: {len(alvo)}")

d.save(SAIDA)
print("ok", SAIDA)

# ---------------------------------------------------------------- PDF com marcadores e links (LibreOffice)
import shutil, subprocess
_so = shutil.which("soffice") or next((c for c in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                                                    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe")
                                       if os.path.exists(c)), None)
if _so:
    _filtro = ('pdf:writer_pdf_Export:{"ExportBookmarks":{"type":"boolean","value":"true"},'
               '"ExportBookmarksToPDFDestination":{"type":"boolean","value":"true"}}')
    subprocess.run([_so, "--headless", "--convert-to", _filtro, "--outdir", os.path.dirname(os.path.abspath(SAIDA)),
                    SAIDA], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("PDF gerado com marcadores (sumário lateral) e links nas citações e notas de rodapé")
else:
    print("LibreOffice não encontrado: abra o DOCX no Word > Salvar como PDF > Opções > "
          "'Criar indicadores usando: Títulos' (os links das citações já vão junto)")
