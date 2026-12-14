# -*- coding: utf-8 -*-
"""
ARTIGO: seção 4.3 (o mapa interativo é citado ao fim dessa seção, junto à Figura 4).
Mapa interativo do terreno de risco (Figura 4 do artigo) para o GitHub Pages.

Lê saida_rtm/mapa_dados.json (gerado por rtm_cpc1_simulacao.py) e grava docs/index.html,
uma página única que abre no navegador e no GitHub Pages. Clicando numa célula, o mapa mostra
o risco relativo composto (RRS), os fatores que expõem a célula, o bairro e as coordenadas.

Uso:  python gerar_mapa_web.py [saida_rtm] [docs]
"""
import os, sys, json, base64, io
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import colors, cm
from pyproj import Transformer

ENT = sys.argv[1] if len(sys.argv) > 1 else "saida_rtm"
SAI = sys.argv[2] if len(sys.argv) > 2 else "docs"
os.makedirs(SAI, exist_ok=True)
m = json.load(open(os.path.join(ENT, "mapa_dados.json"), encoding="utf-8"))
g, c = m["grade"], m["celulas"]
nx, ny, cel = g["nx"], g["ny"], g["cel"]
lin, col, rrs = np.array(c["lin"]), np.array(c["col"]), np.array(c["rrs"])
# percentual de células com risco maior ou igual ao da célula (empates contam juntos)
_ord = np.sort(rrs)
c["pct"] = np.round(100 * (len(rrs) - np.searchsorted(_ord, rrs, side="left")) / len(rrs), 1).tolist()

# ---------------------------------------------------------------- camadas raster (PNG transparente)
vmax = float(np.ceil(rrs.max()))
norm = colors.Normalize(1, vmax)
cmap = matplotlib.colormaps["YlOrRd"]
img = np.zeros((ny, nx, 4))
img[lin, col] = cmap(norm(rrs))
img[lin, col, 3] = np.where(rrs > 1.0001, 0.85, 0.25)       # células sem fator ficam quase transparentes
top = np.zeros((ny, nx, 4))
corte = m["top10_corte"]
sel = rrs >= corte
top[lin[sel], col[sel]] = (0.09, 0.37, 0.65, 0.75)
def png(a):
    buf = io.BytesIO()
    plt.imsave(buf, a[::-1], format="png")            # linha 0 da imagem = norte
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
x_o, y_o = g["x0"] - cel / 2, g["y0"] - cel / 2
geo = Transformer.from_crs(f"EPSG:{g['epsg']}", "EPSG:4326", always_xy=True).transform
lon_w, lat_s = geo(x_o, y_o)
lon_e, lat_n = geo(x_o + nx * cel, y_o + ny * cel)
barra = cmap(np.linspace(0, 1, 256))[None, :, :]
buf = io.BytesIO(); plt.imsave(buf, barra, format="png")
barra = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

dados = {"grade": g, "cel": {"lin": c["lin"], "col": c["col"], "rrs": c["rrs"], "bits": c["bits"],
                             "bairro": c["bairro"], "pct": c["pct"]},
         "fatores": m["fatores_terreno"], "bairros": m["bairros"], "corredores": m["corredores"],
         "pontos": m["pontos"], "corte": corte, "vmax": vmax, "aviso": m["aviso"],
         "limites": [[lat_s, lon_w], [lat_n, lon_e]], "png_risco": png(img), "png_top": png(top),
         "barra": barra}

HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Terreno de risco de furto – CPC I, Belém (PA)</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/proj4js/2.9.2/proj4.js"></script>
<style>
  html, body { margin: 0; height: 100%; font-family: Georgia, "Times New Roman", serif; color: #2c2c2a; }
  #mapa { position: absolute; top: 0; bottom: 0; left: 0; right: 0; }
  .painel { background: rgba(255,255,255,.95); padding: 10px 12px; border-radius: 6px;
            box-shadow: 0 1px 4px rgba(0,0,0,.3); font-size: 13px; line-height: 1.35; max-width: 300px; }
  .painel h1 { font-size: 15px; margin: 0 0 4px; }
  .aviso { color: #a32d2d; font-style: italic; font-size: 12px; margin: 4px 0 6px; }
  .barra { width: 220px; height: 12px; border: 1px solid #888; display: block; }
  .escala { display: flex; justify-content: space-between; width: 222px; font-size: 11px; }
  .pop { font-size: 13px; line-height: 1.4; }
  .pop b.rrs { font-size: 18px; }
  .pop table { border-collapse: collapse; margin: 4px 0; }
  .pop td { padding: 1px 6px 1px 0; vertical-align: top; }
  .pop .coord { font-family: monospace; font-size: 12px; }
  .pop button { font-size: 11px; margin-top: 4px; cursor: pointer; }
  .rot-corr { background: #7a3e1d; color: #fff; border-radius: 50%; width: 18px; height: 18px; line-height: 18px;
              text-align: center; font: bold 11px sans-serif; border: 1px solid #fff; }
  input[type=range] { width: 160px; vertical-align: middle; }
</style>
</head>
<body>
<div id="mapa"></div>
<script>
const D = __DADOS__;
const mapa = L.map("mapa", {preferCanvas: true}).fitBounds(D.limites);
const base = {
  "OpenStreetMap": L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}),
  "Mapa claro (Esri)": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      {maxZoom: 16, attribution: "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"}),
  "Satélite (Esri)": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      {maxZoom: 19, attribution: "Tiles &copy; Esri"})
};
base["OpenStreetMap"].addTo(mapa);

