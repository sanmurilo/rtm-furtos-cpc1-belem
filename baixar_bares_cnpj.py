#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (fator bar; Receita Federal/CNPJ, CNAE 5611-2/04 e 5611-2/05; polos de bares) e seção 3.3 (LGPD: só coordenadas e contagens são publicadas).
Bares OFICIAIS (cadastro de CNPJ da Receita Federal) da área do CPC I, com coordenadas.

Uso (na pasta D:\\Artigo_pmpa\\RTM):
    python baixar_bares_cnpj.py                  (descobre o mês mais recente e baixa sozinho)
    python baixar_bares_cnpj.py --mes 2026-11    (escolhe o mês)
    python baixar_bares_cnpj.py --pasta C:\\Downloads\\cnpj   (se você já baixou os zips à mão)

O que faz:
  1. Baixa os 10 arquivos "Estabelecimentos0.zip ... Estabelecimentos9.zip" dos dados abertos do
     CNPJ (Receita Federal) para dados\\cnpj\\. São grandes (cerca de 5 GB no total): deixe rodando.
     Arquivos já baixados não são baixados de novo.
  2. Lê os zips sem descompactar e fica só com os estabelecimentos ATIVOS de Belém cuja atividade
     PRINCIPAL é bar:
        5611-2/04  Bares e outros estabelecimentos especializados em servir bebidas, sem entretenimento
        5611-2/05  Bares e outros estabelecimentos especializados em servir bebidas, com entretenimento
     (salva a lista em dados\\cnpj\\bares_belem_cnpj.csv, com endereço).
  3. Converte o endereço em coordenada: Nominatim (1 consulta por segundo) e, se não achar,
     o centro do CEP pela BrasilAPI. A coluna 'precisao' diz qual dos dois foi usado.
     As respostas ficam em cache_geocodificacao.json (o mesmo das agências): rodar de novo é rápido.
  4. Mantém só os bares dentro do CPC I e salva dados\\osm\\fatores\\bar_cnpj.csv, que o modelo usa
     no lugar dos bares do OpenStreetMap.

Limites que valem para o artigo: o cadastro tem bares formais (com CNPJ, inclusive MEI); bares
informais ficam de fora, e alguns CNPJ ativos já fecharam as portas. Confira no mapa de conferência.

Opcional: identifique-se para o Nominatim antes de rodar (PowerShell):
    $env:NOMINATIM_CONTATO = "seu-email"
