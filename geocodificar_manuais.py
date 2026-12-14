#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (feiras e praças levantadas manualmente).
Preenche a latitude e a longitude que faltam nos arquivos de pontos manuais
(dados/osm/fatores/feiras_manuais.csv, pracas_manuais.csv ...), usando o Nominatim (OpenStreetMap).

Uso (na pasta D:\\Artigo_pmpa\\RTM):   python geocodificar_manuais.py

- Só mexe nas linhas com lat/lon em branco. Linhas já preenchidas (por você) não mudam.
- Procura primeiro pelo NOME (ex.: "Feira da 25, Belém") e, se não achar, pela REFERENCIA
  (endereço ou rua + bairro).
- Marca na coluna "obs" de onde veio a coordenada: confira esses pontos no mapa_conferencia.html.
  Se o ponto cair no lugar errado, apague lat/lon e escreva um endereço melhor em "referencia",
  ou clique no lugar certo no mapa e cole a coordenada.
- Respeita o limite do Nominatim (1 consulta por segundo).
  Opcional: identifique-se para o Nominatim definindo a variável de ambiente antes de rodar
  (PowerShell:  $env:NOMINATIM_CONTATO = "seu-email").
"""
import os, csv, json, sys, time, urllib.parse, urllib.request, urllib.error

D = sys.argv[1] if len(sys.argv) > 1 else "dados"
PASTA = os.path.join(D, "osm", "fatores")
_contato = os.environ.get("NOMINATIM_CONTATO", "").strip()
UA = {"User-Agent": "artigo-rtm-cpc1/1.0 (pesquisa academica" + (f"; {_contato}" if _contato else "") + ")"}
# caixa em volta de Belém (oeste, norte, leste, sul) para não achar homônimos em outras cidades
VIEWBOX = "-48.56,-1.33,-48.38,-1.49"

def busca(texto):
    q = {"q": texto, "format": "json", "limit": 1, "countrycodes": "br", "viewbox": VIEWBOX, "bounded": 1}
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(q)
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                res = json.loads(r.read().decode("utf-8"))
            time.sleep(1.1)
            return (res[0]["lat"], res[0]["lon"], res[0].get("display_name", "")) if res else None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
            print(f"    falhou ({str(e)[:80]}); nova tentativa em {10 * (i + 1)} s")
            time.sleep(10 * (i + 1))
    return None

for arq in sorted(f for f in os.listdir(PASTA) if f.endswith("_manuais.csv")):
    caminho = os.path.join(PASTA, arq)
    with open(caminho, encoding="utf-8-sig") as f:
        amostra = f.read(2000); f.seek(0)
        sep = ";" if ";" in amostra else ","
        linhas = list(csv.DictReader(f, delimiter=sep))
    if not linhas:
        continue
    campos = list(linhas[0].keys())
    for c in ("referencia", "lat", "lon", "obs"):
        if c not in campos:
            campos.append(c)
    print(f"\n{arq}")
    mudou = False
    for r in linhas:
        if (r.get("lat") or "").strip() and (r.get("lon") or "").strip():
            continue
        nome, ref = (r.get("nome") or "").strip(), (r.get("referencia") or "").replace("[confirmar]", "").strip()
        achou, origem = None, ""
        if nome:
            achou, origem = busca(f"{nome}, Belém, Pará"), "pelo nome"
        if not achou and ref:
            achou, origem = busca(f"{ref}, Belém, Pará"), "pela referência"
        if achou:
            r["lat"], r["lon"] = achou[0], achou[1]
            r["obs"] = f"geocodificado {origem} - CONFERIR no mapa"
            mudou = True
            print(f"  OK  {nome}  ->  {achou[0]}, {achou[1]}  ({origem}: {achou[2][:70]})")
        else:
            r["obs"] = "não localizado - clique no mapa e cole a coordenada"
            mudou = True
            print(f"  --  {nome}: não localizado")
    if mudou:
        with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=campos, delimiter=";")
            w.writeheader()
            w.writerows({c: r.get(c, "") for c in campos} for r in linhas)

print("\nPronto. Agora rode:  python limpar_fatores.py   e   python gerar_conferencia.py")
