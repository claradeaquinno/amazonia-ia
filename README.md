# Amazônia IA

Aplicação web para acompanhar mudanças na Amazônia brasileira. Ela faz três coisas:

1. **Compara imagens de satélite** de duas datas e mostra onde a vegetação mudou.
2. **Prevê o risco** de desmatamento, garimpo e queimadas para os próximos 6 meses, em células de 5 km, com redes neurais (MLP) e LightGBM.
3. **Explica os resultados** com um assistente de IA (Gemini).

> As previsões indicam **onde os alertas do DETER tendem a aparecer**. Elas não confirmam desmatamento, garimpo ou queimada, e a precisão dos alertas é baixa mesmo onde o modelo foi validado.

---

## Sumário

- [Como rodar](#como-rodar)
- [Estrutura do projeto](#estrutura-do-projeto)
- [O aplicativo](#o-aplicativo)
- [Os modelos de previsão, passo a passo](#os-modelos-de-previsão-passo-a-passo)
  - [1. Grade de células de 5 km](#1-grade-de-células-de-5-km)
  - [2. Rótulos: os alertas do DETER](#2-rótulos-os-alertas-do-deter)
  - [3. Alvo: o que o modelo tenta prever](#3-alvo-o-que-o-modelo-tenta-prever)
  - [4. Features](#4-features)
  - [5. Divisão no tempo](#5-divisão-no-tempo)
  - [6. Modelos](#6-modelos)
  - [7. Experimentos e decisões](#7-experimentos-e-decisões)
  - [8. Resultados no teste](#8-resultados-no-teste)
  - [9. Previsão para toda a Amazônia](#9-previsão-para-toda-a-amazônia)
- [Atualizar as previsões](#atualizar-as-previsões)
- [Limitações](#limitações)
- [Fontes de dados](#fontes-de-dados)

---

## Como rodar

Requer Python 3.12.

```powershell
git clone git@github.com:claradeaquinno/amazonia-ia.git
cd amazonia-ia
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Crie um arquivo `.env` na raiz com a chave do Gemini (só o assistente precisa dela):

```
GEMINI_API_KEY=sua_chave
GEMINI_MODELO=gemini-3.6-flash
```

Inicie o app:

```powershell
python app.py
```

e abra `http://localhost:5001` (ou a porta definida em `PORT`).

Os modelos treinados (`modelos/`) e as previsões prontas (`previsoes/`) já vêm no repositório. Para **treinar** ou **gerar previsões novas**, instale também as dependências dos modelos:

```powershell
pip install -r requirements-modelos.txt
```

Esses scripts precisam da pasta `dados/`, que não está no repositório (veja [Atualizar as previsões](#atualizar-as-previsões)).

---

## Estrutura do projeto

```
amazonia-ia/
├── app.py                  # servidor Flask: rotas do app
├── buscar_satelite.py      # baixa imagens do NASA GIBS (HLS/Sentinel-2)
├── templates/index.html    # página única do app
├── static/                 # JS, CSS, contorno da Amazônia, imagens
├── database/               # histórico das análises (SQLite, não versionado)
├── modelos/                # modelos treinados (MLP e LightGBM) + meta.json
├── previsoes/              # risco atual por célula, lido pelo app
├── dados/                  # dados brutos e tabelas (não versionado)
├── requirements.txt        # dependências do app
├── requirements-modelos.txt# dependências para treinar e gerar previsões
└── *.py                    # pipeline dos modelos (ver abaixo)
```

---

## O aplicativo

| Rota | O que faz |
|---|---|
| `GET /` | Página principal |
| `POST /capturar` | Baixa uma imagem de satélite do NASA GIBS para uma área e data |
| `POST /analisar` | Compara duas imagens pixel a pixel e gera mapa de diferença, percentual de mudança e interpretação |
| `GET /historico` | Lista as análises salvas no SQLite |
| `POST /previsoes` | Devolve o risco das células de uma área, por evento e por modelo |
| `POST /perguntar` | Assistente Gemini, com limite de perguntas por minuto por IP |

**Comparação de imagens.** As duas imagens são alinhadas no mesmo tamanho e subtraídas pixel a pixel. Um pixel conta como "mudou" quando a diferença média nos canais passa de 25. O resultado é uma medida visual: nuvem, sombra, estação do ano e cultivo também mudam a imagem.

**Previsões.** O usuário marca uma área no mapa e escolhe o modelo (MLP, LightGBM ou persistência). Cada célula recebe um nível:

- **Alerta estrito:** está entre as 0,5% de maior risco do seu estado no mês.
- **Alerta amplo:** está entre as 5% de maior risco.

Cada estado traz um aviso com o desempenho medido ali, ou "sem avaliação" quando há poucos eventos.

---

## Os modelos de previsão, passo a passo

O trabalho foi feito em etapas, sempre com a mesma regra: **o teste só é lido no fim**, e os critérios de aceite são fixados antes de rodar.

| Etapa | Evento | Onde foi treinado |
|---|---|---|
| 1 | Desmatamento | Rondônia (RO) |
| 2 | Queimadas | Rondônia (RO) |
| 3 | Garimpo | Pará (PA) |
| 4 | Previsão | Todo o bioma Amazônia, com os modelos acima |

### 1. Grade de células de 5 km

`grade.py` divide o território em células quadradas de **5 × 5 km**, na projeção Albers do Brasil (grade `albers-nacional-5km-v1`). Rondônia tem **9.513 células**; o bioma Amazônia inteiro, **168.334**. Todas as etapas usam a mesma grade, então cada célula tem o mesmo identificador em qualquer tabela.

### 2. Rótulos: os alertas do DETER

`rotulos.py` cruza os polígonos de alerta do **DETER** (INPE) com a grade e soma a área alertada por **célula e mês**. Cada evento usa classes diferentes do DETER:

| Evento | Classes do DETER |
|---|---|
| Desmatamento | `DESMATAMENTO_CR`, `DESMATAMENTO_VEG`, `MINERACAO` |
| Garimpo | `MINERACAO` |
| Queimadas | `CICATRIZ_DE_QUEIMADA` |

`rotulos_classes.py`, `rotulos_garimpo.py` e `rotulos_amazonia.py` repetem o processo para as outras classes e estados.

### 3. Alvo: o que o modelo tenta prever

`montar_alvo.py` cria uma linha por **(célula, mês de referência)**. O alvo vale **1** quando a célula soma **pelo menos 0,10 km²** de alertas nos **6 meses seguintes**.

Em RO são 998.865 linhas (2017-07 a 2026-03). A taxa de positivos caiu muito com o tempo: 12,7% em 2019 e 1,6% em 2026.

### 4. Features

`features.py` calcula **13 features** por célula e mês, usando só meses anteriores ou iguais ao mês de referência:

| Grupo | Features |
|---|---|
| Histórico da célula | área alertada em 1, 3, 6 e 12 meses; meses com alerta em 12 meses; meses desde o último alerta |
| Sazonalidade | seno e cosseno do mês |
| Vizinhança | área nos vizinhos do 1º anel (6 e 12 meses), vizinhos ativos, área no 2º anel, número de vizinhos |

Queimadas e garimpo usam as mesmas 13 features, calculadas sobre o histórico do próprio evento (`features_queimada.py`, `features_garimpo.py`).

### 5. Divisão no tempo

`divisao.py` separa os dados por data, nunca aleatoriamente:

| Parte | Meses de referência |
|---|---|
| Treino | até 2021-12 |
| Validação | 2022-07 a 2023-06 |
| Teste | 2024-01 a 2026-03 |

Entre cada parte há uma **purga de 6 meses**: como o alvo olha 6 meses à frente, sem a purga o treino veria o futuro da validação.

### 6. Modelos

Todos os modelos recebem as mesmas 13 features.

| Modelo | Descrição |
|---|---|
| **Persistência** | Referência sem IA: repete o histórico de alertas da célula |
| **Regressão logística** | Modelo linear (scikit-learn) |
| **LightGBM** | Árvores de decisão com *boosting*, parada antecipada na validação |
| **MLP** | Rede neural em PyTorch |

**A rede neural (MLP):**

```
13 features → 64 neurônios (ReLU, dropout 0,1) → 32 neurônios (ReLU, dropout 0,1) → 1 saída (logit)
```

- Treinada com Adam (taxa de aprendizado 0,001), lotes de 4.096 linhas, até 60 épocas e parada antecipada após 8 épocas sem melhora na validação.
- As áreas passam por `log(1 + x)` e depois por padronização.
- São treinadas **5 redes** com sementes diferentes (0 a 4), e a previsão é a média delas.

Os modelos salvos ficam em `modelos/`:

```
modelos/
├── mlp_desmatamento_ro/    # 5 redes (.pt), scaler.npz, meta.json
├── mlp_queimada_ro/
├── mlp_garimpo_pa/
├── lgbm_desmatamento_ro/   # model.txt, meta.json
├── lgbm_queimada_ro/
└── lgbm_garimpo_pa/
```

O `meta.json` de cada modelo diz quais features, transformações e arquitetura foram usadas.

### 7. Experimentos e decisões

Testados **só na validação**, antes de olhar o teste:

| Experimento | Script | Decisão |
|---|---|---|
| Features dinâmicas (janela de 24 meses, recência) | `comparar_features.py` | Rejeitado: piorou uma das duas dobras |
| Dados do PRODES | `comparar_prodes.py`, `comparar_prodes_blocos.py` | Rejeitado: ganho pequeno que some em células nunca vistas |
| Retreino contínuo (*walk-forward*) | `walk_forward.py` | Rejeitado: diferença de ±0,4 ponto |
| Curva de aprendizado | `curva_aprendizado.py` | Mais dados de treino quase não ajudam |

Logística, LightGBM e MLP ficaram **empatados**: os intervalos de confiança se sobrepõem.

### 8. Resultados no teste

**Desmatamento em RO** (`fechar_etapa1.py`), ranking dentro de cada mês, 2024-01 a 2026-03:

| | Persistência | Logística | LightGBM | MLP |
|---|---|---|---|---|
| Top 1%: precisão | 34,0% | 43,0% | 44,2% | 44,1% |
| Top 5%: precisão | 14,8% | 19,9% | 20,6% | 20,8% |
| Top 5%: área desmatada encontrada | 40,6% | 53,8% | 55,4% | 56,0% |

No top 1%, o MLP acerta **19 vezes mais que o acaso**. O critério fixado antes (top 1% ≥ 45% e top 5% ≥ 25%) **não foi atingido** no ranking por mês.

**Garimpo no PA** (`fechar_garimpo.py`): **atende** os critérios. No top 5%, o MLP encontra 83% dos eventos, contra 42% da persistência.

**Queimadas em RO** (`fechar_queimada.py`): **não atende** os critérios. O MLP empata com a persistência (25% dos eventos no top 5%). Ganhou em 2024 e perdeu em 2025–26.

**Calibração.** Como a taxa de desmatamento caiu depois do treino, as probabilidades saem cerca de **2 vezes maiores que a realidade**. Ajustar com os últimos 12 meses corrige isso (`avaliacao.py`), mas o app mostra a probabilidade sem ajuste. Use-a para **comparar áreas**, não como porcentagem exata.

### 9. Previsão para toda a Amazônia

`risco_amazonia.py` aplica os modelos congelados a todas as células do bioma Amazônia e grava:

- `previsoes/risco_atual.npz`: nível, percentil e probabilidade de cada célula, por evento e modelo
- `previsoes/avisos.json`: desempenho medido em cada estado, por modelo

O aviso de cada estado segue uma regra fixada antes:

| Situação | Aviso |
|---|---|
| Menos de 100 eventos no teste | sem avaliação |
| Encontra pelo menos 10 pontos a mais de eventos que a persistência no top 5% | supera a persistência |
| Caso contrário | não supera a persistência |

Fora de RO e PA, os modelos são aplicados **sem retreino**.

**Previsão atual:** dados até **outubro de 2026**, risco para **novembro de 2026 a abril de 2027**.

---

## Atualizar as previsões

Os modelos não têm data de validade, mas as previsões sim. Para avançar um mês:

1. Baixe o DETER atualizado do TerraBrasilis para `dados/deter/`.
2. Refaça os rótulos: `python rotulos_amazonia.py`
3. Mude `ATUAL` em `risco_amazonia.py` para o último mês com dados.
4. Gere as previsões: `python risco_amazonia.py`
5. Faça commit de `previsoes/`.

Para retreinar os modelos: `salvar_modelo_mlp.py`, `salvar_modelos_extra.py` e `salvar_lightgbm.py`.

Para testar só a interface, sem os dados completos: `python gerar_risco_teste_ui.py` (gera dados de exemplo de RO e PA; não sobrescreve previsões reais sem `--forcar`).

Recomendação: atualizar as previsões **todo mês** e avaliar um novo treino **uma vez por ano**.

---

## Limitações

- O alvo são **alertas do DETER**, não o desmatamento confirmado.
- Os modelos foram treinados com dados **até 2021-12** e podem perder qualidade com o tempo.
- Fora de RO e PA, o desempenho é extrapolado; leia o aviso de cada estado.
- O modelo de queimadas **não passou** nos critérios de aceite.
- O app não avisa quando a previsão vence: ele mostra os mesmos dados até alguém atualizar `previsoes/`.

---

## Fontes de dados

| Dado | Fonte |
|---|---|
| Alertas de desmatamento, garimpo e queimadas | [DETER / INPE — TerraBrasilis](https://terrabrasilis.dpi.inpe.br) |
| Desmatamento anual | [PRODES / INPE](https://terrabrasilis.dpi.inpe.br) |
| Limite do bioma e dos estados | IBGE, via [geobr](https://github.com/ipeaGIT/geobr) |
| Imagens de satélite | [NASA GIBS](https://gibs.earthdata.nasa.gov) (HLS / Sentinel-2) |
| Assistente | Google Gemini |
