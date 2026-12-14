#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (parada de ônibus) e Figura 2 / seção 4.1 (vias dos quatro corredores viários, Eq. 6).
Baixa do OpenStreetMap as paradas de ônibus e as vias principais da área do CPC I.

Uso (na pasta D:\\Artigo_pmpa\\RTM, a mesma do rtm_cpc1_simulacao.py):
    python baixar_paradas_osm.py            (usa dados/ como pasta de dados)
    python baixar_paradas_osm.py D:\\outra\\pasta\\dados

Gera, dentro de dados/osm/:
    paradas_onibus_osm.csv        osm_id, lat, lon, nome  (só as que ficam dentro do CPC I)
    paradas_onibus_osm.geojson    as mesmas paradas, para abrir no QGIS
    vias_principais_osm.geojson   vias trunk/primary/secondary (para o mapa e a simulação)
    leia-me.txt                   data do download e como citar

Precisa de internet. Só usa bibliotecas que o rtm_cpc1_simulacao.py já usa (pyshp, shapely).
Citação sugerida: OPENSTREETMAP CONTRIBUTORS. OpenStreetMap. Dados extraídos via Overpass API
em <data>. Disponível em: https://www.openstreetmap.org. Licença ODbL.
"""
import os, sys, json, csv, time, datetime
import urllib.request, urllib.parse, urllib.error
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union

D = sys.argv[1] if len(sys.argv) > 1 else "dados"
OUT = os.path.join(D, "osm")
os.makedirs(OUT, exist_ok=True)
SERVIDORES = ["https://overpass-api.de/api/interpreter",
              "https://overpass.kumi.systems/api/interpreter",
              "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]

# área do CPC I (graus, SIRGAS 2000 ~ WGS84 para esta finalidade)
cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(os.path.join(D, "cpc1", "CPC1.shp"), "rb")).shapes()]
area = unary_union([g.buffer(1e-5) for g in cpc]).buffer(-1e-5)
W, S, E, N = area.bounds
M = 0.005                                                # folga de ~500 m na consulta
bbox = f"{S - M},{W - M},{N + M},{E + M}"
print(f"Área do CPC I: lon {W:.4f} a {E:.4f}, lat {S:.4f} a {N:.4f}")

def overpass(query, nome):
    dados = urllib.parse.urlencode({"data": query}).encode()
    for url in SERVIDORES:
        for tentativa in (1, 2):
            try:
                print(f"  {nome}: consultando {url.split('/')[2]} ...")
                req = urllib.request.Request(url, data=dados, headers={"User-Agent": "artigo-rtm-cpc1/1.0"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    return json.loads(r.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                print(f"    falhou ({e}); ", "tentando de novo em 10 s" if tentativa == 1 else "trocando de servidor")
                time.sleep(10)
    raise SystemExit("Não foi possível acessar o Overpass. Verifique a internet e tente mais tarde.")

# ---------------------------------------------------------------- paradas
q_paradas = f"""
[out:json][timeout:120];
(
  node["highway"="bus_stop"]({bbox});
  node["public_transport"="platform"]["bus"="yes"]({bbox});
  node["public_transport"="stop_position"]["bus"="yes"]({bbox});
);
out body;
"""
res = overpass(q_paradas, "paradas de ônibus")
vistos, paradas = set(), []
for el in res.get("elements", []):
    if el.get("type") != "node" or el["id"] in vistos:
        continue
    vistos.add(el["id"])
    if area.contains(Point(el["lon"], el["lat"])):
        paradas.append({"osm_id": el["id"], "lat": el["lat"], "lon": el["lon"],
                        "nome": el.get("tags", {}).get("name", "")})
# remove duplicatas muito próximas (plataforma + ponto de parada do mesmo local, < ~15 m)
filtradas = []
for p in sorted(paradas, key=lambda x: (x["lat"], x["lon"])):
    if not any(abs(p["lat"] - q["lat"]) < 1.4e-4 and abs(p["lon"] - q["lon"]) < 1.4e-4 for q in filtradas[-30:]):
        filtradas.append(p)
paradas = filtradas
with open(os.path.join(OUT, "paradas_onibus_osm.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["osm_id", "lat", "lon", "nome"]); w.writeheader(); w.writerows(paradas)
json.dump({"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
     "properties": {"osm_id": p["osm_id"], "nome": p["nome"]}} for p in paradas]},
    open(os.path.join(OUT, "paradas_onibus_osm.geojson"), "w", encoding="utf-8"), ensure_ascii=False)
print(f"Paradas dentro do CPC I: {len(paradas)}")

# ---------------------------------------------------------------- vias principais
q_vias = f"""
[out:json][timeout:180];
way["highway"~"^(trunk|primary|secondary)$"]({bbox});
out geom;
"""
res = overpass(q_vias, "vias principais")
feats = []
for el in res.get("elements", []):
    geo = el.get("geometry")
    if el.get("type") != "way" or not geo or len(geo) < 2:
        continue
    t = el.get("tags", {})
    feats.append({"type": "Feature",
                  "geometry": {"type": "LineString", "coordinates": [[g["lon"], g["lat"]] for g in geo]},
                  "properties": {"osm_id": el["id"], "tipo": t.get("highway", ""), "nome": t.get("name", "")}})
json.dump({"type": "FeatureCollection", "features": feats},
          open(os.path.join(OUT, "vias_principais_osm.geojson"), "w", encoding="utf-8"), ensure_ascii=False)
print(f"Trechos de vias principais: {len(feats)}")

hoje = datetime.date.today().strftime("%d/%m/%Y")
with open(os.path.join(OUT, "leia-me.txt"), "w", encoding="utf-8") as f:
    f.write(f"Dados extraídos do OpenStreetMap via Overpass API em {hoje}.\n"
            f"Paradas de ônibus dentro do CPC I: {len(paradas)}. Trechos de vias principais: {len(feats)}.\n"
            "Citação: OPENSTREETMAP CONTRIBUTORS. OpenStreetMap. Disponível em: https://www.openstreetmap.org. "
            f"Acesso em: {hoje}. Licença ODbL.\n"
            "Atenção: o OSM pode ter paradas faltando ou desatualizadas. Confira uma amostra em campo "
            "ou compare com o cadastro da SEMOB.\n")
print(f"Pronto. Arquivos em {OUT}")
