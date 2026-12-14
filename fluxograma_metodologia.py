# -*- coding: utf-8 -*-
"""
Figura 1 do artigo: fluxograma das etapas do estudo.
Saída: Figura1_Fluxograma.png e Figura1_Fluxograma.svg (na mesma pasta deste script).
Uso:   python fluxograma_metodologia.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

AQUI = os.path.dirname(os.path.abspath(__file__))
instaladas = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ["Times New Roman", "Liberation Serif", "DejaVu Serif"]
                               if f in instaladas] or ["serif"]
plt.rcParams["svg.fonttype"] = "path"          # texto vira curvas no SVG: idêntico no Word e no PDF

REAL = ("#E3F0DC", "#3B6D11")       # preenchimento, borda
SIMU = ("#FBE3D0", "#A8521B")
METO = ("#F1EFE8", "#5F5E5A")

# (título, linhas, cor, seção)
ETAPAS = [
    ("1. Dados reais",
     ["Fatores de risco: OpenStreetMap, Receita Federal (CNPJ) e Banco Central",
      "Limites dos bairros: IBGE  •  Total de furtos: SEGUP (18.291 em 2026)"], REAL, "3.3–3.4"),
    ("2. Tratamento dos dados",
     ["Limpeza e agrupamento dos fatores; polos de bares",
      "Grade de 50 m (38.687 células) e exposição de cada célula aos fatores (Eq. 1)"], METO, "3.4–3.5"),
    ("3. Simulação dos furtos",
     ["Efeitos conhecidos para cinco fatores e nenhum efeito para três",
      "Trecho mal iluminado simulado; volume calibrado pelo total real (Eq. 7)"], SIMU, "3.6"),
    ("4. Modelagem",
     ["Raio de influência de cada fator (50 a 300 m) escolhido pelo AIC (Eq. A.1)",
      "Regressão de Poisson com controle por bairro (Eq. 2 e A.2)",
      "Seleção por LASSO com validação cruzada espacial (Eq. A.3); reajuste e teste de Wald"], METO, "3.5"),
    ("5. Terreno de risco",
     ["Risco relativo de cada fator (RRV) e risco composto de cada célula (RRS) (Eq. 3–4)"], METO, "4.2–4.3"),
    ("6. Validação",
     ["Captura e PAI dos 10% de células de maior risco (Eq. 5)",
      "Comparação com o mapa de calor (Eq. A.4) e teste de Monte Carlo (Eq. A.5)"], METO, "4.4"),
    ("7. Recuperação dos efeitos",
     ["Comparação entre os efeitos estimados e os simulados"], SIMU, "4.6"),
]

W, H = 16 / 2.54, 15.35 / 2.54          # compacta: cabe na mesma página do texto da 3.1
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(-1.8, 100.3); ax.axis("off")

x0, x1 = 11, 84                    # caixa principal
alt = {1: 8.0, 2: 11.4, 3: 14.4}             # altura conforme o número de linhas
y = 99
caixas = []
for tit, linhas, (fc, ec), sec in ETAPAS:
    h = alt[len(linhas)]
    ax.add_patch(FancyBboxPatch((x0, y - h), x1 - x0, h, boxstyle="round,pad=0,rounding_size=1.2",
                                fc=fc, ec=ec, lw=1.1))
    ax.text(x0 + 2, y - 1.3, tit, fontsize=9.6, fontweight="bold", va="top", color="#2C2C2A")
    for j, l in enumerate(linhas):
        ax.text(x0 + 2, y - 5.1 - 3.0 * j, l, fontsize=8.2, va="top", color="#2C2C2A", wrap=True)
    ax.text(x0 - 1.5, y - h / 2, f"Seção\n{sec}", fontsize=7.8, ha="right", va="center", color="#5F5E5A")
    caixas.append((y, y - h))
    y -= h + 2.6

def seta(xa, ya, xb, yb, **kw):
    ax.add_patch(FancyArrowPatch((xa, ya), (xb, yb), arrowstyle="-|>", mutation_scale=11,
                                 lw=1.1, color="#444441", **kw))

xm = (x0 + x1) / 2
for (t1, b1), (t2, b2) in zip(caixas, caixas[1:]):
    seta(xm, b1, xm, t2)

# ramo lateral: concentração nos corredores, a partir do tratamento
t2, b2 = caixas[1]
ax.add_patch(FancyBboxPatch((x1 + 3, b2 + 1), 12.5, t2 - b2 - 2, boxstyle="round,pad=0,rounding_size=1.4",
                            fc=REAL[0], ec=REAL[1], lw=0.9, ls="--"))
ax.text(x1 + 9.25, (t2 + b2) / 2, "Fatores nos\ncorredores\n(Eq. 6;\nseção 4.1)",
        fontsize=7.0, ha="center", va="center", color="#2C2C2A")
seta(x1, (t2 + b2) / 2, x1 + 3, (t2 + b2) / 2)

# laço das 100 repetições: da etapa 7 de volta à etapa 3
t3, b3 = caixas[2]; t7, b7 = caixas[6]
xr = x1 + 9.25
ya, yb = (t7 + b7) / 2, (t3 + b3) / 2
ax.plot([x1, xr, xr], [ya, ya, yb], color="#A8521B", lw=1.2)
ax.add_patch(FancyArrowPatch((xr, yb), (x1, yb), arrowstyle="-|>", mutation_scale=11,
                             lw=1.2, color="#A8521B"))
ax.text(xr + 1.2, (ya + yb) / 2, "100 repetições\ncom sementes\ndiferentes", fontsize=7.8, rotation=90,
        ha="left", va="center", color="#A8521B")

# legenda
ly = 0.4
for i, ((fc, ec), rot) in enumerate([(REAL, "Dados reais"), (SIMU, "Etapas da simulação"),
                                     (METO, "Etapas do método RTM")]):
    lx = 14 + i * 25
    ax.add_patch(FancyBboxPatch((lx, ly - 1.0), 4, 2.0, boxstyle="round,pad=0,rounding_size=0.5",
                                fc=fc, ec=ec, lw=0.9))
    ax.text(lx + 5.5, ly, rot, fontsize=8.4, va="center", color="#2C2C2A")

for ext in ("png", "svg"):
    fig.savefig(os.path.join(AQUI, f"Figura1_Fluxograma.{ext}"), dpi=300)
print("ok Figura1_Fluxograma.png / .svg")
