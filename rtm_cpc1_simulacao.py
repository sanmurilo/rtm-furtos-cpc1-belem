#!/usr/bin/env python3
"""
Simulação de Risk Terrain Modeling (RTM) na área real do CPC I (Belém-PA)
=========================================================================
Usa o CONTORNO REAL dos 27 bairros do CPC I (shapefile da PMPA + bairros IBGE 2022),
mas os FATORES DE RISCO e os FURTOS são FICTÍCIOS. Serve para testar o método e
gerar figuras de demonstração.

Uso:
    python rtm_cpc1_simulacao.py [pasta_dados] [pasta_saida]
    (padrão: dados/  e  saida_rtm/)

A pasta de dados deve ter a mesma estrutura do script da Figura 2 (mapa):
    dados/cpc1/CPC1.shp   dados/bairros/PA_bairros_CD2022.shp
Se existir dados/osm/ (criado por baixar_paradas_osm.py), as PARADAS DE ÔNIBUS e as
VIAS PRINCIPAIS reais do OpenStreetMap substituem as fictícias automaticamente.

Para dados reais, substitua as funções simular_fatores() e simular_furtos() pela
leitura dos seus arquivos (pontos em SIRGAS 2000) — o resto do pipeline não muda.

Etapas e onde estão no artigo (Revista Tópicos; "Eq." = equação numerada; "Ap." = Apêndice A):
  1. Grade de 50 m dentro do CPC I, com o bairro de cada célula ........ seção 3.2 e 3.5 (Fig. 1, caixa 2)
  2. Fatores candidatos (8): 7 reais + iluminação simulada .............. seção 3.3, 3.4, Quadro 1, Fig. 3
  2b. Furtos simulados (mecanismo gerador) ............................. seção 3.6, Eq. 7, Tabela 2 (Fig. 1, caixa 3)
  3. Melhor raio por fator (50–300 m) por AIC ........................... seção 3.5, Eq. 1 e Ap. A.1 (Fig. 1, caixa 4)
  4. LASSO Poisson (bairro não penalizado), alpha por CV em blocos de 1 km  seção 3.5, Eq. 2 e Ap. A.3
  5. Reajuste Poisson -> RRV e IC 95% ................................... seção 4.2, Eq. 3, Tabela 1
  6. Terreno de risco (RRS) .............................................. seção 4.3, Eq. 4, Fig. 4
     Validação (captura, PAI) vs. mapa de calor e teste de Monte Carlo .. seção 4.4, Eq. 5, Ap. A.2, A.4, A.5, A.6, Fig. 5
     Corredores viários (quociente de localização) ..................... seção 4.1, Eq. 6, Fig. 3
Para as 100 repetições (seção 4.6, Tabela 2) veja rtm_robustez_sementes.py.
"""
import os, sys, json
import numpy as np
import shapefile
from shapely.geometry import shape, Point, LineString, box
from shapely.ops import unary_union, transform
from shapely import vectorized
from pyproj import Transformer
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter
import statsmodels.api as sm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["svg.fonttype"] = "path"   # texto do SVG vira curvas: renderização idêntica no Word e no PDF
from matplotlib.path import Path
from matplotlib.patches import PathPatch
from matplotlib.lines import Line2D

D = sys.argv[1] if len(sys.argv) > 1 else "dados"
OUT = sys.argv[2] if len(sys.argv) > 2 else "saida_rtm"
os.makedirs(OUT, exist_ok=True)
SEMENTE = int(os.environ.get("RTM_SEMENTE", "2026"))   # semente fixa = resultado reproduzível
rng = np.random.default_rng(SEMENTE)
CEL = 50.0
# usa só as fontes instaladas (evita a enxurrada de avisos 'findfont')
from matplotlib import font_manager as _fm
_inst = {_f.name for _f in _fm.fontManager.ttflist}
plt.rcParams['font.family'] = [_n for _n in ('Times New Roman', 'Liberation Serif', 'DejaVu Serif') if _n in _inst] or ['serif']
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

# --------------------------------------------------------------------------
# 1. Geometria real: CPC I e seus bairros, projetados para UTM 22S
#    ARTIGO: seção 3.2 (área de estudo: 27 bairros, 96,7 km² em UTM 22 Sul/SIRGAS 2000)
#            e seção 3.5 (grade de 50 m, N = 38.687 células; Fig. 1, caixa 2).
# --------------------------------------------------------------------------
to_utm = Transformer.from_crs("EPSG:4674", "EPSG:31982", always_xy=True).transform
cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(f"{D}/cpc1/CPC1.shp", "rb")).shapes()]
rb = shapefile.Reader(f"{D}/bairros/PA_bairros_CD2022.shp", encoding="utf-8")
bairros_ibge = [(r.record.as_dict()["NM_BAIRRO"], shape(r.shape.__geo_interface__))
                for r in rb.iterShapeRecords() if r.record.as_dict()["NM_MUN"] == "Belém"]
cpc_named = []
for g in cpc:
    nm, bg = max(bairros_ibge, key=lambda b: b[1].intersection(g).area)
    nm = "Terra Firme" if nm.startswith("Montese") else nm
    cpc_named.append((nm, transform(to_utm, g)))
area_poly = unary_union([g.buffer(1) for _, g in cpc_named]).buffer(-1)
NOMES = [n for n, _ in cpc_named]
print(f"{len(NOMES)} bairros; área = {area_poly.area/1e6:.1f} km²")

xmin, ymin, xmax, ymax = area_poly.bounds
xs = np.arange(xmin, xmax, CEL) + CEL / 2
ys = np.arange(ymin, ymax, CEL) + CEL / 2
GX, GY = np.meshgrid(xs, ys)
dentro = vectorized.contains(area_poly, GX, GY)
C = np.c_[GX[dentro], GY[dentro]]
N = len(C)
bairro_id = np.full(N, -1)
for i, (_, g) in enumerate(cpc_named):
    m = vectorized.contains(g, C[:, 0], C[:, 1]) & (bairro_id < 0)
    bairro_id[m] = i
