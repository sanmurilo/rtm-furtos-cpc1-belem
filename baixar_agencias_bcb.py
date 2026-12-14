#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (fator agência bancária; fonte Banco Central do Brasil). Alimenta as Figuras 3 e 4 e a Tabela 1.
Agências bancárias OFICIAIS (Banco Central) da área do CPC I, com coordenadas.

Uso (na pasta D:\\Artigo_pmpa\\RTM):
    python baixar_agencias_bcb.py
    python baixar_agencias_bcb.py --arquivo agencias.csv   (se a API do BC falhar: veja o passo B abaixo)

O que faz:
  1. Baixa a relação de agências da API de dados abertos do Banco Central (Olinda) e fica com Belém.
  2. Converte cada endereço em coordenada (geocodificação):
       a) endereço completo no Nominatim (OpenStreetMap), 1 consulta por segundo, como pede o serviço;
       b) se não achar, o centro do CEP pela BrasilAPI;
     a coluna 'precisao' diz qual dos dois foi usado.
  3. Mantém só as agências dentro do CPC I e salva:
       dados/osm/fatores/agencia_bancaria_bcb.csv   (usado pelo modelo no lugar das agências do OSM)
       dados/osm/fatores/agencia_bancaria_bcb_nao_localizadas.csv  (para marcar à mão no QGIS)
  As respostas ficam guardadas em cache_geocodificacao.json: rodar de novo é rápido.

