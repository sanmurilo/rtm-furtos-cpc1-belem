# -*- coding: utf-8 -*-
"""
ARTIGO: seção 4.6 e Tabela 2 (colunas 'RRV nas 100 repetições', 'No terreno (%)' e 'Cobertura do IC 95%'), além das capturas médias (RTM x mapa de calor) citadas nas seções 4.6 e 5.
Robustez da simulação: roda rtm_cpc1_simulacao.py com 100 sementes diferentes
(só o resumo, sem figuras) e resume quantas vezes cada fator entrou no terreno
de risco, o RRV estimado, a cobertura do IC 95% e as métricas de validação.

Uso:  python rtm_robustez_sementes.py [pasta_dados] [n_sementes] [processos]
Saída: saida_rtm/robustez_sementes.json e saida_rtm/robustez_sementes.csv
"""
import os, sys, json, subprocess, tempfile, csv
import numpy as np
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1] if len(sys.argv) > 1 else "dados"
NS = int(sys.argv[2]) if len(sys.argv) > 2 else 100
NP = int(sys.argv[3]) if len(sys.argv) > 3 else max(1, (os.cpu_count() or 2))
SEMENTES = list(range(1, NS + 1))
TMP = tempfile.mkdtemp(prefix="rtm_sementes_")


def roda(s):
    out = os.path.join(TMP, f"s{s}")
    env = dict(os.environ, RTM_SEMENTE=str(s), RTM_SEM_FIGURAS="1")
    subprocess.run([sys.executable, os.path.join(AQUI, "rtm_cpc1_simulacao.py"), D, out],
                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    r = json.load(open(os.path.join(out, "resumo.json"), encoding="utf-8"))
    print(f"semente {s}: terreno = {', '.join(r['no_terreno'])}", flush=True)
    return r


with ThreadPoolExecutor(NP) as ex:
    res = list(ex.map(roda, SEMENTES))

verdade = res[0]["efeito_simulado"]
fatores = sorted({t["fator"] for r in res for t in r["tabela"]} | set(res[0]["fora_do_terreno"])
                 | set(res[0]["no_terreno"]))
linhas = []
for f in fatores:
    terreno = sum(f in r["no_terreno"] for r in res)
    tabs = [t for r in res for t in r["tabela"] if t["fator"] == f]
    rrv = np.array([np.exp(t["beta"]) for t in tabs])
    l = {"fator": f, "efeito_real": f in verdade,
         "RRV_verdadeiro": verdade[f]["RRV"] if f in verdade else 1.0,
         "raio_verdadeiro_m": verdade[f]["raio_m"] if f in verdade else None,
         "pct_no_terreno": 100 * terreno / NS,
         "pct_mantido_lasso": 100 * sum(f in r["lasso_manteve"] for r in res) / NS}
    if len(tabs):
        b = np.array([t["beta"] for t in tabs]); se = np.array([t["ep"] for t in tabs])
        bv = np.log(l["RRV_verdadeiro"])
        raios = [t["raio_m"] for t in tabs]
        l.update({"RRV_mediana": float(np.median(rrv)),
                  "RRV_p05": float(np.percentile(rrv, 5)), "RRV_p95": float(np.percentile(rrv, 95)),
                  "pct_IC95_cobre_verdadeiro": 100 * float(np.mean((b - 1.96 * se <= bv) & (bv <= b + 1.96 * se))),
                  "pct_raio_correto": (100 * float(np.mean([x == l["raio_verdadeiro_m"] for x in raios]))
                                       if l["raio_verdadeiro_m"] else None),
                  "raio_mais_comum_m": int(max(set(raios), key=raios.count))})
    linhas.append(l)
linhas.sort(key=lambda l: (-l["RRV_verdadeiro"], -l["pct_no_terreno"]))

def resume(ch):
    v = np.array([r[ch] for r in res], float)
    return {"media": float(v.mean()), "p05": float(np.percentile(v, 5)), "p95": float(np.percentile(v, 95))}

saida = {"n_sementes": NS, "fatores": linhas,
         "captura_top10_rtm_%": resume("captura_top10_rtm_%"),
         "captura_top10_kde_%": resume("captura_top10_kde_%"),
         "captura_top10_rtm_mais_bairro_%": resume("captura_top10_rtm_mais_bairro_%"),
         "PAI_rtm": resume("PAI_rtm"),
         "pct_rtm_supera_kde": 100 * float(np.mean([r["captura_top10_rtm_%"] > r["captura_top10_kde_%"] for r in res])),
         "pct_monte_carlo_p_menor_0_05": 100 * float(np.mean([r["monte_carlo_p"] < 0.05 for r in res])),
         "pct_terreno_exato": 100 * float(np.mean([set(r["no_terreno"]) == set(verdade) for r in res]))}
os.makedirs("saida_rtm", exist_ok=True)
json.dump(saida, open("saida_rtm/robustez_sementes.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
with open("saida_rtm/robustez_sementes.csv", "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(linhas[0].keys()) + ["RRV_mediana", "RRV_p05", "RRV_p95",
                       "pct_IC95_cobre_verdadeiro", "pct_raio_correto", "raio_mais_comum_m"], delimiter=";")
    w.writeheader(); [w.writerow(l) for l in linhas]
print(json.dumps(saida, ensure_ascii=False, indent=1))