sem = bairro_id < 0                                     # células na fresta entre polígonos
if sem.any():
    viz = cKDTree(C[~sem]).query(C[sem])[1]
    bairro_id[sem] = bairro_id[~sem][viz]
print(f"células de {CEL:.0f} m: {N}")

# --------------------------------------------------------------------------
# 2. Mundo SIMULADO: centralidade por bairro, corredores e fatores
#    ARTIGO: seção 3.3 e 3.4 (dados reais x simulados; Quadro 1). A centralidade c_b(i) é a
#    da Eq. 7 (3,0 em Campina a 0,35 em Curió-Utinga). Só o trecho mal iluminado é fator simulado
#    quando os arquivos reais de dados/osm/fatores/ existem; os demais são lidos adiante.
# --------------------------------------------------------------------------
CENTRAL = {"Campina": 3.0, "Reduto": 2.6, "Nazaré": 2.6, "Umarizal": 2.4, "Batista Campos": 2.2,
           "São Brás": 2.4, "Cidade Velha": 2.0, "Marco": 1.8, "Pedreira": 1.8, "Guamá": 1.7,
           "Jurunas": 1.6, "Cremação": 1.6, "Fátima": 1.5, "Sacramenta": 1.4, "Telégrafo": 1.3,
           "Condor": 1.3, "Canudos": 1.3, "Souza": 1.2, "Marambaia": 1.2, "Terra Firme": 1.2,
           "Barreiro": 1.0, "Miramar": 0.9, "Maracangalha": 0.9, "Castanheira": 1.0,
           "Universitário": 0.5, "Curió-Utinga": 0.35, "Val-de-Cães": 0.45}
cent = np.array([CENTRAL.get(n, 1.0) for n in NOMES])[bairro_id]

def amostra_celulas(n, peso):
    p = peso / peso.sum()
    idx = rng.choice(N, size=n, p=p)
    return C[idx] + rng.uniform(-CEL / 2, CEL / 2, (n, 2))

# corredores fictícios: linhas que cruzam a área, recortadas pelo polígono
corredores = []
for _ in range(9):
    a = np.array([rng.uniform(xmin, xmax), ymin if rng.random() < .5 else ymax])
    b = np.array([rng.uniform(xmin, xmax), ymax if a[1] == ymin else ymin])
    if rng.random() < 0.5:
        a = np.array([xmin, rng.uniform(ymin, ymax)]); b = np.array([xmax, rng.uniform(ymin, ymax)])
    seg = LineString([a, b]).intersection(area_poly)
    if not seg.is_empty:
        corredores += list(getattr(seg, "geoms", [seg]))

# ---- dados reais do OpenStreetMap (se existirem; gerados por baixar_paradas_osm.py) ----
OSM_DIR = os.path.join(D, "osm")
paradas_reais, usa_vias_osm = None, False
_csv = os.path.join(OSM_DIR, "paradas_onibus_osm.csv")
if os.path.exists(_csv):
    import csv
    with open(_csv, encoding="utf-8") as f:
        ll = [(float(r["lon"]), float(r["lat"])) for r in csv.DictReader(f)]
    if ll:
        paradas_reais = np.array([to_utm(lon, lat) for lon, lat in ll])
        print(f"paradas de ônibus REAIS (OSM): {len(paradas_reais)}")
_vias = os.path.join(OSM_DIR, "vias_principais_osm.geojson")
if os.path.exists(_vias):
    vias = []
    for ft in json.load(open(_vias, encoding="utf-8"))["features"]:
        seg = transform(to_utm, shape(ft["geometry"])).intersection(area_poly)
        if not seg.is_empty:
            vias += [g for g in getattr(seg, "geoms", [seg]) if g.geom_type == "LineString"]
    if vias:
        corredores, usa_vias_osm = vias, True
        print(f"vias principais REAIS (OSM): {len(vias)} trechos")

# corredores destacados na Figura 2 (mesmos nomes, mesma cor e mesma numeração)
CORREDORES_DESTAQUE = ["Avenida Almirante Barroso", "Avenida Pedro Miranda",
                       "Avenida José Bonifácio", "Avenida Senador Lemos"]
C_CORR = "#7A3E1D"
corr_destaque = []                     # [(número, nome curto, [linhas em UTM])]
if os.path.exists(_vias):
    from shapely.ops import linemerge
    _feats = json.load(open(_vias, encoding="utf-8"))["features"]
    for _k, _nm in enumerate(CORREDORES_DESTAQUE, 1):
        _ls = []
        for ft in _feats:
            if ft["properties"].get("nome") == _nm:
                seg = transform(to_utm, shape(ft["geometry"])).intersection(area_poly)
                _ls += [g for g in getattr(seg, "geoms", [seg]) if g.geom_type == "LineString"]
        if _ls:
            _m = linemerge(_ls)
            corr_destaque.append((_k, _nm.replace("Avenida", "Av."), list(getattr(_m, "geoms", [_m]))))

def desenha_corredores(ax, z=7):
    for k, nome, partes in corr_destaque:
        for p in partes:
            ax.plot(*p.xy, color="white", lw=3.2, alpha=0.45, solid_capstyle="round", solid_joinstyle="round", zorder=z)
            ax.plot(*p.xy, color=C_CORR, lw=1.9, alpha=0.55, solid_capstyle="round", solid_joinstyle="round", zorder=z + 0.1)
        maior = max(partes, key=lambda p: p.length)
        m = maior.interpolate(0.5, normalized=True)
        ax.text(m.x, m.y, str(k), fontsize=9, color="white", weight="bold", ha="center", va="center",
                zorder=z + 0.3, bbox=dict(boxstyle="circle,pad=0.2", fc=C_CORR, ec="white", lw=0.6))

def legenda_corredores():
    return [Line2D([], [], color=C_CORR, lw=1.9, alpha=0.55)], \
           ["Corredores viários: " + "; ".join(f"{k} {n}" for k, n, _ in corr_destaque)]

