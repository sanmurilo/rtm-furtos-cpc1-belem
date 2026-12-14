#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (farmácia, escola, feira/mercado e praça, do OpenStreetMap).
Baixa do OpenStreetMap os FATORES DE RISCO da área do CPC I e salva um CSV por fator.

Uso (na pasta D:\\Artigo_pmpa\\RTM):
    python baixar_fatores_osm.py

Gera em dados/osm/fatores/:
    bar.csv  farmacia.csv  escola.csv  agencia_bancaria.csv  feira_mercado.csv  praca.csv
    poste_iluminacao.csv   (postes mapeados no OSM — em Belém costuma ser muito incompleto)
    resumo_fatores.txt     (quantos pontos de cada fator e data do download)
Cada CSV tem: osm_id, tipo (node/way), lat, lon, nome, tag

Escolas: se o pacote geobr estiver instalado (pip install geobr), o script também baixa as
escolas georreferenciadas pelo INEP e salva escola_inep.csv (fonte oficial, preferível ao OSM).

O rtm_cpc1_simulacao.py usa automaticamente qualquer um desses arquivos que existir no lugar
do fator simulado. Para trechos mal iluminados, crie dados/osm/fatores/trecho_mal_iluminado.csv
(colunas lat, lon) a partir do cadastro de iluminação ou do levantamento de campo.
"""
import os, sys, csv, json, time, datetime
import urllib.request, urllib.parse, urllib.error
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union

D = next((a for a in sys.argv[1:] if not a.startswith("--") and os.path.isdir(a)), "dados")
OUT = os.path.join(D, "osm", "fatores")
os.makedirs(OUT, exist_ok=True)
SERVIDORES = ["https://overpass-api.de/api/interpreter",
              "https://overpass.private.coffee/api/interpreter",
              "https://overpass.kumi.systems/api/interpreter"]
ESPERAS = [15, 30, 60, 90]          # segundos entre tentativas (o servidor público fica sobrecarregado)

# arquivo -> filtros Overpass (cada filtro vale para node, way e relation)
FATORES = {
    "bar":              ['["amenity"~"^(bar|pub|biergarten|nightclub)$"]'],
    "farmacia":         ['["amenity"="pharmacy"]', '["healthcare"="pharmacy"]'],
    "escola":           ['["amenity"="school"]'],
    "agencia_bancaria": ['["amenity"="bank"]'],
    "feira_mercado":    ['["amenity"="marketplace"]',
                         '["name"~"^(feira|mercado (municipal|p[uú]blico|d[aeo]s? |de )|complexo d)",i]'],
    "praca":            ['["leisure"="park"]', '["place"="square"]'],
    "poste_iluminacao": ['["highway"="street_lamp"]'],
}

cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(os.path.join(D, "cpc1", "CPC1.shp"), "rb")).shapes()]
area = unary_union([g.buffer(1e-5) for g in cpc]).buffer(-1e-5)
W, S, E, N = area.bounds
M = 0.005
BBOX = f"{S - M},{W - M},{N + M},{E + M}"

def overpass(query, nome):
    """Tenta os servidores em rodízio, esperando cada vez mais. Devolve None se todos falharem."""
    dados = urllib.parse.urlencode({"data": query}).encode()
    for rodada, espera in enumerate([0] + ESPERAS):
        if espera:
            print(f"    aguardando {espera} s antes de tentar de novo ...")
            time.sleep(espera)
        for url in SERVIDORES:
            try:
                print(f"  {nome}: consultando {url.split('/')[2]} (rodada {rodada + 1}) ...")
                req = urllib.request.Request(url, data=dados, headers={"User-Agent": "artigo-rtm-cpc1/1.0"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    texto = r.read().decode("utf-8")
                return json.loads(texto)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError, OSError) as e:
                print(f"    falhou ({str(e)[:90]})")
    return None

def extrair(resposta):
    """Converte a resposta do Overpass em pontos dentro do CPC I (ways/relations pelo centro)."""
    pts, vistos = [], set()
    for el in resposta.get("elements", []):
        chave = (el.get("type"), el.get("id"))
        if chave in vistos:
            continue
        vistos.add(chave)
        if "lat" in el:
            lat, lon = el["lat"], el["lon"]
        elif "center" in el:
            lat, lon = el["center"]["lat"], el["center"]["lon"]
        else:
            continue
        if not area.contains(Point(lon, lat)):
            continue
        t = el.get("tags", {})
        tag = next((f"{k}={t[k]}" for k in ("amenity", "healthcare", "leisure", "place", "highway") if k in t), "")
        pts.append({"osm_id": el["id"], "tipo": el["type"], "lat": lat, "lon": lon,
                    "nome": t.get("name", ""), "tag": tag})
    return pts

def salvar(nome, pts):
    velho = os.path.join(OUT, "bruto", f"{nome}.csv")     # download novo: a cópia antiga da limpeza sai
    if os.path.exists(velho):
        os.remove(velho)
    with open(os.path.join(OUT, f"{nome}.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["osm_id", "tipo", "lat", "lon", "nome", "tag"])
        w.writeheader(); w.writerows(pts)

if __name__ == "__main__":
    print(f"Área do CPC I: lon {W:.4f} a {E:.4f}, lat {S:.4f} a {N:.4f}")
    # uso: python baixar_fatores_osm.py [dados] [--refazer] [fator1 fator2 ...]
    pedidos = [a for a in sys.argv[1:] if a in FATORES]
    refazer = "--refazer" in sys.argv
    resumo, faltaram = {}, []
    for nome, filtros in FATORES.items():
        if pedidos and nome not in pedidos:
            continue
        arq = os.path.join(OUT, f"{nome}.csv")
        if os.path.exists(arq) and not refazer and not pedidos:
            with open(arq, encoding="utf-8") as f:
                n = sum(1 for _ in f) - 1
            print(f"  {nome}: já baixado ({n} pontos), pulando. Use --refazer para baixar de novo.")
            resumo[nome] = n
            continue
        partes = "".join(f"nwr{f}({BBOX});" for f in filtros)
        q = f"[out:json][timeout:120];({partes});out center tags;"
        res = overpass(q, nome)
        if res is None:
            print(f"  !! {nome}: servidores indisponíveis agora. Rode de novo mais tarde; o que já baixou fica salvo.")
            faltaram.append(nome)
            continue
        pts = extrair(res)
        salvar(nome, pts)
        resumo[nome] = len(pts)
        print(f"  -> {nome}: {len(pts)} pontos dentro do CPC I")
        time.sleep(5)                                     # gentileza com o servidor público

    # escolas do INEP (opcional, via geobr)
    try:
        import geobr
        esc, ano_ok = None, None
        for ano in (2023, 2022, 2021, 2020):           # tenta o ano mais recente disponível no geobr
            try:
                print(f"  escolas INEP: baixando via geobr (ano {ano}) ...")
                esc = geobr.read_schools(year=ano)
                ano_ok = ano
                break
            except Exception as e:
                print(f"    ano {ano} indisponível ({str(e)[:80]})")
        if esc is None:
            raise RuntimeError("nenhum ano disponível no geobr")
        col = lambda *nomes: next((c for c in nomes if c in esc.columns), None)
        c_uf, c_mun = col("abbrev_state", "uf", "sigla_uf"), col("name_muni", "name_municipality", "municipio")
        if c_uf:
            esc = esc[esc[c_uf] == "PA"]
        if c_mun:
            esc = esc[esc[c_mun].astype(str).str.lower().str.contains("belém|belem", regex=True)]
        esc = esc[esc.geometry.notna() & ~esc.geometry.is_empty]
        if esc.crs is not None:
            esc = esc.to_crs(4674)
        c_cod, c_nome = col("code_school", "co_entidade", "code"), col("name_school", "no_entidade", "name")
        linhas = []
        for _, r in esc.iterrows():
            g = r.geometry
            if g.geom_type != "Point":
                g = g.representative_point()
            if area.contains(g):
                linhas.append({"osm_id": r[c_cod] if c_cod else "", "tipo": f"inep{ano_ok}", "lat": g.y, "lon": g.x,
                               "nome": r[c_nome] if c_nome else "", "tag": "INEP"})
        salvar("escola_inep", linhas)
        resumo["escola_inep"] = len(linhas)
        print(f"  -> escola_inep: {len(linhas)} escolas dentro do CPC I (Censo Escolar {ano_ok})")
    except ImportError:
        print("  (geobr não instalado: escolas só do OSM. Para as do INEP: pip install geobr)")
    except Exception as e:
        print(f"  (não foi possível baixar escolas do INEP: {e})")

    hoje = datetime.date.today().strftime("%d/%m/%Y")
    with open(os.path.join(OUT, "resumo_fatores.txt"), "w", encoding="utf-8") as f:
        f.write(f"Fatores de risco extraídos do OpenStreetMap (Overpass API) em {hoje}, área do CPC I.\n")
        for k, v in resumo.items():
            f.write(f"  {k}: {v}\n")
        f.write("Citação: OPENSTREETMAP CONTRIBUTORS. OpenStreetMap. Disponível em: https://www.openstreetmap.org. "
                f"Acesso em: {hoje}.\nAtenção: o OSM pode estar incompleto. Compare com as fontes oficiais.\n")
    print(f"Pronto. Arquivos em {OUT}")
    if faltaram:
        print("Faltaram:", ", ".join(faltaram), "-> rode de novo: python baixar_fatores_osm.py (pula o que já existe)")