// ---------------- camadas
const risco = L.imageOverlay(D.png_risco, D.limites, {opacity: 0.85, interactive: false}).addTo(mapa);
const top10 = L.imageOverlay(D.png_top, D.limites, {opacity: 0.6, interactive: false});
const bairros = L.layerGroup(D.bairros.map(b => L.polyline(b.linhas, {color: "#5f5e5a", weight: 0.8})
    .bindTooltip(b.nome, {sticky: true}))).addTo(mapa);
const corr = L.layerGroup();
D.corredores.forEach(k => {
  k.linhas.forEach(l => L.polyline(l, {color: "#7a3e1d", weight: 4, opacity: 0.55}).bindTooltip(k.num + " – " + k.nome).addTo(corr));
  const l0 = k.linhas[Math.floor(k.linhas.length / 2)], p = l0[Math.floor(l0.length / 2)];
  L.marker(p, {icon: L.divIcon({className: "", html: '<div class="rot-corr">' + k.num + "</div>", iconSize: [18, 18]})})
    .bindTooltip(k.nome).addTo(corr);
});
corr.addTo(mapa);
const COR = {"Parada de ônibus": "#185fa5", "Bar": "#e8762b", "Farmácia": "#2e8b3a", "Escola": "#8e6bbf",
             "Agência bancária": "#555555", "Feira/mercado": "#c9a227", "Trecho mal iluminado": "#111111", "Praça": "#3b6d11"};
const ROT = {"Bar": "Polo de bares"};
const camadasPontos = {};
Object.entries(D.pontos).forEach(([nome, p]) => {
  const g = L.layerGroup();
  p.lat.forEach((la, i) => {
    let txt = "<b>" + (ROT[nome] || nome) + "</b><br>" + (p.real ? "Localização real" : "<i>Localização simulada</i>");
    if (p.n) txt += "<br>" + p.n[i] + " bares no polo";
    txt += '<br><span class="coord">' + la.toFixed(6) + ", " + p.lon[i].toFixed(6) + "</span>";
    L.circleMarker([la, p.lon[i]], {radius: p.n ? 3 + Math.min(p.n[i], 12) / 2 : 4, color: "#fff", weight: 0.8,
                                     fillColor: COR[nome] || "#333", fillOpacity: 0.9}).bindPopup(txt).addTo(g);
  });
  camadasPontos['<span style="color:' + (COR[nome] || "#333") + '">●</span> ' + (ROT[nome] || nome) + " (" + p.lat.length + ")"] = g;
});
L.control.layers(base, Object.assign({
  "Terreno de risco (RRS)": risco, "10% das células de maior risco": top10,
  "Limites dos bairros": bairros, "Corredores viários": corr}, camadasPontos), {collapsed: true}).addTo(mapa);
L.control.scale({imperial: false}).addTo(mapa);

// ---------------- painel com título, aviso, legenda e transparência
const painel = L.control({position: "bottomleft"});
painel.onAdd = () => {
  const d = L.DomUtil.create("div", "painel");
  d.innerHTML = "<h1>Terreno de risco de furto – CPC I, Belém (PA)</h1>" +
    '<div class="aviso">' + D.aviso + "</div>" +
    "Risco relativo composto (vezes o risco de base)" +
    '<img class="barra" src="' + D.barra + '"><div class="escala"><span>1</span><span>' +
    Math.round((1 + D.vmax) / 2) + "</span><span>" + D.vmax + "</span></div>" +
    '<div style="margin-top:6px">Transparência <input id="op" type="range" min="0" max="100" value="85"></div>' +
    '<div style="margin-top:4px;font-size:12px">Clique numa célula para ver o risco e as coordenadas.</div>';
  L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
  d.querySelector("#op").addEventListener("input", e => risco.setOpacity(e.target.value / 100));
  return d;
};
painel.addTo(mapa);