def ao_longo(espac, jit):
    pts = []
    for ln in corredores:
        for d in np.arange(rng.uniform(0, espac), ln.length, espac):
            p = ln.interpolate(d)
            pts.append((p.x + rng.normal(0, jit), p.y + rng.normal(0, jit)))
    return np.array(pts)

def simular_fatores():
    centros_bar = amostra_celulas(14, cent ** 3)
    bares = np.vstack([c + rng.normal(0, 180, (int(rng.integers(8, 20)), 2)) for c in centros_bar] +
                      [amostra_celulas(60, cent)])
    escuro_c = amostra_celulas(10, (1 / cent) ** 2)
    escuro = np.vstack([c + rng.normal(0, 200, (12, 2)) for c in escuro_c])
    return {
        "Parada de ônibus": paradas_reais if paradas_reais is not None else ao_longo(350, 20),
        "Bar": bares,
        "Farmácia": np.vstack([ao_longo(900, 30), amostra_celulas(30, cent)]),
        "Escola": amostra_celulas(70, np.clip(cent, 0.6, None)),
        "Agência bancária": amostra_celulas(30, cent ** 4),
        "Feira/mercado": amostra_celulas(9, cent ** 3),
        "Trecho mal iluminado": escuro,
        "Praça": amostra_celulas(25, np.ones(N)),
    }

fatores = simular_fatores()
# ---- fatores REAIS (gerados por baixar_fatores_osm.py ou por levantamento próprio) ----
ARQ_FATOR = {"Bar": ["bar_cnpj", "bar"], "Farmácia": ["farmacia"], "Escola": ["escola_inep", "escola"],
             "Agência bancária": ["agencia_bancaria_bcb", "agencia_bancaria"], "Feira/mercado": ["feira_mercado"],
             "Praça": ["praca"], "Trecho mal iluminado": ["trecho_mal_iluminado"]}
fatores_reais = ["Parada de ônibus"] if paradas_reais is not None else []
PESO = {}
FONTE_ARQ = {}     # de qual arquivo veio cada fator real (para o aviso das figuras)
POLOS = set()      # fatores já agregados em polos: medidos por proximidade ao polo, não por densidade
for _fator, _arqs in ARQ_FATOR.items():
    for _a in _arqs:
        _p = os.path.join(D, "osm", "fatores", f"{_a}.csv")
        if os.path.exists(_p):
            import csv
            with open(_p, encoding="utf-8") as f:
                _rows = list(csv.DictReader(f))
            ll = [(float(r["lon"]), float(r["lat"])) for r in _rows]
            if len(ll) >= 3:
                fatores[_fator] = np.array([to_utm(lon, lat) for lon, lat in ll])
                # pontos agrupados (coluna n): cada ponto vale n estabelecimentos na contagem de densidade
                PESO[_fator] = np.array([float(r.get("n") or 1) for r in _rows])
                if any(r.get("tag") == "polo_de_bares" for r in _rows):
                    POLOS.add(_fator)
                fatores_reais.append(_fator)
                FONTE_ARQ[_fator] = _a
                print(f"{_fator}: {len(ll)} pontos REAIS ({_a}.csv)")
                break
_dentro = {k: vectorized.contains(area_poly, v[:, 0], v[:, 1]) for k, v in fatores.items()}
fatores = {k: v[_dentro[k]] for k, v in fatores.items()}
PESO = {k: PESO.get(k, np.ones(len(_dentro[k])))[_dentro[k]] for k in fatores}
tree_c = cKDTree(C)
dist = {k: cKDTree(v).query(C)[0] for k, v in fatores.items()}
def contagem(pts, r, peso=None):
    viz = cKDTree(pts).query_ball_point(C, r)
    if peso is None:
        return np.array([len(x) for x in viz])
    return np.array([peso[x].sum() if x else 0.0 for x in viz])

# ===== ARTIGO: seção 3.6, Eq. 7 e Tabela 2 (colunas "Raio simulado" e "RRV simulado") =====
# y_i ~ Poisson(tau * lambda_i^sim);  ln lambda_i^sim = beta0^sim + theta*ln c_b(i) + sum_k beta_k^sim x_ik^sim + eps_i
#   theta = 0,55 ....... "0.55 * np.log(cent)" na linha de eta
#   eps_i ~ N(0; 0,25²)  "rng.normal(0, 0.25, N)" (o MESMO eps vale no treino e na validação)
#   beta_k^sim ......... EFEITO_SIMULADO (RRV = e^beta: 0,95 -> 2,59; 0,55 -> 1,73; 0,40 -> 1,49; 0,35 -> 1,42; 0,25 -> 1,28)
#   beta_k^sim = 0 ..... escola, agência bancária e praça (ficam fora de EFEITO_SIMULADO)
#   x_ik^sim ........... dist[fator] <= raio simulado (Eq. 1 aplicada ao mundo simulado)
#   beta0^sim .......... fixado por "lam *= FURTOS_ANO_CPC1 / lam.sum()" (total esperado do treino = 18.291)
#   tau ................ 1 no treino (y_tr) e 1/2 na validação (y_va = Poisson(0,5 * lam))
# modelo verdadeiro (desconhecido pelo analista): efeitos que a simulação "planta" nos furtos.
# Definidos na mesma escala dos dados levantados (bares em polos, farmácias agrupadas a 100 m...).
# Fatores fora desta lista (escola, agência, praça) NÃO têm efeito: servem para testar se o
# método descarta o que não importa.
EFEITO_SIMULADO = {                      # fator: (raio em m, coeficiente beta)
    "Parada de ônibus":     (100, 0.95),
    "Bar":                  (200, 0.55),     # até 200 m de um polo de bares
    "Trecho mal iluminado": (100, 0.40),
    "Feira/mercado":        (250, 0.35),
    "Farmácia":             (100, 0.25),
}
eta = -2.75 + 0.55 * np.log(cent) + rng.normal(0, 0.25, N)      # base + heterogeneidade não observada
for _f, (_r, _b) in EFEITO_SIMULADO.items():
    if _f == "Bar" and "Bar" not in POLOS:                       # bares soltos: densidade (3+ em 200 m)
        eta = eta + _b * (contagem(fatores["Bar"], _r, PESO["Bar"]) >= 3)
    else:
        eta = eta + _b * (dist[_f] <= _r)
