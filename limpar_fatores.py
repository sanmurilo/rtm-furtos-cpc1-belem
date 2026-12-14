#!/usr/bin/env python3
"""
ARTIGO: seção 3.4 e Quadro 1 (limpeza e agrupamento dos fatores: farmácias a 100 m, escolas a 150 m, polos de bares); Figura 1, caixa 2.
Limpa os fatores baixados do OpenStreetMap (baixar_fatores_osm.py) antes da modelagem.

Uso (na pasta D:\\Artigo_pmpa\\RTM):   python limpar_fatores.py

- Guarda os arquivos originais em dados/osm/fatores/bruto/ (só na primeira vez).
- Reescreve os CSVs limpos em dados/osm/fatores/ (são esses que a simulação usa).
- Lista tudo o que foi removido, com o motivo, em dados/osm/fatores/removidos.csv,
  para você conferir e, se discordar, devolver o ponto ao CSV.

Regras (ajuste as listas abaixo se precisar):
- praca: fica só o que tem nome de praça, largo, parque, bosque ou jardim (ou place=square);
  áreas sem nome e objetos marcados por engano (árvores, lojas) saem.
- feira_mercado: fica só feira, mercado, complexo, Ver-o-Peso ou CEASA; saem mercadinhos,
  supermercados e marcações erradas.
- bar: sai o que, pelo nome, é claramente outro tipo de comércio (açaí, lanchonete, padaria).
- praca (critério de RELEVÂNCIA): só ficam as praças e parques da lista PRACAS_REFERENCIA abaixo
  (praças históricas, turísticas ou de grande porte, conhecidas na cidade). Edite a lista à vontade.
- farmacia: farmácias a menos de RAIO_AGRUPAR_FARMACIA metros umas das outras viram UM ponto de
  referência (o centro do grupo), para que um quarteirão com 4 farmácias não conte como 4.
- feira_mercado: feiras/mercados a menos de RAIO_AGRUPAR["feira_mercado"] metros viram UM ponto
  (ex.: Mercado Público da Pedreira I e II; Feira e Mercado da Terra Firme).
- escola: saem cursos livres (reforço, informática, idiomas, autoescola); escolas a menos de
  RAIO_AGRUPAR["escola"] metros viram UM ponto de referência.
- agencia_bancaria (OSM): se existir agencia_bancaria_bcb.csv (Banco Central), a versão do OSM sai
  (fica só em bruto/), para a agência não contar duas vezes.
- bar: se existir bar_cnpj.csv (Receita Federal), a versão do OSM sai. Bares a menos de
  RAIO_AGRUPAR["bar"] metros (mesmo endereço ou mesma esquina) viram um ponto. O raio é pequeno de
  propósito: o fator é medido por DENSIDADE (2 ou mais bares em 200 m), e juntar bares próximos
  apagaria justamente os aglomerados que o modelo procura.
- bar_cnpj (Receita): o fator vira POLO DE BARES (veja POLO_BARES): só entram os lugares com
  pelo menos 3 bares num raio de 200 m, cada um como um ponto no centro do polo (coluna 'n' = nº
  de bares). Bares isolados saem. Coordenadas genéricas (o mesmo ponto devolvido
  para 5+ endereços diferentes, em geral o centro da cidade) são removidas.
- poste_iluminacao: sai da análise (o OSM tem poucas dezenas de postes contra ~90 mil reais).
- Pontos que faltam no OSM: escreva em <fator>_manuais.csv (praca -> pracas_manuais.csv,
  feira_mercado -> feiras_manuais.csv), colunas nome;referencia;lat;lon. Linhas sem lat/lon são
  ignoradas; pegue a coordenada clicando no mapa_conferencia.html.
- Em todos: pontos repetidos a menos de 15 m um do outro viram um só.
"""
import os, re, csv, shutil, sys, math

D = sys.argv[1] if len(sys.argv) > 1 else "dados"
PASTA = os.path.join(D, "osm", "fatores")
BRUTO = os.path.join(PASTA, "bruto")
os.makedirs(BRUTO, exist_ok=True)

