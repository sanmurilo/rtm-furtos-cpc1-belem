# Risk Terrain Modeling aplicado aos furtos na área do CPC I, Belém (PA)

Scripts, dados públicos e mapa interativo do artigo *Risk Terrain Modeling aplicado aos furtos
na área do CPC I, Belém (PA): um estudo de simulação com fatores de risco reais*.

**[Abrir o mapa interativo do terreno de risco](https://sanmurilo.github.io/rtm-furtos-cpc1-belem/)**:
clique numa célula de 50 m para ver o risco relativo composto, os fatores que a expõem, o bairro e
as coordenadas.

> **Estudo de simulação.** A área do CPC I, os bairros, os fatores de risco e o total anual de furtos
> (18.291, painel da SEGUP/PA) são reais. A localização de cada furto e o trecho mal iluminado são
> **simulados**. O mapa mostra o que o método entrega, não o risco real de furto em cada lugar.

Todo o fluxo roda por script: os fatores de risco são baixados de bases públicas, limpos com
critérios documentados e analisados com a Modelagem do Terreno de Risco (RTM). Com os mesmos dados e
a mesma semente (2026), os resultados do artigo são reproduzidos exatamente.

## Como reproduzir

```
python -m pip install -r requirements.txt
python registrar_versoes.py          # registra o ambiente em versoes_ambiente.txt
```

Os dados já tratados estão em `dados/`, então é possível ir direto ao passo 9. Para refazer tudo
desde as fontes, siga a ordem (detalhes em `LEIA-ME.txt`):

| Passo | Script | O que faz |
|---|---|---|
| 1 | `baixar_paradas_osm.py` | Paradas de ônibus e vias principais (OpenStreetMap) |
| 2 | `baixar_fatores_osm.py` | Farmácias, escolas, feiras e mercados, praças (OpenStreetMap) |
| 3 | `baixar_agencias_bcb.py` | Agências bancárias (Banco Central), com geocodificação |
| 4 | `baixar_bares_cnpj.py` | Bares ativos (CNPJ da Receita Federal, CNAE 5611-2/04 e 5611-2/05) |
| 5 | `geocodificar_manuais.py` | Coordenadas das feiras e praças incluídas à mão |
| 6 | `limpar_fatores.py` | Limpeza, agrupamentos e polos de bares (critérios no início do script) |
| 7 | `gerar_conferencia.py` | Mapa e planilha para conferir os pontos |
| 8 | `fluxograma_metodologia.py` | Figura 1, fluxograma das etapas |
| 8b | `Figura2_Mapa_CPC_I_script.py` | Figura 2, mapa da área |
| 9 | `rtm_cpc1_simulacao.py` | Simulação, modelo RTM, validação, Figuras 3 a 5 e `saida_rtm/mapa_dados.json` |
| 10 | `rtm_robustez_sementes.py` | 100 repetições da simulação (Tabela 2), cerca de 25 minutos |
| 11 | `gerar_mapa_web.py` | Mapa interativo em `docs/index.html` (publicado pelo GitHub Pages) |

Exemplo, a partir da pasta do repositório:

```
python rtm_cpc1_simulacao.py dados saida_rtm
python gerar_mapa_web.py saida_rtm docs
```

## Parâmetros principais

- Grade de 50 m × 50 m em SIRGAS 2000 / UTM 22S (EPSG:31982), 38.687 células
- Raios de influência de 50 a 300 m (escolha por AIC)
- Regressão de Poisson com LASSO, validação cruzada em 5 dobras de blocos espaciais de 1 km e regra de 1 erro-padrão
- Polos de bares: 3 ou mais bares em 200 m; farmácias, escolas e feiras agrupadas a 100, 150 e 200 m
- Validação: captura e PAI nos 10% de células de maior risco, comparação com mapa de calor (kernel gaussiano, h = 150 m) e Monte Carlo com 999 sorteios
- Sementes do gerador pseudoaleatório: 2026 (repetição de referência) e 1 a 100 (robustez)

## Dados

| Dado | Fonte | Neste repositório |
|---|---|---|
| Limites dos bairros | IBGE, Censo Demográfico 2022 | `dados/bairros/` |
| Área do CPC I | elaborada pelo autor a partir dos bairros do IBGE | `dados/cpc1/` |
| Paradas, farmácias, escolas, feiras, praças e vias | OpenStreetMap | `dados/osm/` |
| Agências bancárias | Banco Central do Brasil | `dados/osm/fatores/agencia_bancaria_bcb.csv` |
| Polos de bares | Receita Federal (CNPJ) | `dados/osm/fatores/bar_cnpj.csv`, **só coordenadas e número de bares** |
| Pontos removidos na limpeza | — | `dados/osm/fatores/removidos.csv` |
| Total anual de furtos no CPC I | Painel de transparência da SEGUP/PA | 18.291 (usado na calibração) |
| Boletins de ocorrência | SEGUP/PA | **não usados nem incluídos** |

Os nomes, endereços e CNPJ dos bares não são publicados: parte dos estabelecimentos é de
microempreendedores individuais, cujo cadastro traz dados de pessoas físicas. O script
`baixar_bares_cnpj.py` refaz a base completa a partir dos dados abertos da Receita Federal.

## Licenças

- Código: MIT (arquivo `LICENSE`).
- Dados derivados do OpenStreetMap: © OpenStreetMap contributors, licença ODbL 1.0
  (exige citar a fonte e manter a mesma licença em bases derivadas).
- Dados da Receita Federal, do Banco Central e do IBGE: dados públicos; citar a fonte.

## Como citar

Veja `CITATION.cff`. [Acrescentar o DOI do Zenodo e a referência do artigo após a publicação.]