lam = np.exp(eta)
# volume calibrado pelo painel da SEGUP: furtos registrados nos bairros do CPC I em 2026 (boletins)
FURTOS_ANO_CPC1 = 18291
lam *= FURTOS_ANO_CPC1 / lam.sum()
y_tr = rng.poisson(lam)          # 2025 (treino)
y_va = rng.poisson(lam * 0.5)    # 1º semestre de 2026 (validação)
print(f"furtos simulados: treino {y_tr.sum()}, validação {y_va.sum()}")

# --------------------------------------------------------------------------
# 3. Operacionalização: melhor raio por fator (AIC)
#    ARTIGO: seção 3.5, Eq. 1 (x_ik = 1[d_ik <= r_k]) e Ap. A.1 (AIC = 2q - 2 ln L).
#    Para cada fator, isolado, ajusta-se Poisson com intercepto + o fator + dummies de bairro no
#    período de TREINO, para r em {50, 100, ..., 300 m}; vale o raio de menor AIC.
#    (Fatores "Bar" soltos usam densidade: cnt >= corte; os polos de bares usam proximidade.)
# --------------------------------------------------------------------------
B = np.zeros((N, len(NOMES) - 1))                       # dummies de bairro (ref. = 1º)
for j in range(1, len(NOMES)):
    B[:, j - 1] = bairro_id == j
B = B[:, B.sum(0) > 0]
RAIOS = [50, 100, 150, 200, 250, 300]
DENS = {"Bar"} - POLOS
cands = []
for k, pts in fatores.items():
    best = None
    for r in RAIOS:
        if k in DENS:
            cnt = contagem(pts, r, PESO.get(k)); corte = max(2, int(np.median(cnt[cnt > 0])))
            x = (cnt >= corte).astype(float); rot = f"{corte} ou mais em {r} m"
        else:
            x = (dist[k] <= r).astype(float)
            rot = f"até {r} m de um polo (3+ bares)" if k in POLOS else f"até {r} m"
        if x.mean() in (0, 1):
            continue
        aic = sm.GLM(y_tr, sm.add_constant(np.c_[x, B]), family=sm.families.Poisson()).fit().aic
        if best is None or aic < best[0]:
            best = (aic, r, x, rot)
    cands.append({"fator": k, "x": best[2], "rot": best[3], "raio": best[1]})
X = np.column_stack([c["x"] for c in cands]); nomes = [c["fator"] for c in cands]
K = X.shape[1]

# --------------------------------------------------------------------------
# 4. LASSO Poisson — bairro e intercepto não penalizados; CV em blocos de ~1 km
#    ARTIGO: seção 3.5, Eq. 2 (modelo de Poisson com bairro) e Ap. A.2 (log-verossimilhança) e
#    A.3 (LASSO: -l/N + alpha * soma|beta_k|; P1 = 1 só nos fatores). Validação cruzada em 5 dobras
#    de blocos de 1 km (as dobras são espaciais); alpha pela regra de 1 erro-padrão.
# --------------------------------------------------------------------------
from glum import GeneralizedLinearRegressor
XB = np.c_[X, B]
P1 = np.r_[np.ones(K), np.zeros(B.shape[1])]           # só os fatores são penalizados
blk = (np.floor((C[:, 0] - xmin) / 1000) * 1000 + np.floor((C[:, 1] - ymin) / 1000)).astype(int)
ub = np.unique(blk); fold = rng.permutation(len(ub)) % 5
fold_c = fold[np.searchsorted(ub, blk)]
def dev(y, mu):
    return 2 * np.sum(np.where(y > 0, y * np.log(np.maximum(y, 1e-12) / mu), 0) - (y - mu))
def lasso(Xm, y, a):
    return GeneralizedLinearRegressor(family="poisson", alpha=a, l1_ratio=1.0, P1=P1,
                                      fit_intercept=True, max_iter=500).fit(Xm, y)
alphas = np.logspace(-5, -1.5, 15)
cvf = np.zeros((len(alphas), 5))                        # desvio por alpha e por dobra
for ia, a in enumerate(alphas):
    for f in range(5):
        tr, te = fold_c != f, fold_c == f
        cvf[ia, f] = dev(y_tr[te], lasso(XB[tr], y_tr[tr], a).predict(XB[te])) / te.sum()
cv = cvf.mean(1); i_min = int(np.argmin(cv))
# regra de 1 erro-padrão (pareada por dobra, porque as dobras espaciais diferem muito entre si):
# o modelo mais simples cuja perda extra em relação ao mínimo fica dentro de 1 EP
dif = cvf - cvf[i_min]
se_d = dif.std(1, ddof=1) / np.sqrt(5)
a_best = max(a for a, m, e in zip(alphas, dif.mean(1), se_d) if m <= e)
ml = lasso(XB, y_tr, a_best)
sel = [i for i in range(K) if abs(ml.coef_[i]) > 1e-6]

# --------------------------------------------------------------------------
# 5. Reajuste e RRV
#    ARTIGO: seção 4.2, Eq. 3 (RRV = e^beta; IC 95% = e^(beta ± 1,96 EP), erro-padrão de Wald
#    não robusto) e Tabela 1. Este é o 1º reajuste (todos os fatores mantidos pelo LASSO);
#    dele saem RRV, IC e p da Tabela 1 e a lista "sig" (p < 0,05) = conjunto S do artigo.
# --------------------------------------------------------------------------
Zs = sm.add_constant(np.c_[X[:, sel], B])
mf = sm.GLM(y_tr, Zs, family=sm.families.Poisson()).fit()
tabela = []
for j, i in enumerate(sel):
    b, se, p = mf.params[1 + j], mf.bse[1 + j], mf.pvalues[1 + j]
    tabela.append({"fator": nomes[i], "operacionalizacao": cands[i]["rot"], "raio_m": cands[i]["raio"],
                   "beta": float(b), "ep": float(se), "p_valor": float(p),
                   "RRV": round(float(np.exp(b)), 2),
                   "IC95": f"{np.exp(b-1.96*se):.2f}–{np.exp(b+1.96*se):.2f}".replace(".", ","),
                   "p": "< 0,001" if p < 0.001 else f"{p:.3f}".replace(".", ",")})