"""
import os, sys, csv, io, json, time, re, zipfile, unicodedata, datetime, base64, argparse
import urllib.request, urllib.parse, urllib.error
import shapefile
from shapely.geometry import shape, Point
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("--mes", help="AAAA-MM do cadastro (padrão: o mais recente disponível)")
ap.add_argument("--pasta", help="pasta onde já estão os zips Estabelecimentos*.zip e Municipios.zip")
ap.add_argument("--apagar-zips", action="store_true", help="apaga os zips depois de ler (economiza ~5 GB)")
args = ap.parse_args()

D = "dados"
OUT = os.path.join(D, "osm", "fatores")
PASTA_CNPJ = args.pasta or os.path.join(D, "cnpj")
os.makedirs(OUT, exist_ok=True); os.makedirs(PASTA_CNPJ, exist_ok=True)
CNAES_BAR = {"5611204": "bar sem entretenimento", "5611205": "bar com entretenimento"}
_contato = os.environ.get("NOMINATIM_CONTATO", "").strip()
UA = "artigo-rtm-cpc1/1.0 (pesquisa academica" + (f"; {_contato}" if _contato else "") + ")"
CACHE = os.path.join(OUT, "cache_geocodificacao.json")

# endereços onde a Receita publica os arquivos (mudou algumas vezes; o script tenta todos)
_TOKEN = base64.b64encode(b"YggdBLfdninEJX9:").decode()          # compartilhamento público da Receita
FONTES = [
    ("https://arquivos.receitafederal.gov.br/public.php/webdav/{mes}/{arq}", {"Authorization": f"Basic {_TOKEN}"}),
    ("https://arquivos.receitafederal.gov.br/dados/cnpj/dados_abertos_cnpj/{mes}/{arq}", {}),
    ("https://dadosabertos.rfb.gov.br/CNPJ/dados_abertos_cnpj/{mes}/{arq}", {}),
]

def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t)) if unicodedata.category(c) != "Mn").lower().strip()

def abrir(url, cab, metodo="GET"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **cab}, method=metodo)
    return urllib.request.urlopen(req, timeout=120)

def existe(mes, arq):
    for modelo, cab in FONTES:
        url = modelo.format(mes=mes, arq=arq)
        try:
            with abrir(url, cab, "HEAD"):
                return url, cab
        except (urllib.error.URLError, OSError):
            continue
    return None

def baixar(mes, arq):
    destino = os.path.join(PASTA_CNPJ, arq)
    if os.path.exists(destino) and os.path.getsize(destino) > 0:
        print(f"  {arq}: já baixado")
        return destino
    achou = existe(mes, arq)
    if not achou:
        raise SystemExit(f"Não encontrei {arq} de {mes}. Baixe à mão e rode com --pasta (veja o LEIA-ME).")
    url, cab = achou
    for tent in range(4):
        try:
            with abrir(url, cab) as r, open(destino + ".parcial", "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                feito, t0 = 0, time.time()
                while True:
                    bloco = r.read(1 << 20)
                    if not bloco:
                        break
                    f.write(bloco); feito += len(bloco)
                    if total:
                        print(f"\r  {arq}: {feito / 1e6:7.0f} de {total / 1e6:.0f} MB "
                              f"({feito / max(time.time() - t0, 1) / 1e6:.1f} MB/s)", end="")
            print()
            os.replace(destino + ".parcial", destino)
            return destino
        except (urllib.error.URLError, OSError) as e:
            print(f"\n  falhou ({str(e)[:80]}); nova tentativa em {30 * (tent + 1)} s")
            time.sleep(30 * (tent + 1))
    raise SystemExit(f"Não consegui baixar {arq}. Tente mais tarde ou baixe à mão (--pasta).")

# ---------------------------------------------------------------- 1. mês e arquivos
if args.pasta:
    mes = "pasta local"
else:
    mes = args.mes
    if not mes:
        hoje = datetime.date.today().replace(day=1)
        for k in range(6):
            cand = (hoje - datetime.timedelta(days=28 * k)).strftime("%Y-%m")
            print(f"Procurando o cadastro de {cand} ...")
            if existe(cand, "Municipios.zip"):
                mes = cand; break
        if not mes:
            raise SystemExit("Não achei o cadastro nos últimos meses. Use --mes AAAA-MM ou --pasta.")
    print(f"Cadastro do CNPJ: {mes}")
    baixar(mes, "Municipios.zip")
    for n in range(10):
        baixar(mes, f"Estabelecimentos{n}.zip")

def linhas_zip(caminho):
    with zipfile.ZipFile(caminho) as z:
        for nome in z.namelist():
            with z.open(nome) as f:
                yield from csv.reader(io.TextIOWrapper(f, encoding="latin-1", newline=""), delimiter=";")

# código de Belém na tabela de municípios da Receita
cod_belem = None
for linha in linhas_zip(os.path.join(PASTA_CNPJ, "Municipios.zip")):
    if len(linha) >= 2 and sem_acento(linha[1]) == "belem":
        cod_belem = linha[0]
        # há Belém em mais de um estado; confere pela UF nos estabelecimentos (PA) mais abaixo
        break
print(f"Código de Belém na tabela da Receita: {cod_belem}")

# ---------------------------------------------------------------- 2. filtra os bares
LISTA = os.path.join(PASTA_CNPJ, "bares_belem_cnpj.csv")
bares = []
zips = sorted(f for f in os.listdir(PASTA_CNPJ) if re.match(r"estabelecimentos\d*\.zip$", f, re.I))
if not zips:
    raise SystemExit(f"Nenhum Estabelecimentos*.zip em {PASTA_CNPJ}")
for z in zips:
    antes = len(bares)
    for c in linhas_zip(os.path.join(PASTA_CNPJ, z)):
        # layout: 0-2 CNPJ | 4 nome fantasia | 5 situação (02 = ativa) | 10 início | 11 CNAE principal |
        #         13 tipo logradouro | 14 logradouro | 15 número | 16 complemento | 17 bairro | 18 CEP | 19 UF | 20 município
        if len(c) < 21 or c[19] != "PA" or c[11] not in CNAES_BAR or c[5] != "02":
            continue
        if cod_belem and c[20] != cod_belem:
            continue
        bares.append({"cnpj": c[0] + c[1] + c[2], "nome": c[4].strip(), "cnae": c[11],
                      "inicio": c[10], "rua": f"{c[13]} {c[14]}".strip(), "numero": c[15].strip(),
                      "complemento": c[16].strip(), "bairro": c[17].strip(), "cep": re.sub(r"\D", "", c[18])})
    print(f"  {z}: {len(bares) - antes} bares ativos em Belém")
    if args.apagar_zips:
        os.remove(os.path.join(PASTA_CNPJ, z))
with open(LISTA, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(bares[0].keys()) if bares else ["cnpj"], delimiter=";")
    w.writeheader(); w.writerows(bares)
print(f"{len(bares)} bares ativos em Belém (lista completa em {LISTA})")

# ---------------------------------------------------------------- 3. coordenadas
cpc = [shape(s.__geo_interface__) for s in shapefile.Reader(shp=open(os.path.join(D, "cpc1", "CPC1.shp"), "rb")).shapes()]
area = unary_union([g.buffer(1e-5) for g in cpc]).buffer(-1e-5)
area_folga = area.buffer(0.003)                       # ~300 m de folga para erro de geocodificação na borda
cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}

def get_json(url, tentativas=3):
    for i in range(tentativas):
        try:
            with abrir(url, {}) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as e:
            if "404" in str(e):
                return None
            print(f"    falhou ({str(e)[:80]}); nova tentativa em {10 * (i + 1)} s")
            time.sleep(10 * (i + 1))
    return None

def nominatim(rua, numero, bairro, cep):
    chave = f"nom|{rua}|{numero}|{cep}"
    if chave in cache:
        return cache[chave]
    q = {"street": f"{numero} {rua}".strip() if numero not in ("", "SN", "S/N") else rua,
         "city": "Belém", "state": "Pará", "country": "Brasil", "format": "json", "limit": 1}
    if cep:
        q["postalcode"] = cep
    res = get_json("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(q))
    time.sleep(1.1)                                    # política de uso do Nominatim
    if not res:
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

dentro, fora, perdidos = [], 0, []
for i, b in enumerate(bares, 1):
    print(f"  [{i}/{len(bares)}] {b['nome'][:30]:30s} {b['rua'][:40]}, {b['numero']}")
    p, prec = nominatim(b["rua"], b["numero"], b["bairro"], b["cep"]), "endereço"
    if p is None and b["cep"]:
        p, prec = centro_cep(b["cep"]), "centro do CEP"
    linha = {"osm_id": b["cnpj"], "tipo": "cnpj", "nome": b["nome"] or "(bar sem nome fantasia)",
             "tag": CNAES_BAR[b["cnae"]], "endereco": f"{b['rua']}, {b['numero']} - {b['bairro']} - CEP {b['cep']}",
             "precisao": prec if p else "não localizado"}
    if p is None:
        perdidos.append(linha); continue
    linha["lat"], linha["lon"] = p
    if area_folga.contains(Point(p[1], p[0])):
        dentro.append(linha)
    else:
        fora += 1
    if i % 25 == 0:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"))
json.dump(cache, open(CACHE, "w", encoding="utf-8"))

campos = ["osm_id", "tipo", "lat", "lon", "nome", "tag", "endereco", "precisao"]
velho = os.path.join(OUT, "bruto", "bar_cnpj.csv")       # cópia antiga da limpeza: sai para valer a nova
if os.path.exists(velho):
    os.remove(velho)
with open(os.path.join(OUT, "bar_cnpj.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=campos); w.writeheader(); w.writerows(dentro)
with open(os.path.join(OUT, "bar_cnpj_nao_localizadas.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=[c for c in campos if c not in ("lat", "lon")], extrasaction="ignore")
    w.writeheader(); w.writerows(perdidos)
prec = {}
for x in dentro:
    prec[x["precisao"]] = prec.get(x["precisao"], 0) + 1
print(f"\nBares dentro do CPC I: {len(dentro)}  (precisão: {prec})")
print(f"Fora do CPC I: {fora}   Não localizados: {len(perdidos)} -> bar_cnpj_nao_localizadas.csv")
print(f"Fonte: Receita Federal, dados abertos do CNPJ ({mes}), CNAE 5611-2/04 e 5611-2/05, situação ativa.")
print("Agora rode:  python limpar_fatores.py   e   python gerar_conferencia.py")
