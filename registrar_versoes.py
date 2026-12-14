#!/usr/bin/env python3
"""
ARTIGO: declaração de reprodutibilidade (versões do Python e das bibliotecas; semente 2026 em rtm_cpc1_simulacao.py).
Registra o ambiente usado para gerar os resultados (para a declaração de reprodutibilidade).

Uso (na pasta D:\\Artigo_pmpa\\RTM):   python registrar_versoes.py
Gera versoes_ambiente.txt com a versão do Python, do sistema e de cada biblioteca do projeto.
Rode de novo sempre que refizer a simulação que vai para o artigo.
"""
import sys, platform, datetime, importlib.metadata as md

PACOTES = ["numpy", "scipy", "statsmodels", "glum", "matplotlib", "shapely", "pyproj", "pyshp",
           "python-docx", "lxml", "pypandoc_binary", "geobr"]

linhas = [f"Gerado em: {datetime.datetime.now():%Y-%m-%d %H:%M}",
          f"Python: {sys.version.split()[0]}",
          f"Sistema: {platform.system()} {platform.release()}",
          "Semente da simulação (rtm_cpc1_simulacao.py): 2026", ""]
for p in PACOTES:
    try:
        linhas.append(f"{p}=={md.version(p)}")
    except md.PackageNotFoundError:
        linhas.append(f"# {p}: não instalado")
open("versoes_ambiente.txt", "w", encoding="utf-8").write("\n".join(linhas) + "\n")
print("\n".join(linhas))
print("\nSalvo em versoes_ambiente.txt")