// ---------------- clique: célula da grade em UTM 22S (SIRGAS 2000)
proj4.defs("EPSG:31982", "+proj=utm +zone=22 +south +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs");
const G = D.grade, idx = new Map();
D.cel.lin.forEach((r, i) => idx.set(r * G.nx + D.cel.col[i], i));
const fmt = (v, n) => v.toLocaleString("pt-BR", {minimumFractionDigits: n, maximumFractionDigits: n});
function dms(v, pos, neg) {
  const s = v < 0 ? neg : pos; v = Math.abs(v);
  const g = Math.floor(v), mi = Math.floor((v - g) * 60), se = ((v - g) * 60 - mi) * 60;
  return g + "°" + String(mi).padStart(2, "0") + "'" + fmt(se, 1).padStart(4, "0") + '"' + s;
}
let quadro = null;
mapa.on("click", ev => {
  const [x, y] = proj4("EPSG:4326", "EPSG:31982", [ev.latlng.lng, ev.latlng.lat]);
  const cx = Math.floor((x - (G.x0 - G.cel / 2)) / G.cel), ry = Math.floor((y - (G.y0 - G.cel / 2)) / G.cel);
  const i = idx.get(ry * G.nx + cx);
  if (i === undefined) return;
  const xc = G.x0 + cx * G.cel, yc = G.y0 + ry * G.cel;
  const [lon, lat] = proj4("EPSG:31982", "EPSG:4326", [xc, yc]);
  const r = D.cel.rrs[i], b = D.cel.bits[i], pct = D.cel.pct[i];
  let fat = D.fatores.filter((f, j) => b & (1 << j)).map(f => "<tr><td>" + (ROT[f.nome] || f.nome) + " (" + f.op + ")</td><td>× " + fmt(f.rrv, 2) + "</td></tr>").join("");
  if (!fat) fat = "<tr><td colspan=2><i>Nenhum fator do terreno a menos do raio de influência</i></td></tr>";
  const nomeB = D.bairros[D.cel.bairro[i]] ? D.bairros[D.cel.bairro[i]].nome : "—";
  const html = '<div class="pop"><b class="rrs">RRS = ' + fmt(r, 2) + "</b> vezes o risco de base<br>" +
    (r <= 1.0001 ? "Sem fatores do terreno: risco de base" :
      "Entre os " + fmt(Math.max(pct, 0.1), pct < 1 ? 1 : 0) + "% de células de maior risco" + (r >= D.corte ? " <b>(top 10%)</b>" : "")) +
    "<table>" + fat + "</table>" + "Bairro: " + nomeB + "<br>" +
    'Centro da célula (50 m × 50 m):<br><span class="coord">' + lat.toFixed(6) + ", " + lon.toFixed(6) + "<br>" +
    dms(lat, "N", "S") + " " + dms(lon, "E", "W") + "<br>UTM 22S: E " + fmt(xc, 0) + " · N " + fmt(yc, 0) + "</span><br>" +
    '<button onclick="navigator.clipboard.writeText(\'' + lat.toFixed(6) + ", " + lon.toFixed(6) + '\')">Copiar coordenadas</button> ' +
    '<a href="https://www.google.com/maps?q=' + lat.toFixed(6) + "," + lon.toFixed(6) + '" target="_blank" rel="noopener">Google Maps</a>' +
    '<div class="aviso" style="margin:4px 0 0">Furtos simulados: o risco mostra o método, não o risco real.</div></div>';
  if (quadro) mapa.removeLayer(quadro);
  const [lo0, la0] = proj4("EPSG:31982", "EPSG:4326", [xc - G.cel / 2, yc - G.cel / 2]);
  const [lo1, la1] = proj4("EPSG:31982", "EPSG:4326", [xc + G.cel / 2, yc + G.cel / 2]);
  quadro = L.rectangle([[la0, lo0], [la1, lo1]], {color: "#000", weight: 2, fill: false}).addTo(mapa);
  L.popup({maxWidth: 320}).setLatLng([lat, lon]).setContent(html).openOn(mapa);
});
</script>
</body>
</html>
"""
html = HTML.replace("__DADOS__", json.dumps(dados, ensure_ascii=False, separators=(",", ":")))
open(os.path.join(SAI, "index.html"), "w", encoding="utf-8").write(html)
print(f"ok {SAI}/index.html ({len(html) / 1e6:.1f} MB)")