# ---------------------------------------------------------------- critérios editáveis
# Praças e parques de referência em Belém (área do CPC I). Escreva parte do nome, sem acento ou com.
PRACAS_REFERENCIA = [
    "praça da república", "praça batista campos", "praça brasil", "praça do operário",
    "praça dom pedro", "praça dom frei caetano brandão", "praça siqueira campos",
    "praça maestro waldemar henrique", "praça da bandeira", "praça justo che",   # Chermont/Chemont
    "praça das mercês", "praça do carmo", "praça felipe patroni", "praça princesa isabel",
    "praça barão do rio branco", "praça presidente kennedy", "praça pedro teixeira",
    "praça do arsenal", "praça da leitura", "praça magalhães",
    "bosque rodrigues alves", "mangal das garças", "parque estadual do utinga",
    "parque zoobotânico do museu", "parque da residência", "parque da cidade",
    "portal da amazônia", "porto futuro", "ver-o-rio", "largo do rosário",
    "praça do marex", "dom mário",                 # Praça Dom Mário Miranda de Villas Boas (Praça do Marex)
]
# Praças que não estão no OpenStreetMap: escreva em dados/osm/fatores/pracas_manuais.csv
# (colunas: nome;lat;lon). Para pegar a coordenada, clique no lugar no mapa_conferencia.html.
RAIO_AGRUPAR = {"farmacia": 100, "feira_mercado": 200, "escola": 150, "bar": 30}    # metros; pontos mais próximos viram um só
MANUAIS = {"praca": "pracas_manuais.csv", "feira_mercado": "feiras_manuais.csv"}
COM_PESO = {"bar_cnpj"}
# POLOS DE BARES: em vez de usar cada bar, o modelo usa só os lugares onde os bares se concentram.
# Agrupamento compacto (sem encadear): todos os bares de um polo ficam a menos de 'raio' m do centro.
# Só vira polo o grupo com pelo menos 'minimo' bares; bares isolados saem (ficam em removidos.csv).
POLO_BARES = {"raio": 200, "minimo": 3}   # agrupados guardam na coluna 'n' quantos estabelecimentos há no ponto
DESCARTAR = {"poste_iluminacao": "OSM incompleto (poucos postes mapeados); usar o cadastro da prefeitura"}

REGRAS = {
    "praca": dict(manter="|".join(re.escape(p) for p in PRACAS_REFERENCIA), tags_sempre=(),
                  remover=None, exigir_nome=True),
    "feira_mercado": dict(manter=r"feira|mercado|complexo|ver[- ]o[- ]peso|ceasa", tags_sempre=(),
                          remover=r"mercadinho|supermercado|minimercado|mini ?box|engenharia", exigir_nome=True),
    "escola": dict(manter=None, tags_sempre=(), exigir_nome=False,
                   remover=r"refor[çc]o|curso|inform[aá]tica|idioma|ingl[eê]s|auto ?escola|\bcfc\b|concurso"),
    "bar_cnpj": dict(manter=None, tags_sempre=(), remover=None, exigir_nome=False),
    "bar": dict(manter=None, tags_sempre=(), remover=r"a[çc]a[íi]|lanchonete|padaria|pizzaria|sorveteria",
                exigir_nome=False),
}

def dist_m(a, b):
    dy = (float(a["lat"]) - float(b["lat"])) * 111320
    dx = (float(a["lon"]) - float(b["lon"])) * 111320 * math.cos(math.radians(float(a["lat"])))
    return math.hypot(dx, dy)

