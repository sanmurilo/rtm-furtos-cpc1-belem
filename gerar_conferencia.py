#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 (conferência manual dos pontos dos fatores; não gera número do artigo).
Gera material para CONFERIR os pontos dos fatores de risco (praças, bares, feiras etc.).

Uso (na pasta D:\\Artigo_pmpa\\RTM):   python gerar_conferencia.py
Rode de novo sempre que os arquivos em dados/osm/fatores/ mudarem.

Cria a pasta conferencia/ com:
  conferencia_fatores.csv   planilha (abre no Excel): um ponto por linha, com coordenadas,
                            links do Google Maps e do Street View e colunas para você marcar
                            CONFERIDO (S/N) e OBSERVAÇÃO
  mapa_conferencia.html     mapa interativo (abre no navegador): uma camada por fator, liga/desliga,
                            clique no ponto para ver nome, coordenadas e links;
                            a camada "Removidos na limpeza" mostra o que o limpar_fatores.py tirou
"""
import os, csv, json, sys, html

D = sys.argv[1] if len(sys.argv) > 1 else "dados"
PASTA = os.path.join(D, "osm", "fatores")
SAIDA = "conferencia"
os.makedirs(SAIDA, exist_ok=True)

ROTULO = {"praca": "Praça", "bar": "Bar (OSM)", "bar_cnpj": "Polo de bares (CNPJ/Receita)", "farmacia": "Farmácia", "escola": "Escola (OSM)",
          "escola_inep": "Escola (INEP)", "agencia_bancaria": "Agência bancária (OSM)", "agencia_bancaria_bcb": "Agência bancária (Banco Central)",
          "feira_mercado": "Feira ou mercado", "poste_iluminacao": "Poste de iluminação",
          "trecho_mal_iluminado": "Trecho mal iluminado"}
COR = {"praca": "#3B8C2A", "bar": "#D85A30", "bar_cnpj": "#993C1D", "farmacia": "#1D9E75", "escola": "#7F77DD",
       "escola_inep": "#534AB7", "agencia_bancaria": "#444441", "agencia_bancaria_bcb": "#0C447C", "feira_mercado": "#BA7517",
       "poste_iluminacao": "#E0B000", "trecho_mal_iluminado": "#2C2C2A", "removidos": "#9A9A9A"}

def links(lat, lon):
    return (f"https://www.google.com/maps?q={lat},{lon}",
            f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat},{lon}")

pontos, n = [], 0
arquivos = sorted(f for f in os.listdir(PASTA) if f.endswith(".csv") and f != "removidos.csv" and not f.endswith("_manuais.csv")
                  and "nao_localizadas" not in f)
for arq in arquivos:
    fator = arq[:-4]
    with open(os.path.join(PASTA, arq), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            n += 1
            lat, lon = round(float(r["lat"]), 6), round(float(r["lon"]), 6)
            pontos.append({"id": n, "fator": fator, "rotulo": ROTULO.get(fator, fator), "nome": r.get("nome", ""),
                           "lat": lat, "lon": lon, "tag": r.get("tag", ""), "osm_id": r.get("osm_id", ""),
                           "n": int(float(r.get("n") or 1)),
                           "situacao": "usado no modelo",
                           "motivo": f"geocodificado por {r['precisao']}" if r.get("precisao") else ""})
rem = os.path.join(PASTA, "removidos.csv")
if os.path.exists(rem):
    with open(rem, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            n += 1
            lat, lon = round(float(r["lat"]), 6), round(float(r["lon"]), 6)
            pontos.append({"id": n, "fator": r["fator"], "rotulo": ROTULO.get(r["fator"], r["fator"]),
                           "nome": r.get("nome", ""), "lat": lat, "lon": lon, "tag": r.get("tag", ""),
                           "osm_id": r.get("osm_id", ""), "situacao": "removido na limpeza", "motivo": r["motivo"]})

# ---------------------------------------------------------------- planilha
with open(os.path.join(SAIDA, "conferencia_fatores.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f, delimiter=";")          # ; e utf-8-sig: abre certo no Excel em português
    w.writerow(["ID", "FATOR", "NOME", "LATITUDE", "LONGITUDE", "SITUACAO", "MOTIVO_REMOCAO",
                "GOOGLE_MAPS", "STREET_VIEW", "OSM_ID", "CONFERIDO (S/N)", "EXISTE NO LOCAL? (S/N)", "OBSERVACAO"])
    for p in sorted(pontos, key=lambda p: (p["rotulo"], p["situacao"], p["nome"])):
        gm, sv = links(p["lat"], p["lon"])
        w.writerow([p["id"], p["rotulo"], p["nome"], str(p["lat"]).replace(".", ","), str(p["lon"]).replace(".", ","),
                    p["situacao"], p["motivo"], gm, sv, p["osm_id"], "", "", ""])

# ---------------------------------------------------------------- mapa
camadas = {}
for p in pontos:
    chave = "removidos" if p["situacao"] != "usado no modelo" else p["fator"]
    camadas.setdefault(chave, []).append(p)
dados_js = {}
for chave, ps in camadas.items():
    dados_js[chave] = {
        "nome": "Removidos na limpeza" if chave == "removidos" else ROTULO.get(chave, chave),
        "cor": COR.get(chave, "#185FA5"),
        "pontos": [[p["lat"], p["lon"],
                    f"<b>{html.escape(p['rotulo'])}</b> · ID {p['id']}<br>{html.escape(p['nome'] or '(sem nome)')}"
                    f"<br>{p['lat']}, {p['lon']}"
                    + (f"<br><i>{'removido: ' if p['situacao'] != 'usado no modelo' else ''}{html.escape(p['motivo'])}</i>" if p["motivo"] else "")
                    + f"<br><a target='_blank' href='{links(p['lat'], p['lon'])[0]}'>Google Maps</a> · "
                      f"<a target='_blank' href='{links(p['lat'], p['lon'])[1]}'>Street View</a>", p.get("n", 1)] for p in ps]}
limite = None
try:
    import shapefile
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
    cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(os.path.join(D, "cpc1", "CPC1.shp"), "rb")).shapes()]
    limite = mapping(unary_union([g.buffer(1e-5) for g in cpc]).buffer(-1e-5).simplify(0.0002))
except Exception:
    pass

pagina = """<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Conferência dos fatores de risco — CPC I</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#m{height:100%;margin:0;font-family:Arial,sans-serif}
.info{background:#fff;padding:6px 10px;border-radius:6px;font-size:13px;box-shadow:0 1px 4px #0003}</style>
</head><body><div id="m"></div><script>
const DADOS = __DADOS__, LIMITE = __LIMITE__;
const m = L.map('m').setView([-1.43, -48.46], 13);
// fundo Esri (mapa de ruas): funciona abrindo o arquivo direto do computador e não pede chave.
// Os servidores do OSM e da CARTO bloqueiam arquivos locais (403 / "API key required").
const ruas = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
  {maxZoom: 19, attribution: 'Mapa: Esri, HERE, Garmin, &copy; OpenStreetMap contributors'}).addTo(m);