tabela.sort(key=lambda r: -r["RRV"])
# terreno de risco: só fatores significativos a 5% no reajuste (como no RTMDx)
sig = [i for j, i in enumerate(sel) if mf.pvalues[1 + j] < 0.05]
for r in tabela:
    r["entra_no_terreno"] = r["fator"] in [nomes[i] for i in sig]
descart = [nomes[i] for i in range(K) if i not in sig]

# --------------------------------------------------------------------------
# 6. Terreno de risco (só fatores ambientais) e validação
#    ARTIGO: seção 4.3 (Eq. 4, RRS; Fig. 4) e seção 4.4 (Eq. 5, captura e PAI; Fig. 5;
#    Ap. A.4 mapa de calor, A.5 Monte Carlo e A.6 escore "RTM + bairro").
#    O 2º reajuste, só com os fatores de S, dá os coeficientes de RRS e do escore.
# --------------------------------------------------------------------------
Zs = sm.add_constant(np.c_[X[:, sig], B])
mf = sm.GLM(y_tr, Zs, family=sm.families.Poisson()).fit()        # 2º reajuste (só o conjunto S)
beta_f = mf.params[1:1 + len(sig)]
rrs = np.exp(X[:, sig] @ beta_f)                       # Eq. 4: RRS_i = exp(soma_{k em S} beta_k x_ik)
pred = np.exp(Zs @ mf.params)                          # Ap. A.6: lambda_i = exp(b0 + soma beta_k x_ik + soma gamma_b z_ib)
ordem = np.argsort(-rrs)
cap_rtm = np.cumsum(y_va[ordem]) / y_va.sum()          # Eq. 5: C(a) = furtos de validação nas células T_a / total
raster = np.zeros(GX.shape); raster[dentro] = y_tr
kde = gaussian_filter(raster, 3)[dentro]               # Ap. A.4: núcleo gaussiano, h = 3 células = 150 m (sem o fator 1/(2*pi*h²*J): não muda a ordem)
cap_kde = np.cumsum(y_va[np.argsort(-kde)]) / y_va.sum()
cap_full = np.cumsum(y_va[np.argsort(-pred)]) / y_va.sum()
k10 = int(0.10 * N)                                     # a = 10% das células (Eq. 5); PAI = C(a)/a abaixo
t10_rtm, t10_kde, t10_full = cap_rtm[k10 - 1], cap_kde[k10 - 1], cap_full[k10 - 1]
# Monte Carlo (Ap. A.5): M = 999 sorteios; p = (1 + #{C_m >= C_obs}) / (M + 1). Nulo = furtos uniformes nas células.
top = np.zeros(N, bool); top[ordem[:k10]] = True
sims = np.array([top[rng.integers(0, N, y_va.sum())].mean() for _ in range(999)])
p_mc = (1 + (sims >= t10_rtm).sum()) / 1000
# ---------------------------------------------------------------- corredores: o que há dentro deles
# ARTIGO: seção 4.1 e Eq. 6, Q_k = (n_k^F / n_k) / (A^F / A): "concentracao" abaixo.
# Faixa de BUFFER_CORR m de cada lado dos 4 corredores da Figura 2. Compara a parcela de cada fator
# dentro da faixa com a parcela da ÁREA que a faixa ocupa (concentração = % do fator / % da área).
BUFFER_CORR = 100
corredores_resumo = {}
if corr_destaque:
    from shapely.ops import unary_union as _uu
    from shapely import vectorized as _vec
    faixa = _uu([p.buffer(BUFFER_CORR) for _, _, partes in corr_destaque for p in partes]).intersection(area_poly)
    pct_area = 100 * faixa.area / area_poly.area
    linhas_c = []
    for f, pts in fatores.items():
        peso = PESO.get(f, np.ones(len(pts)))
        dentro_f = _vec.contains(faixa, pts[:, 0], pts[:, 1])
        n_in, n_tot = float(peso[dentro_f].sum()), float(peso.sum())
        linhas_c.append({"fator": "Bar (em polos)" if f in POLOS else f, "real": f in fatores_reais,
                         "na_faixa": int(round(n_in)), "total": int(round(n_tot)),
                         "pct": round(100 * n_in / n_tot, 1) if n_tot else 0.0,
                         "concentracao": round((n_in / n_tot) / (pct_area / 100), 1) if n_tot else 0.0})
    _cel_in = _vec.contains(faixa, C[:, 0], C[:, 1])
    corredores_resumo = {"buffer_m": BUFFER_CORR, "area_km2": round(faixa.area / 1e6, 2),
                         "pct_area": round(pct_area, 1), "fatores": linhas_c,
                         "pct_celulas_top10_na_faixa": round(100 * (top & _cel_in).sum() / top.sum(), 1),
                         "pct_furtos_validacao_na_faixa": round(100 * y_va[_cel_in].sum() / y_va.sum(), 1)}
    print(f"\nCorredores (faixa de {BUFFER_CORR} m): {pct_area:.1f}% da área do CPC I")
    for l in linhas_c:
        print(f"  {l['fator']:22s} {l['na_faixa']:4d} de {l['total']:4d} ({l['pct']:5.1f}%)  concentração {l['concentracao']}x")