removidos = []
for arq in sorted(os.listdir(PASTA)):
    if not arq.endswith(".csv") or arq == "removidos.csv" or arq.endswith("_manuais.csv") or "nao_localizadas" in arq:
        continue
    nome_f = arq[:-4]
    orig = os.path.join(BRUTO, arq)
    if not os.path.exists(orig):
        shutil.copy2(os.path.join(PASTA, arq), orig)
    motivo_fora = DESCARTAR.get(nome_f)
    if nome_f == "agencia_bancaria" and os.path.exists(os.path.join(PASTA, "agencia_bancaria_bcb.csv")):
        motivo_fora = "substituída pelo cadastro do Banco Central (agencia_bancaria_bcb.csv)"
    if nome_f == "bar" and os.path.exists(os.path.join(PASTA, "bar_cnpj.csv")):
        motivo_fora = "substituído pelo cadastro de CNPJ da Receita Federal (bar_cnpj.csv)"
    if motivo_fora:
        os.remove(os.path.join(PASTA, arq))          # o original continua em bruto/
        print(f"{nome_f:18s} retirado da análise: {motivo_fora}")
        continue
    with open(orig, encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    campos = list(linhas[0].keys()) if linhas else ["osm_id", "tipo", "lat", "lon", "nome", "tag"]
    regra = REGRAS.get(nome_f)
    mantidos = []
    # coordenada genérica: quando o endereço não é achado, alguns serviços devolvem o centro da cidade.
    # Se a MESMA coordenada aparece para 5 ou mais endereços diferentes, ela não localiza nenhum deles.
    if "endereco" in campos:
        from collections import Counter
        rep = Counter((r["lat"][:8], r["lon"][:8]) for r in linhas)
        genericas = {k for k, n in rep.items() if n >= 5 and
                     len({r["endereco"].split(" - ")[0] for r in linhas if (r["lat"][:8], r["lon"][:8]) == k}) >= 5}
    else:
        genericas = set()
    for r in linhas:
        nome = (r.get("nome") or "").strip().lower()
        motivo = None
        if regra:
            if regra["remover"] and nome and re.search(regra["remover"], nome):
                motivo = "nome indica outro tipo de lugar"
            elif r.get("tag") in regra["tags_sempre"]:
                pass
            elif regra["exigir_nome"] and not nome:
                motivo = "sem nome"
            elif regra["manter"] and not re.search(regra["manter"], nome):
                motivo = ("fora da lista de praças de referência" if nome_f == "praca"
                          else "nome não corresponde ao fator")
        if motivo is None and genericas and (r["lat"][:8], r["lon"][:8]) in genericas:
            motivo = "coordenada genérica (centro da cidade): endereço não localizado"
        if motivo is None and nome_f not in COM_PESO and any(dist_m(r, m) < 15 for m in mantidos):
            motivo = "duplicado (< 15 m)"
        if motivo:
            removidos.append({"fator": nome_f, "motivo": motivo, **{k: r.get(k, "") for k in ("osm_id", "lat", "lon", "nome", "tag")}})
        else:
            mantidos.append(r)
    if nome_f == "praca":
        # partes da mesma praça (mesmo nome, até 300 m) viram um ponto só
        unidas = []
        for r in mantidos:
            par = next((u for u in unidas if u["nome"].strip().lower() == r["nome"].strip().lower()
                        and dist_m(u, r) < 300), None)
            if par:
                par["_n"] += 1
                par["lat"] = (float(par["lat"]) * (par["_n"] - 1) + float(r["lat"])) / par["_n"]
                par["lon"] = (float(par["lon"]) * (par["_n"] - 1) + float(r["lon"])) / par["_n"]
                removidos.append({"fator": nome_f, "motivo": "parte da mesma praça (unida)",
                                  **{k: r.get(k, "") for k in ("osm_id", "lat", "lon", "nome", "tag")}})
            else:
                unidas.append({**r, "_n": 1})
        mantidos = [{k: v for k, v in u.items() if k != "_n"} for u in unidas]
    manual = os.path.join(PASTA, MANUAIS.get(nome_f, f"{nome_f}_manuais.csv"))
    if os.path.exists(manual):
        n_man = 0
        with open(manual, encoding="utf-8-sig") as f:
            amostra = f.read(2000); f.seek(0)
            for m in csv.DictReader(f, delimiter=";" if ";" in amostra else ","):
                lat, lon = (m.get("lat") or "").strip(), (m.get("lon") or "").strip()
                if lat and lon:
                    mantidos.append({**{c: "" for c in campos}, "osm_id": "manual", "tipo": "manual",
                                     "lat": lat.replace(",", "."), "lon": lon.replace(",", "."),
                                     "nome": m.get("nome", ""), "tag": "incluído manualmente"})
                    n_man += 1
        print(f"  + {n_man} ponto(s) manuais de {os.path.basename(manual)}")
    if nome_f == "bar_cnpj" and POLO_BARES:
        R, MIN = POLO_BARES["raio"], POLO_BARES["minimo"]
        resto, polos = list(mantidos), []
        while resto:
            viz = [[y for y in resto if dist_m(x, y) < R] for x in resto]
            i = max(range(len(resto)), key=lambda k: len(viz[k]))      # bar com mais vizinhos = centro do polo
            membros = viz[i]
            ids = {id(y) for y in membros}
            resto = [y for y in resto if id(y) not in ids]
            polos.append(membros)
        mantidos = []
        for g in polos:
            if len(g) >= MIN:
                nomes = " / ".join(dict.fromkeys(x["nome"] for x in g))
                mantidos.append({**g[0], "lat": sum(float(x["lat"]) for x in g) / len(g),
                                 "lon": sum(float(x["lon"]) for x in g) / len(g), "n": len(g),
                                 "nome": f"Polo de {len(g)} bares: {nomes}", "tag": "polo_de_bares",
                                 "osm_id": "polo", "precisao": "centro do polo"})
            motivo = (f"agrupado no polo de bares (< {R} m)" if len(g) >= MIN
                      else f"bar fora de polo (grupo de {len(g)}; polo exige {MIN}+ em {R} m)")
            for x in g:
                removidos.append({"fator": nome_f, "motivo": motivo,
                                  **{k: x.get(k, "") for k in ("osm_id", "lat", "lon", "nome", "tag")}})
        print(f"  polos de bares: {len(mantidos)} polos reúnem {sum(p['n'] for p in mantidos)} bares")
    raio = RAIO_AGRUPAR.get(nome_f)
    if raio:
        grupos = []                                   # agrupamento simples por proximidade (encadeado)
        for r in mantidos:
            perto = [g for g in grupos if any(dist_m(r, x) < raio for x in g)]
            if perto:
                g0 = perto[0]
                for g in perto[1:]:
                    g0.extend(g); grupos.remove(g)
                g0.append(r)
            else:
                grupos.append([r])
        novos = []
        for g in grupos:
            if len(g) == 1:
                if nome_f in COM_PESO:
                    g[0]["n"] = int(g[0].get("n") or 1)
                novos.append(g[0]); continue
            ref = dict(g[0])
            ref["lat"] = sum(float(x["lat"]) for x in g) / len(g)
            ref["lon"] = sum(float(x["lon"]) for x in g) / len(g)
            nomes = " / ".join(dict.fromkeys(x["nome"] or "(sem nome)" for x in g))
            ref["nome"] = ({"farmacia": f"Grupo de {len(g)} farmácias: ", "escola": f"Grupo de {len(g)} escolas: ",
                           "bar": f"Grupo de {len(g)} bares: ", "bar_cnpj": f"Grupo de {len(g)} bares: "}
                          .get(nome_f, "") + nomes)
            ref["tag"] = f"agrupado_{raio}m"
            if nome_f in COM_PESO:
                ref["n"] = sum(int(x.get("n") or 1) for x in g)
                ref["nome"] = f"{ref['n']} bares: " + nomes
            novos.append(ref)
            for x in g:
                removidos.append({"fator": nome_f, "motivo": f"agrupado (< {raio} m) num ponto de referência",
                                  **{k: x.get(k, "") for k in ("osm_id", "lat", "lon", "nome", "tag")}})
        mantidos = novos
    with open(os.path.join(PASTA, arq), "w", newline="", encoding="utf-8") as f:
        if nome_f in COM_PESO and "n" not in campos:
            campos = campos + ["n"]
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore"); w.writeheader(); w.writerows(mantidos)
    print(f"{nome_f:18s} bruto {len(linhas):4d}  ->  limpo {len(mantidos):4d}")

with open(os.path.join(PASTA, "removidos.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["fator", "motivo", "osm_id", "lat", "lon", "nome", "tag"])
    w.writeheader(); w.writerows(removidos)
print(f"{len(removidos)} pontos removidos; confira em {os.path.join(PASTA, 'removidos.csv')}")