const sat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  {maxZoom: 19, attribution: 'Imagem: Esri'});
const sobre = {};
if (LIMITE) { const l = L.geoJSON(LIMITE, {style: {color: '#2F6B2F', weight: 2, fill: false}}).addTo(m);
  m.fitBounds(l.getBounds()); sobre['Limite do CPC I'] = l; }
for (const k in DADOS) {
  const c = DADOS[k], g = L.layerGroup();
  for (const [lat, lon, pop, n] of c.pontos)
    L.circleMarker([lat, lon], {radius: 6 + 2 * Math.sqrt((n || 1) - 1), color: '#fff', weight: 1, fillColor: c.cor, fillOpacity: .9})
      .bindPopup(pop).addTo(g);
  if (k !== 'removidos' && k !== 'poste_iluminacao') g.addTo(m);
  sobre[`<span style="color:${c.cor}">&#9679;</span> ${c.nome} (${c.pontos.length})`] = g;
}
L.control.layers({'Ruas': ruas, 'Satélite': sat}, sobre, {collapsed: false}).addTo(m);
// clique em qualquer lugar do mapa: mostra a coordenada pronta para colar em pracas_manuais.csv ou feiras_manuais.csv
m.on('click', e => {
  const lat = e.latlng.lat.toFixed(6), lon = e.latlng.lng.toFixed(6);
  L.popup().setLatLng(e.latlng).setContent(
    `<b>Coordenada</b><br>${lat}, ${lon}<br><span style="font-size:11px">Linha para pracas_manuais.csv ou feiras_manuais.csv:</span><br>` +
    `<code>NOME;REFERÊNCIA;${lat};${lon}</code>`).openOn(m);
});
const info = L.control({position: 'bottomleft'});
info.onAdd = () => { const d = L.DomUtil.create('div', 'info');
  d.innerHTML = 'Clique num ponto para ver o nome, as coordenadas e os links. Clique fora dos pontos para pegar uma coordenada.<br>Anote a conferência na planilha conferencia_fatores.csv pelo ID.'; return d; };
info.addTo(m);
</script></body></html>"""
pagina = pagina.replace("__DADOS__", json.dumps(dados_js, ensure_ascii=False)).replace(
    "__LIMITE__", json.dumps(limite) if limite else "null")
with open(os.path.join(SAIDA, "mapa_conferencia.html"), "w", encoding="utf-8") as f:
    f.write(pagina)

print(f"{len(pontos)} pontos ({sum(p['situacao'] != 'usado no modelo' for p in pontos)} removidos na limpeza)")
for k, c in sorted(dados_js.items()):
    print(f"  {c['nome']}: {len(c['pontos'])}")
print(f"Arquivos em {SAIDA}\\  -> abra mapa_conferencia.html no navegador e conferencia_fatores.csv no Excel")