# resumo.json reúne os números citados no artigo (seções 4.1 a 4.4, Tabela 1 e resultado da repetição de referência)
resumo = {"bairros": len(NOMES), "area_km2": round(area_poly.area / 1e6, 1), "celulas": int(N),
          "furtos_treino": int(y_tr.sum()), "furtos_validacao": int(y_va.sum()),
          "corredores": corredores_resumo,
          "efeito_simulado": {f: {"raio_m": r, "RRV": round(float(np.exp(b)), 2)} for f, (r, b) in EFEITO_SIMULADO.items()},
          "lasso_manteve": [nomes[i] for i in sel], "no_terreno": [nomes[i] for i in sig], "fora_do_terreno": descart, "tabela": tabela,
          "captura_top10_rtm_%": round(100 * t10_rtm, 1), "PAI_rtm": round(t10_rtm / 0.1, 2),
          "captura_top10_kde_%": round(100 * t10_kde, 1),
          "captura_top10_rtm_mais_bairro_%": round(100 * t10_full, 1),
          "monte_carlo_p": p_mc, "monte_carlo_media_acaso_%": round(100 * sims.mean(), 1),
          "rrs_max": round(float(rrs.max()), 2)}
json.dump(resumo, open(f"{OUT}/resumo.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
if os.environ.get("RTM_SEM_FIGURAS"):      # usado por rtm_robustez_sementes.py: só o resumo
    sys.exit(0)

# --------------------------------------------------------------------------
# Dados do mapa interativo (lidos por gerar_mapa_web.py): grade, risco e camadas em lat/lon
# --------------------------------------------------------------------------
to_geo = Transformer.from_crs("EPSG:31982", "EPSG:4326", always_xy=True).transform
def _ll(x, y):
    lon, lat = to_geo(np.asarray(x), np.asarray(y))
    return np.round(lat, 6).tolist(), np.round(lon, 6).tolist()
def _linhas_ll(g):
    partes = getattr(g, "geoms", [g])
    out = []
    for p in partes:
        if p.geom_type == "Polygon":
            p = p.exterior
        la, lo = _ll(*np.asarray(p.coords).T)
        out.append([[a, b] for a, b in zip(la, lo)])
    return out
_ji = np.argwhere(dentro)                                # (linha, coluna) de cada célula, na ordem de C
_bits = np.zeros(N, int)
for _j, _i in enumerate(sig):
    _bits |= (X[:, _i] > 0).astype(int) << _j
_rank = np.empty(N, int); _rank[ordem] = np.arange(N)
_mapa = {
    "aviso": "Furtos simulados sobre fatores de risco reais (estudo de simulação).",
    "grade": {"x0": float(xs[0]), "y0": float(ys[0]), "cel": CEL, "nx": int(len(xs)), "ny": int(len(ys)),
              "epsg": 31982},
    "celulas": {"lin": _ji[:, 0].tolist(), "col": _ji[:, 1].tolist(),
                "rrs": np.round(rrs, 3).tolist(), "bits": _bits.tolist(),
                "bairro": bairro_id.tolist(), "pct": np.round(100 * _rank / N, 2).tolist()},
    "fatores_terreno": [{"nome": nomes[i], "op": cands[i]["rot"], "rrv": round(float(np.exp(b)), 2)}
                        for i, b in zip(sig, beta_f)],
    "bairros": [{"nome": n, "linhas": _linhas_ll(g.simplify(5))} for n, g in cpc_named],
    "corredores": [{"num": k, "nome": nm, "linhas": [l for g in gs for l in _linhas_ll(g)]}
                   for k, nm, gs in corr_destaque],
    "pontos": {},
    "top10_corte": round(float(np.sort(rrs)[::-1][k10 - 1]), 3),
}
for _k, _v in fatores.items():
    _la, _lo = _ll(_v[:, 0], _v[:, 1])
    _p = PESO.get(_k)
    _mapa["pontos"][_k] = {"lat": _la, "lon": _lo, "real": _k in fatores_reais,
                           "n": (np.asarray(_p).astype(int).tolist() if _k in POLOS else None)}
json.dump(_mapa, open(f"{OUT}/mapa_dados.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# --------------------------------------------------------------------------
# Figuras (sem título: o título vai no texto, padrão ABNT)
#   fig3_fatores_cpc1  = Figura 3 (seção 4.1) | fig4_terreno_risco_cpc1 = Figura 4 (seção 4.3)
#   fig5_validacao_cpc1 = Figura 5 (seção 4.4). A Figura 1 é fluxograma_metodologia.py e a 2, Figura2_Mapa_CPC_I_script.py.
# --------------------------------------------------------------------------
def _rotulo(f):
    return "polos de bares" if f in POLOS else f.lower()
_por_fonte = {}
for f in fatores_reais:
    a = FONTE_ARQ.get(f, "osm")
    fonte = ("Receita Federal/CNPJ" if a.endswith("_cnpj") else "Banco Central" if a.endswith("_bcb")
             else "INEP" if a.endswith("_inep") else "OpenStreetMap")
    _por_fonte.setdefault(fonte, []).append(_rotulo(f))
if usa_vias_osm and corr_destaque:
    _por_fonte.setdefault("OpenStreetMap", []).append("corredores viários")
_reais = [x for v in _por_fonte.values() for x in v]
_simul = [f.lower() for f in fatores if f not in fatores_reais]
if _reais:
    AVISO = ("Reais: limites dos bairros (IBGE); "
             + "; ".join(", ".join(v) + f" ({k})" for k, v in _por_fonte.items()) + ". "
             "Simulados: " + (", ".join(_simul) + " e " if _simul else "") + "todos os furtos.")
    import textwrap
    AVISO = "\n".join(textwrap.wrap(AVISO, 120))
else:
    AVISO = "Dados simulados: fatores de risco, corredores e furtos são fictícios; limites dos bairros são reais."
def salva(fig, nome, **kw):
    """Salva a figura em PNG (220 dpi) e em SVG (vetorial, usado no Word/PDF) e fecha."""
    for ext in ("png", "svg"):
        fig.savefig(f"{OUT}/{nome}.{ext}", dpi=220, **kw)
    plt.close(fig)
def contorno(ax, lw_b=0.35, lw_a=1.1):
    for _, g in cpc_named:
        for p in getattr(g, "geoms", [g]):
            ax.plot(*p.exterior.xy, color="#8C8C8C", lw=lw_b, zorder=4)
    for p in getattr(area_poly, "geoms", [area_poly]):
        ax.plot(*p.exterior.xy, color="#2F6B2F", lw=lw_a, zorder=5)
to_geo = Transformer.from_crs("EPSG:31982", "EPSG:4674", always_xy=True).transform

def _dms(v, lat):
    h = ("S" if v < 0 else "N") if lat else ("W" if v < 0 else "E")
    v = abs(v); d = int(v); m = round((v - d) * 60)
    if m == 60: d, m = d + 1, 0
    return f"{d}°{m:02d}'{h}"

def eixos(ax, margem=500):
    """Moldura com coordenadas geográficas (como na Figura 2), escala e norte fora do polígono."""
    X0, X1, Y0, Y1 = xmin - margem, xmax + margem, ymin - margem, ymax + margem
    ax.set_xlim(X0, X1); ax.set_ylim(Y0, Y1); ax.set_aspect("equal")
    lon_c, lat_c = to_geo((X0 + X1) / 2, (Y0 + Y1) / 2)
    lon0, lat0 = to_geo(X0, Y0); lon1, lat1 = to_geo(X1, Y1)
    passo = 2 / 60
    lons = [v for v in np.arange(np.ceil(lon0 / passo) * passo, lon1, passo)]
    lats = [v for v in np.arange(np.ceil(lat0 / passo) * passo, lat1, passo)]
    xt = [to_utm(v, lat_c)[0] for v in lons]; yt = [to_utm(lon_c, v)[1] for v in lats]
    tt = np.linspace(-3, 3, 50)
    for v in lons:                                  # meridianos e paralelos (linhas finas tracejadas)
        p = np.array([to_utm(v, lat_c + d) for d in tt]); ax.plot(p[:, 0], p[:, 1], color="#7F7F7F", lw=0.3,
                                                                    ls=(0, (2, 3)), alpha=0.7, zorder=1.5)
    for v in lats:
        p = np.array([to_utm(lon_c + d, v) for d in tt]); ax.plot(p[:, 0], p[:, 1], color="#7F7F7F", lw=0.3,
                                                                    ls=(0, (2, 3)), alpha=0.7, zorder=1.5)
    ax.set_xlim(X0, X1); ax.set_ylim(Y0, Y1)
    ax.set_xticks(xt); ax.set_xticklabels([_dms(v, False) for v in lons], fontsize=9)
    ax.set_yticks(yt); ax.set_yticklabels([_dms(v, True) for v in lats], fontsize=9, rotation=90, va="center")
    ax.tick_params(top=True, right=True, labeltop=True, labelright=True, length=2.5, width=0.5, direction="in", pad=2)
    for lbl in ax.get_yticklabels(): lbl.set_rotation(90)
    for sp in ax.spines.values(): sp.set_visible(True); sp.set_linewidth(0.8)
    # escala de 2 km e seta de norte num canto da moldura que não toque o polígono
    from shapely.geometry import box
    cantos = [(X0 + 350, Y1 - 900), (X1 - 3200, Y0 + 350), (X0 + 350, Y0 + 350), (X1 - 3200, Y1 - 900)]
    for cx, cy in cantos:
        if not box(cx - 100, cy - 150, cx + 3100, cy + 950).intersects(area_poly):
            break
    ax.plot([cx, cx + 1000], [cy, cy], color="black", lw=2.2, solid_capstyle="butt", zorder=9)
    ax.plot([cx + 1000, cx + 2000], [cy, cy], color="white", lw=2.2, solid_capstyle="butt", zorder=9)
    ax.plot([cx, cx + 2000], [cy, cy], color="black", lw=0.4, zorder=9.1)
    for k, t in ((0, "0"), (1000, "1"), (2000, "2 km")):
        ax.text(cx + k, cy + 120, t, ha="center", va="bottom", fontsize=9, zorder=9)
    ax.annotate("N", xy=(cx + 3050, cy + 750), xytext=(cx + 3050, cy + 30), ha="center", va="bottom",
                fontsize=10, weight="bold", zorder=9,
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.0))

# Figura 3 do artigo: fatores de risco e corredores
fig, ax = plt.subplots(figsize=(6.3, 6.0))
for _, g in cpc_named:
    for p in getattr(g, "geoms", [g]):
        ax.fill(*p.exterior.xy, color="#EEF6EA", zorder=1)
MOSTRAR_VIAS = False      # vias principais em cinza no fundo da Figura 3 (desligado: só os corredores da Fig. 2)
if MOSTRAR_VIAS:
    for ln in corredores:
        ax.plot(*ln.xy, color="#C9C6BD", lw=3, solid_capstyle="round", zorder=2)
contorno(ax)
MK = {"Parada de ônibus": ("s", "#185FA5", 9), "Bar": ("o", "#D85A30", 6), "Farmácia": ("P", "#1D9E75", 10),
      "Escola": ("^", "#7F77DD", 10), "Agência bancária": ("D", "#444441", 9), "Feira/mercado": ("*", "#BA7517", 40),
      "Trecho mal iluminado": ("x", "#2C2C2A", 10), "Praça": ("v", "#639922", 10)}
for k, pts in fatores.items():
    m, c, s = MK[k]
    ax.scatter(pts[:, 0], pts[:, 1], marker=m, c=c, s=s * 1.25 * (2.2 if k in POLOS else 1), lw=1.0 if m == "x" else 0,
               label="Polo de bares\n(3 ou mais bares em 200 m)" if k in POLOS else k, zorder=6)
desenha_corredores(ax, z=6.5)
_hc, _lc = legenda_corredores() if corr_destaque else ([], [])
ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=11, markerscale=1.3,
          handles=ax.get_legend_handles_labels()[0] + ([Line2D([], [], color="#C9C6BD", lw=3)] if MOSTRAR_VIAS else []) + _hc,
          labels=ax.get_legend_handles_labels()[1]
          + (["Via principal (OSM)" if usa_vias_osm else "Corredor viário (fictício)"] if MOSTRAR_VIAS else [])
          + [l.replace(": ", ":\n").replace("; ", "\n") for l in _lc])
eixos(ax)   # origem dos dados: "Nota:" abaixo da Fonte, no texto do artigo
salva(fig, "fig3_fatores_cpc1", bbox_inches="tight")

# Figura 4 do artigo: terreno de risco RRS (Eq. 4) e 10% das células de maior risco
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch
fig, ax = plt.subplots(figsize=(6.3, 6.0))
R = np.full(GX.shape, np.nan); R[dentro] = rrs
R[R <= 1.0 + 1e-9] = np.nan                      # risco de base: sem fator de exposição
for _, g in cpc_named:
    for p in getattr(g, "geoms", [g]):
        ax.fill(*p.exterior.xy, color="#ECE9DF", zorder=1)
_cm = LinearSegmentedColormap.from_list("rtm", plt.cm.YlOrRd(np.linspace(0.14, 1, 256)))
im = ax.imshow(R, origin="lower", extent=[xs[0] - CEL/2, xs[-1] + CEL/2, ys[0] - CEL/2, ys[-1] + CEL/2],
               cmap=_cm, vmin=1, zorder=2, interpolation="nearest")
contorno(ax)
T = np.zeros(GX.shape); T[dentro] = top
ax.contour(xs, ys, T, levels=[0.5], colors="#185FA5", linewidths=0.9, zorder=6)
desenha_corredores(ax, z=7)
cb = fig.colorbar(im, ax=ax, shrink=0.7, pad=0.07)
cb.set_label("Risco relativo composto (vezes o risco de base)", fontsize=11); cb.ax.tick_params(labelsize=10)
_hc, _lc = legenda_corredores() if corr_destaque else ([], [])
ax.legend(handles=[Line2D([], [], color="#185FA5", lw=1.4), Patch(fc="#ECE9DF", ec="#8C8C8C", lw=0.5)] + _hc,
          labels=["10% das células de maior risco", "Células sem fator de risco\n(escore = 1)"] + [l.replace(": ", ":\n").replace("; ", "\n") for l in _lc],
          loc="upper center", bbox_to_anchor=(0.5, -0.045), ncol=3, fontsize=9.5, frameon=False,
          columnspacing=1.6, handlelength=2.2)
eixos(ax)   # origem dos dados: "Nota:" abaixo da Fonte, no texto do artigo
salva(fig, "fig4_terreno_risco_cpc1", bbox_inches="tight")

# Figura 5 do artigo: curva de captura C(a) (Eq. 5) das três ordenações: RTM, RTM + bairro (A.6) e mapa de calor (A.4)
area = np.arange(1, N + 1) / N * 100
import matplotlib.patheffects as pe
H = [pe.withStroke(linewidth=3, foreground="white")]
CURVAS = [  # (rótulo da legenda, curva, valor aos 10%, cor, estilo, espessura)
    ("RTM + bairro (fatores do ambiente e histórico do bairro)", cap_full, t10_full, "#C0392B", (0, (5, 2)), 2.0),
    ("RTM (só fatores do ambiente)", cap_rtm, t10_rtm, "#1F4E8C", "-", 2.4),
    ("Mapa de calor (furtos do período anterior)", cap_kde, t10_kde, "#3B8E2E", (0, (6, 2, 1.5, 2)), 2.0),
]
fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.2, 4.5), gridspec_kw={"width_ratios": [1.15, 1]})
for a in (ax, bx):
    a.plot(area, area, color="#444441", lw=1, ls=":", label="Acaso (células escolhidas ao acaso)")
    for rot, cur, _, cor, ls, lw in CURVAS:
        a.plot(area, cur * 100, color=cor, lw=lw, ls=ls, label=rot)
    a.axvline(10, color="#9C9A92", lw=0.9, ls="-", zorder=0)
    a.grid(color="#ECEAE3", lw=0.6); a.set_axisbelow(True); a.tick_params(labelsize=10)
