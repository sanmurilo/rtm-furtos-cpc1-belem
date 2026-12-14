# Fontes dos fatores de risco — área do CPC I (Belém-PA)

Estratégia: OpenStreetMap (OSM) para começar já, fonte oficial para conferir ou substituir.
Arquivos finais em dados/osm/fatores/<fator>.csv (colunas mínimas: lat, lon). O rtm_cpc1_simulacao.py
usa automaticamente o arquivo que existir.

| Fator | Rápido (já) | Oficial / melhor | Observação |
|---|---|---|---|
| Parada de ônibus | OSM (feito: 327 paradas) | SEMOB, cadastro de paradas ou GTFS (pedido por LAI) | Conferir amostra em campo |
| Bar | OSM amenity=bar/pub/nightclub | Receita Federal, dados abertos do CNPJ: CNAE 5611-2/02 e 5611-2/05, situação ativa, município Belém | CNPJ vem com endereço/CEP, sem coordenada: precisa geocodificar |
| Farmácia | OSM amenity=pharmacy | CNPJ: CNAE 4771-7/01, 4771-7/02, 4771-7/03 | Idem |
| Escola | OSM amenity=school | INEP, Catálogo de Escolas (coordenadas do Censo Escolar); em Python: pacote geobr, read_schools() | O script baixa sozinho se o geobr estiver instalado |
| Agência bancária | OSM amenity=bank | Banco Central, relação de agências (dados abertos, com endereço) | Precisa geocodificar |
| Feira ou mercado | OSM amenity=marketplace | SEDCON/Prefeitura: lista oficial de feiras e mercados municipais (pedido por LAI) | A imprensa cita cerca de 18 mercados e 32 a 39 feiras em Belém; lista curta, dá para marcar à mão no QGIS |
| Trecho mal iluminado | OSM highway=street_lamp (provavelmente muito incompleto) | Cadastro georreferenciado do parque de iluminação pública (Prefeitura/SEURB e concessionária da PPP, consórcio Luz de Belém), pedido por LAI | Alternativa: levantamento de campo nos corredores, à noite, marcando pontos escuros no celular (app QField ou similar) |
| Praça | OSM leisure=park, place=square | Prefeitura (cadastro de praças) | — |

## Pedidos por Lei de Acesso à Informação (Lei 12.527/2011)

**Prefeitura de Belém (SEURB/iluminação pública)**
Solicito, para fins de pesquisa acadêmica, o cadastro georreferenciado dos pontos de iluminação
pública dos bairros [listar os 27 bairros do CPC I], com coordenadas, tipo de lâmpada e situação
(ativo/apagado), em formato aberto (CSV, shapefile ou planilha), e, se houver, o registro de
reclamações de lâmpadas apagadas de 2025 com endereço e data.

**Prefeitura de Belém (SEDCON — feiras e mercados)**
Solicito a relação das feiras livres e mercados municipais de Belém, com endereço (ou coordenadas),
bairro, dias e horários de funcionamento, em formato aberto.

**Prefeitura de Belém (SEMOB — transporte)**
Solicito o cadastro das paradas de ônibus do município (coordenadas e linhas atendidas) e, se existir,
o arquivo GTFS do sistema de transporte coletivo, em formato aberto.

Na Metodologia, cite cada fonte e a data de extração; registre que o OSM foi conferido com a fonte
oficial (ou explique por que não foi possível).