Passo B (só se a API falhar): no site do BC, "Relação de Agências e Postos de Atendimento"
(https://www.bcb.gov.br/fis/info/agencias.asp), baixe o arquivo de agências do mês mais recente,
salve como CSV e rode com --arquivo. O script procura as colunas de endereço, número, bairro,
CEP, município e UF pelo nome, com ou sem acento.

Opcional: o Nominatim pede uma forma de contato. Se quiser informar, antes de rodar digite no
PowerShell:  $env:NOMINATIM_CONTATO = "seu-email"
"""
import os, sys, csv, json, time, re, unicodedata, datetime
import urllib.request, urllib.parse, urllib.error
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union

D = "dados"
OUT = os.path.join(D, "osm", "fatores")
os.makedirs(OUT, exist_ok=True)
_contato = os.environ.get("NOMINATIM_CONTATO", "").strip()
UA = {"User-Agent": "artigo-rtm-cpc1/1.0 (pesquisa academica" + (f"; {_contato}" if _contato else "") + ")"}
CACHE = os.path.join(OUT, "cache_geocodificacao.json")

cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(os.path.join(D, "cpc1", "CPC1.shp"), "rb")).shapes()]
area = unary_union([g.buffer(1e-5) for g in cpc]).buffer(-1e-5)
area_folga = area.buffer(0.003)                       # ~300 m: tolera erro de geocodificação na borda

def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t)) if unicodedata.category(c) != "Mn").lower().strip()

def get_json(url, tentativas=3):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
            print(f"    falhou ({str(e)[:80]}); nova tentativa em {10 * (i + 1)} s")
            time.sleep(10 * (i + 1))
    return None

def campo(reg, *nomes):
    chaves = {sem_acento(k).replace(" ", "").replace("_", ""): k for k in reg}
    for n in nomes:
        k = chaves.get(sem_acento(n).replace(" ", "").replace("_", ""))
        if k is not None and str(reg[k]).strip() not in ("", "None", "nan"):
            return str(reg[k]).strip()
    return ""

# ---------------------------------------------------------------- 1. lista de agências
registros = []
if "--arquivo" in sys.argv:
    arq = sys.argv[sys.argv.index("--arquivo") + 1]
    with open(arq, encoding="utf-8-sig", errors="replace") as f:
        amostra = f.read(4000); f.seek(0)
        sep = ";" if amostra.count(";") > amostra.count(",") else ","
        registros = list(csv.DictReader(f, delimiter=sep))
    print(f"Arquivo {arq}: {len(registros)} linhas")
else:
    base = "https://olinda.bcb.gov.br/olinda/servico/Informes_Agencias/versao/v1/odata/Agencias"
    pulo, lote = 0, 10000
    print("Baixando a relação de agências do Banco Central ...")
    while True:
        dados = get_json(f"{base}?$top={lote}&$skip={pulo}&$format=json")
        if dados is None:
            raise SystemExit("A API do Banco Central não respondeu. Use o passo B (--arquivo), descrito no início do script.")
        valores = dados.get("value", [])
        registros += valores
        print(f"  {len(registros)} agências lidas (Brasil)")
        if len(valores) < lote:
            break
        pulo += lote

belem = [r for r in registros
         if sem_acento(campo(r, "Municipio", "NomeMunicipio", "Município")) == "belem"
         and sem_acento(campo(r, "UF", "SiglaUF", "Estado")) in ("pa", "para")]
print(f"Agências em Belém (PA): {len(belem)}")
if not belem:
    print("Nenhuma linha de Belém encontrada. Colunas recebidas:", list(registros[0].keys()) if registros else "nenhuma")
    raise SystemExit(1)

# ---------------------------------------------------------------- 2. geocodificação
cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}

def nominatim(rua, numero, bairro, cep):
    chave = f"nom|{rua}|{numero}|{cep}"
    if chave in cache:
        return cache[chave]
    q = {"street": f"{numero} {rua}".strip(), "city": "Belém", "state": "Pará", "country": "Brasil",
         "format": "json", "limit": 1}
    if cep:
        q["postalcode"] = cep
    res = get_json("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(q))
    time.sleep(1.1)                                    # política de uso do Nominatim: 1 por segundo
    if not res:                                        # segunda tentativa, texto livre
        texto = f"{rua}, {numero}, {bairro}, Belém, Pará, Brasil"
        res = get_json("https://nominatim.openstreetmap.org/search?" +
                       urllib.parse.urlencode({"q": texto, "format": "json", "limit": 1}))
        time.sleep(1.1)
    val = (float(res[0]["lat"]), float(res[0]["lon"])) if res else None
    cache[chave] = val
    return val

def centro_cep(cep):
    chave = f"cep|{cep}"
    if chave in cache:
        return cache[chave]
    res = get_json(f"https://brasilapi.com.br/api/cep/v2/{cep}", tentativas=2)
    val = None
    try:
        c = res["location"]["coordinates"]
        if c.get("latitude") and c.get("longitude"):
            val = (float(c["latitude"]), float(c["longitude"]))
    except (TypeError, KeyError, ValueError, AttributeError):
        pass
    cache[chave] = val
    return val

dentro, fora, perdidas = [], 0, []
for i, r in enumerate(belem, 1):
    rua = campo(r, "Endereco", "Endereço", "Logradouro")
    num = campo(r, "Numero", "Número")
    bairro = campo(r, "Bairro")
    cep = re.sub(r"\D", "", campo(r, "Cep", "CEP"))
    banco = campo(r, "NomeIf", "NomeInstituicao", "Instituição", "Instituicao", "NomeBanco")
    agencia = campo(r, "NomeAgencia", "Nome da Agência", "NomeAgência", "Agencia")
    print(f"  [{i}/{len(belem)}] {banco[:28]:28s} {rua[:40]}, {num}")
    p, prec = nominatim(rua, num, bairro, cep), "endereço"
    if p is None and cep:
        p, prec = centro_cep(cep), "centro do CEP"
    linha = {"osm_id": campo(r, "CodigoAgencia", "Código", "CodigoCompe") or i, "tipo": "bcb",
             "nome": f"{banco} - {agencia}".strip(" -"), "endereco": f"{rua}, {num} - {bairro} - CEP {cep}",
             "precisao": prec if p else "não localizada", "tag": "BCB"}
    if p is None:
        perdidas.append(linha); continue
    linha["lat"], linha["lon"] = p
    if area_folga.contains(Point(p[1], p[0])):
        dentro.append(linha)
    else:
        fora += 1
    if i % 20 == 0:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"))
json.dump(cache, open(CACHE, "w", encoding="utf-8"))

campos = ["osm_id", "tipo", "lat", "lon", "nome", "tag", "endereco", "precisao"]
with open(os.path.join(OUT, "agencia_bancaria_bcb.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=campos); w.writeheader(); w.writerows(dentro)
with open(os.path.join(OUT, "agencia_bancaria_bcb_nao_localizadas.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=[c for c in campos if c not in ("lat", "lon")], extrasaction="ignore")
    w.writeheader(); w.writerows(perdidas)
prec = {}
for x in dentro:
    prec[x["precisao"]] = prec.get(x["precisao"], 0) + 1
print(f"\nAgências dentro do CPC I: {len(dentro)}  (precisão: {prec})")
print(f"Fora do CPC I: {fora}   Não localizadas: {len(perdidas)} -> agencia_bancaria_bcb_nao_localizadas.csv")
print(f"Fonte: Banco Central do Brasil, relação de agências, extraída em {datetime.date.today():%d/%m/%Y}.")