ax.set_xlim(0, 100); ax.set_ylim(0, 100)
ax.set_xlabel("% da área do CPC I\n(células ordenadas do maior para o menor risco)", fontsize=10)
ax.set_ylabel("% dos furtos de validação captados", fontsize=10)
ax.add_patch(plt.Rectangle((0, 0), 20, 45, fill=False, ec="#444441", lw=0.8, ls="--"))
ax.text(21, 3, "detalhe em (b)", fontsize=9, color="#444441")
ax.set_title("(a) Curva completa", fontsize=11, loc="left")
bx.set_xlim(0, 20); bx.set_ylim(0, 45)
bx.set_xlabel("% da área do CPC I", fontsize=10)
bx.set_title("(b) Detalhe dos primeiros 20% da área", fontsize=11, loc="left")
ys = sorted([(v * 100, cor) for _, _, v, cor, _, _ in CURVAS] + [(10.0, "#444441")], reverse=True)
pos = []
for y, _ in ys:                                   # rótulos sem sobreposição
    p = y if not pos else min(y, pos[-1] - 3.2)
    pos.append(p)
for (y, cor), p in zip(ys, pos):
    bx.scatter([10], [y], color=cor, s=22, zorder=5, edgecolor="white", lw=0.6)
    bx.annotate(f"{y:.0f}%", (10, y), (11.2, p), fontsize=10.5, color=cor, fontweight="bold",
                va="center", path_effects=H, arrowprops=dict(arrowstyle="-", color=cor, lw=0.6))
fig.legend(*ax.get_legend_handles_labels(), loc="lower center", ncol=1, fontsize=10, frameon=False,
           bbox_to_anchor=(0.5, 0.005), handlelength=3.2)
fig.tight_layout(rect=[0, 0.19, 1, 1]); salva(fig, "fig5_validacao_cpc1")

print(json.dumps(resumo, ensure_ascii=False, indent=1))
