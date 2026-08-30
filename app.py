from pathlib import Path
import os
import uuid
import sqlite3
from datetime import datetime

import requests
import numpy as np

from PIL import Image, ImageEnhance, UnidentifiedImageError
from flask import Flask, render_template, request, jsonify
from werkzeug.utils import secure_filename
from dotenv import load_dotenv


# =========================================================
# CONFIGURAÇÃO DAS PASTAS
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

# Pasta principal do projeto
PROJETO_DIR = BASE_DIR.parent

# Uploads temporários
UPLOAD_DIR = PROJETO_DIR / "uploads"

# Resultados das análises
RESULTADOS_DIR = STATIC_DIR / "resultados"

# Banco de dados
BANCO_DIR = BASE_DIR / "database"
BANCO_ARQUIVO = BANCO_DIR / "historico.db"


# Criar pastas automaticamente
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
RESULTADOS_DIR.mkdir(parents=True, exist_ok=True)
BANCO_DIR.mkdir(parents=True, exist_ok=True)


# =========================================================
# ARQUIVO .ENV
# =========================================================

ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


# =========================================================
# CONFIGURAÇÃO DO GEMINI
# =========================================================

client = None

print()
print("=" * 60)
print("CONFIGURAÇÃO DO GEMINI")
print("=" * 60)
print("Arquivo .env encontrado:", ENV_FILE.exists())
print("Gemini configurado:", bool(GEMINI_API_KEY))
print("=" * 60)

if GEMINI_API_KEY:
    try:
        from google import genai

        client = genai.Client(
            api_key=GEMINI_API_KEY
        )

        print()
        print("Cliente Gemini criado com sucesso!")

    except Exception as erro:
        print()
        print("ERRO AO CRIAR CLIENTE GEMINI")
        print("Tipo:", type(erro).__name__)
        print("Erro:", str(erro))

else:
    print()
    print("AVISO: GEMINI_API_KEY não encontrada.")


# =========================================================
# CONFIGURAÇÃO DO FLASK
# =========================================================

app = Flask(
    __name__,
    template_folder=str(TEMPLATES_DIR),
    static_folder=str(STATIC_DIR),
    static_url_path="/static"
)

# Limite máximo de upload: 100 MB
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024


# =========================================================
# BANCO DE DADOS
# =========================================================

def conectar_banco():
    conexao = sqlite3.connect(str(BANCO_ARQUIVO))
    conexao.row_factory = sqlite3.Row
    return conexao


def criar_banco():
    conexao = conectar_banco()
    cursor = conexao.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS analises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_analise TEXT NOT NULL UNIQUE,
            data_analise TEXT NOT NULL,
            percentual_mudanca REAL,
            intensidade_media REAL,
            classificacao TEXT,
            nivel TEXT,
            interpretacao TEXT,
            conclusao TEXT,
            regiao_mais_alterada TEXT,
            tipo_distribuicao TEXT,
            imagem_anterior TEXT,
            imagem_recente TEXT,
            imagem_diferenca TEXT,
            imagem_mapa TEXT
        )
    """)

    conexao.commit()
    conexao.close()
    # ESTA LINHA É A IMPORTANTE
    criar_banco()

    print()
    print("Banco de dados verificado com sucesso!")
    print("Arquivo:", BANCO_ARQUIVO)


def salvar_historico(id_analise, resultado):
    conexao = conectar_banco()
    cursor = conexao.cursor()

    data_analise = datetime.now().strftime(
        "%d/%m/%Y %H:%M:%S"
    )

    distribuicao = resultado.get("distribuicao", {})

    cursor.execute("""
        INSERT INTO analises (
            id_analise,
            data_analise,
            percentual_mudanca,
            intensidade_media,
            classificacao,
            nivel,
            interpretacao,
            conclusao,
            regiao_mais_alterada,
            tipo_distribuicao,
            imagem_anterior,
            imagem_recente,
            imagem_diferenca,
            imagem_mapa
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        id_analise,
        data_analise,
        resultado.get("percentual_mudanca"),
        resultado.get("intensidade_media"),
        resultado.get("classificacao"),
        resultado.get("nivel"),
        resultado.get("interpretacao"),
        resultado.get("conclusao"),
        distribuicao.get("regiao_mais_alterada"),
        distribuicao.get("tipo_distribuicao"),
        resultado.get("imagem_anterior"),
        resultado.get("imagem_recente"),
        resultado.get("imagem_diferenca"),
        resultado.get("imagem_mapa")
    ))

    conexao.commit()
    conexao.close()

    print()
    print("=" * 60)
    print("HISTÓRICO SALVO")
    print("=" * 60)
    print("ID:", id_analise)
    print("Data:", data_analise)


# =========================================================
# EXTENSÕES PERMITIDAS
# =========================================================

EXTENSOES_PERMITIDAS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff"
}


def arquivo_permitido(nome):
    if not nome:
        return False

    extensao = Path(nome).suffix.lower()

    return extensao in EXTENSOES_PERMITIDAS


# =========================================================
# PREPARAR IMAGEM
# =========================================================

def preparar_imagem(caminho):
    imagem = Image.open(caminho)

    imagem.load()

    imagem = imagem.convert("RGB")

    tamanho_padrao = (800, 600)

    imagem = imagem.resize(
        tamanho_padrao,
        Image.Resampling.LANCZOS
    )

    return imagem


# =========================================================
# ANALISAR DISTRIBUIÇÃO
# =========================================================

def analisar_distribuicao(mascara):

    altura, largura = mascara.shape

    metade_altura = altura // 2
    metade_largura = largura // 2

    quadrantes = {
        "superior_esquerda":
            mascara[:metade_altura, :metade_largura],

        "superior_direita":
            mascara[:metade_altura, metade_largura:],

        "inferior_esquerda":
            mascara[metade_altura:, :metade_largura],

        "inferior_direita":
            mascara[metade_altura:, metade_largura:]
    }

    percentuais = {}

    for nome, regiao in quadrantes.items():

        total = regiao.size

        if total == 0:
            percentual = 0
        else:
            alterados = np.sum(regiao)

            percentual = (
                alterados / total
            ) * 100

        percentuais[nome] = round(
            float(percentual),
            2
        )

    maior_regiao = max(
        percentuais,
        key=percentuais.get
    )

    menor_regiao = min(
        percentuais,
        key=percentuais.get
    )

    maior_percentual = percentuais[maior_regiao]
    menor_percentual = percentuais[menor_regiao]

    diferenca_regioes = (
        maior_percentual -
        menor_percentual
    )

    if diferenca_regioes < 10:

        descricao = (
            "As alterações visuais estão relativamente "
            "distribuídas por toda a imagem."
        )

        tipo_distribuicao = "distribuida"

    elif diferenca_regioes < 30:

        descricao = (
            "As alterações visuais apresentam maior "
            "concentração em algumas regiões."
        )

        tipo_distribuicao = "parcialmente_concentrada"

    else:

        descricao = (
            "As alterações visuais estão fortemente "
            "concentradas em regiões específicas."
        )

        tipo_distribuicao = "concentrada"

    nomes_amigaveis = {
        "superior_esquerda":
            "região superior esquerda",

        "superior_direita":
            "região superior direita",

        "inferior_esquerda":
            "região inferior esquerda",

        "inferior_direita":
            "região inferior direita"
    }

    return {
        "quadrantes": percentuais,

        "regiao_mais_alterada":
            nomes_amigaveis[maior_regiao],

        "regiao_menos_alterada":
            nomes_amigaveis[menor_regiao],

        "maior_percentual":
            maior_percentual,

        "menor_percentual":
            menor_percentual,

        "diferenca_regioes":
            round(
                float(diferenca_regioes),
                2
            ),

        "tipo_distribuicao":
            tipo_distribuicao,

        "descricao":
            descricao
    }


# =========================================================
# ANALISAR INTENSIDADE
# =========================================================

def analisar_intensidade(intensidade):

    if intensidade < 10:

        nivel = "muito baixa"

        descricao = (
            "As diferenças médias entre os pixels "
            "são pequenas."
        )

    elif intensidade < 25:

        nivel = "baixa"

        descricao = (
            "Foram encontradas pequenas diferenças visuais."
        )

    elif intensidade < 50:

        nivel = "moderada"

        descricao = (
            "Existem diferenças perceptíveis "
            "na aparência visual."
        )

    elif intensidade < 90:

        nivel = "alta"

        descricao = (
            "As imagens apresentam diferenças "
            "visuais expressivas."
        )

    else:

        nivel = "muito alta"

        descricao = (
            "As imagens apresentam diferenças "
            "visuais muito intensas."
        )

    return {
        "nivel": nivel,
        "descricao": descricao
    }


# =========================================================
# POSSÍVEIS CAUSAS
# =========================================================

def gerar_possiveis_causas(
    percentual_mudanca,
    intensidade_media,
    distribuicao
):

    causas = [

        "Diferenças de iluminação entre os momentos de captura.",

        "Presença ou deslocamento de sombras."
    ]

    if intensidade_media >= 40:

        causas.append(
            "Mudanças reais na aparência da superfície "
            "ou cobertura observada."
        )

    if percentual_mudanca >= 20:

        causas.append(
            "Alterações significativas na cobertura "
            "visual da área analisada."
        )

    if (
        distribuicao["tipo_distribuicao"]
        == "concentrada"
    ):

        causas.append(
            f"As alterações estão mais concentradas na "
            f"{distribuicao['regiao_mais_alterada']}."
        )

    causas.append(
        "Diferenças de resolução, alinhamento ou "
        "qualidade entre as imagens."
    )

    return causas


# =========================================================
# INTERPRETAÇÃO
# =========================================================

def gerar_interpretacao(
    percentual_mudanca,
    intensidade_media,
    distribuicao
):

    if percentual_mudanca < 5:

        texto = (
            f"A comparação identificou "
            f"{percentual_mudanca:.2f}% de pixels "
            f"acima do limiar de mudança definido. "
            f"A maior parte da área permaneceu "
            f"visualmente semelhante."
        )

    elif percentual_mudanca < 20:

        texto = (
            f"A comparação identificou "
            f"{percentual_mudanca:.2f}% de pixels "
            f"com diferenças visuais relevantes."
        )

    else:

        texto = (
            f"A comparação identificou "
            f"{percentual_mudanca:.2f}% de pixels "
            f"com diferenças visuais acima do limiar."
        )

    texto += (
        f" A intensidade média das diferenças foi de "
        f"{intensidade_media:.2f}."
    )

    texto += (
        f" {distribuicao['descricao']}"
    )

    return texto


# =========================================================
# CONCLUSÃO
# =========================================================

def gerar_conclusao(
    percentual_mudanca,
    nivel,
    distribuicao
):

    if nivel == "baixo":

        return (
            "A análise encontrou poucas alterações visuais. "
            "Não há evidência suficiente, apenas com esta "
            "comparação, para afirmar uma transformação "
            "significativa da área."
        )

    if nivel == "medio":

        return (
            "A análise identificou alterações visuais "
            "moderadas. Recomenda-se observar com maior "
            "atenção as regiões destacadas e utilizar "
            "informações complementares."
        )

    return (
        f"A análise identificou mudanças visuais "
        f"significativas, com maior ocorrência na "
        f"{distribuicao['regiao_mais_alterada']}. "
        f"Entretanto, diferenças visuais não confirmam "
        f"automaticamente a ocorrência de desmatamento."
    )


# =========================================================
# EXPLICAÇÃO DAS CORES
# =========================================================

def gerar_explicacao_cores():

    return {
        "fundo": {
            "cor": "Verde escuro",
            "significado":
                "Pixels abaixo do limiar de mudança."
        },

        "mudanca": {
            "cor": "Laranja/vermelho",
            "significado":
                "Pixels acima do limiar de mudança."
        }
    }


# =========================================================
# CONDIÇÕES DA ANÁLISE
# =========================================================

def gerar_condicoes_reais(
    percentual_mudanca,
    intensidade_media,
    distribuicao
):

    condicoes = []

    # EXTENSÃO

    if percentual_mudanca < 5:
        nivel_area = "Muito baixo"

    elif percentual_mudanca < 20:
        nivel_area = "Baixo"

    elif percentual_mudanca < 40:
        nivel_area = "Moderado"

    elif percentual_mudanca < 70:
        nivel_area = "Alto"

    else:
        nivel_area = "Muito alto"

    condicoes.append({
        "icone": "📊",

        "titulo":
            "Extensão da alteração",

        "nivel":
            nivel_area,

        "descricao":
            f"{percentual_mudanca:.2f}% dos pixels "
            f"foram classificados como alterados."
    })

    # INTENSIDADE

    intensidade_info = analisar_intensidade(
        intensidade_media
    )

    condicoes.append({
        "icone": "📈",

        "titulo":
            "Intensidade da alteração",

        "nivel":
            intensidade_info["nivel"].capitalize(),

        "descricao":
            intensidade_info["descricao"]
    })

    # REGIÃO

    regiao = distribuicao[
        "regiao_mais_alterada"
    ]

    maior_percentual = distribuicao[
        "maior_percentual"
    ]

    condicoes.append({
        "icone": "📍",

        "titulo":
            "Região mais afetada",

        "nivel":
            f"{maior_percentual:.2f}%",

        "descricao":
            f"A maior concentração de alterações "
            f"foi detectada na {regiao}."
    })

    # DISTRIBUIÇÃO

    tipo_distribuicao = (
        distribuicao["tipo_distribuicao"]
        .replace("_", " ")
        .capitalize()
    )

    condicoes.append({
        "icone": "🗺️",

        "titulo":
            "Distribuição espacial",

        "nivel":
            tipo_distribuicao,

        "descricao":
            distribuicao["descricao"]
    })

    return condicoes


# =========================================================
# DADOS AMBIENTAIS
# =========================================================

def dados_vazios_ambientais():

    data = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    return {
        "data_consulta": data,

        "localizacao": {
            "disponivel": False,
            "latitude": None,
            "longitude": None,
            "fonte": None
        },

        "clima": {
            "disponivel": False,
            "temperatura_atual_c": None,
            "temperatura_maxima_c": None,
            "temperatura_minima_c": None,
            "precipitacao_mm": None,
            "umidade_percentual": None,
            "fonte": None
        }
    }


def coletar_dados_ambientais(latitude, longitude):

    dados = dados_vazios_ambientais()

    dados["localizacao"]["latitude"] = latitude
    dados["localizacao"]["longitude"] = longitude

    if latitude is None or longitude is None:
        return dados

    dados["localizacao"]["disponivel"] = True

    dados["localizacao"]["fonte"] = (
        "Coordenadas fornecidas pelo usuário"
    )

    try:

        url = "https://api.open-meteo.com/v1/forecast"

        parametros = {
            "latitude": latitude,
            "longitude": longitude,

            "current":
                "temperature_2m,relative_humidity_2m",

            "daily":
                "temperature_2m_max,"
                "temperature_2m_min,"
                "precipitation_sum",

            "timezone":
                "auto"
        }

        resposta = requests.get(
            url,
            params=parametros,
            timeout=15
        )

        resposta.raise_for_status()

        dados_resposta = resposta.json()

        current = dados_resposta.get(
            "current",
            {}
        )

        daily = dados_resposta.get(
            "daily",
            {}
        )

        temperaturas_maximas = daily.get(
            "temperature_2m_max",
            []
        )

        temperaturas_minimas = daily.get(
            "temperature_2m_min",
            []
        )

        precipitacoes = daily.get(
            "precipitation_sum",
            []
        )

        dados["clima"] = {

            "disponivel": True,

            "temperatura_atual_c":
                current.get("temperature_2m"),

            "temperatura_maxima_c":
                temperaturas_maximas[0]
                if temperaturas_maximas else None,

            "temperatura_minima_c":
                temperaturas_minimas[0]
                if temperaturas_minimas else None,

            "precipitacao_mm":
                precipitacoes[0]
                if precipitacoes else None,

            "umidade_percentual":
                current.get("relative_humidity_2m"),

            "fonte":
                "Open-Meteo"
        }

    except requests.exceptions.RequestException as e:

        print(f"Erro ao consultar dados ambientais: {e}")

        dados_resposta = {
            "current": {},
            "daily": {}
        }

    return dados


# =========================================================
# NÍVEL DE IMPACTO
# =========================================================

def calcular_nivel_impacto(pontos):

    if pontos <= 1:
        return "Baixo"

    if pontos <= 3:
        return "Médio"

    if pontos <= 5:
        return "Alto"

    return "Muito alto"


# =========================================================
# IMPACTOS AMBIENTAIS
# =========================================================
def gerar_impactos_reais(
    resultado_analise,
    dados_ambientais
):
    percentual_mudanca = float(
        resultado_analise.get(
            "percentual_mudanca",
            0
        )
    )

    intensidade_media = float(
        resultado_analise.get(
            "intensidade_media",
            0
        )
    )

    data_consulta = dados_ambientais.get(
        "data_consulta"
    )

    clima = dados_ambientais.get(
        "clima",
        {}
    )

    localizacao = dados_ambientais.get(
        "localizacao",
        {}
    )

    distribuicao = resultado_analise.get(
        "distribuicao",
        {}
    )

    indicadores = resultado_analise.get(
        "indicadores_percentuais",
        {}
    )

    percentual_comunidades = float(indicadores.get("comunidades", percentual_mudanca))
    percentual_agua = float(indicadores.get("agua", percentual_mudanca))
    percentual_temperatura = float(indicadores.get("temperatura", intensidade_media))
    percentual_clima = float(indicadores.get("clima", percentual_mudanca))
    percentual_biodiversidade = float(indicadores.get("biodiversidade", percentual_mudanca))
    percentual_solo = float(indicadores.get("solo", percentual_mudanca))

    regiao_mais_alterada = distribuicao.get(
        "regiao_mais_alterada",
        "região não identificada"
    )

    # =====================================================
    # COMUNIDADES E PESSOAS
    # =====================================================

    pontos_comunidades = 0

    if percentual_mudanca >= 50:
        pontos_comunidades += 4
    elif percentual_mudanca >= 30:
        pontos_comunidades += 3
    elif percentual_mudanca >= 10:
        pontos_comunidades += 2
    elif percentual_mudanca > 0:
        pontos_comunidades += 1

    if intensidade_media >= 50:
        pontos_comunidades += 2
    elif intensidade_media >= 25:
        pontos_comunidades += 1

    nivel_comunidades = calcular_nivel_impacto(
        pontos_comunidades
    )

    if percentual_mudanca < 5:
        descricao_comunidades = (
            f"A comparação identificou apenas "
            f"{percentual_mudanca:.2f}% de alteração visual. "
            f"Com base somente nas imagens analisadas, não foram "
            f"identificados indícios de uma alteração visual extensa "
            f"capaz de sugerir um impacto territorial potencial relevante."
        )

    elif percentual_mudanca < 20:
        descricao_comunidades = (
            f"A análise identificou {percentual_mudanca:.2f}% de "
            f"alteração visual, com maior concentração na "
            f"{regiao_mais_alterada}. Caso existam comunidades, "
            f"propriedades rurais ou populações próximas à área "
            f"observada, essas mudanças podem representar alterações "
            f"potenciais no território e nas atividades humanas locais. "
            f"A confirmação de impactos diretos exige dados geográficos "
            f"e informações complementares."
        )

    elif percentual_mudanca < 50:
        descricao_comunidades = (
            f"A comparação identificou {percentual_mudanca:.2f}% de "
            f"alteração visual na área analisada, com maior ocorrência "
            f"na {regiao_mais_alterada}. Uma alteração visual dessa "
            f"extensão pode representar mudanças relevantes no território "
            f"e, caso existam comunidades ou atividades humanas próximas, "
            f"pode haver potencial para impactos indiretos. A análise de "
            f"imagens, entretanto, não permite confirmar diretamente "
            f"impactos sobre pessoas sem informações geográficas adicionais."
        )

    else:
        descricao_comunidades = (
            f"O indicador territorial para comunidades aponta {percentual_comunidades:.2f}% de alteração ponderada. Mudanças "
            f"desse porte podem indicar transformações significativas "
            f"na aparência da região observada. Caso a área esteja "
            f"próxima de comunidades, propriedades rurais ou atividades "
            f"humanas, podem existir impactos territoriais potenciais. "
            f"Entretanto, a confirmação de impactos diretos sobre pessoas "
            f"depende de dados geográficos, sociais e ambientais adicionais."
        )

    if localizacao.get("disponivel"):
        descricao_comunidades += (
            f" A análise também foi associada às coordenadas "
            f"{localizacao.get('latitude')}, "
            f"{localizacao.get('longitude')}."
        )

    # =====================================================
    # ÁGUA E RECURSOS HÍDRICOS
    # =====================================================

    pontos_agua = 0

    if percentual_mudanca >= 40:
        pontos_agua += 3
    elif percentual_mudanca >= 20:
        pontos_agua += 2
    elif percentual_mudanca >= 5:
        pontos_agua += 1

    nivel_agua = calcular_nivel_impacto(
        pontos_agua
    )

    if percentual_mudanca < 5:
        descricao_agua = (
            "A comparação apresentou baixa extensão de alteração visual. "
            "Não existem elementos suficientes nas imagens para indicar "
            "um possível impacto relevante sobre recursos hídricos."
        )
    else:
        descricao_agua = (
            f"A comparação identificou {percentual_mudanca:.2f}% de "
            f"alteração visual. Caso existam rios, igarapés, nascentes "
            f"ou outras áreas hídricas próximas, mudanças na cobertura "
            f"da superfície podem representar um fator de atenção ambiental. "
            f"A confirmação de impactos sobre recursos hídricos exige "
            f"dados geoespaciais específicos."
        )

    # =====================================================
    # TEMPERATURA
    # =====================================================

    pontos_temperatura = 0

    temperatura_maxima = clima.get(
        "temperatura_maxima_c"
    )

    temperatura_atual = clima.get(
        "temperatura_atual_c"
    )

    if temperatura_maxima is not None:
        if temperatura_maxima >= 35:
            pontos_temperatura += 3
        elif temperatura_maxima >= 32:
            pontos_temperatura += 2
        elif temperatura_maxima >= 28:
            pontos_temperatura += 1

    if percentual_mudanca >= 40:
        pontos_temperatura += 2
    elif percentual_mudanca >= 20:
        pontos_temperatura += 1

    if clima.get("disponivel"):
        nivel_temperatura = calcular_nivel_impacto(
            pontos_temperatura
        )

        descricao_temperatura = (
            f"O indicador térmico estimado a partir da intensidade visual aponta {percentual_temperatura:.2f}%. Os dados meteorológicos disponíveis indicam temperatura "
            f"atual de {temperatura_atual} °C"
        )

        if temperatura_maxima is not None:
            descricao_temperatura += (
                f" e temperatura máxima diária de "
                f"{temperatura_maxima} °C"
            )

        descricao_temperatura += (
            ". Alterações na cobertura da superfície podem influenciar "
            "as condições térmicas locais, mas a análise atual não "
            "estabelece uma relação direta de causa e efeito."
        )
    else:
        nivel_temperatura = "Dados insuficientes"

        descricao_temperatura = (
            "Não foram obtidos dados meteorológicos suficientes para "
            "avaliar as condições térmicas da área analisada."
        )

    # =====================================================
    # CLIMA E CHUVAS
    # =====================================================

    precipitacao = clima.get(
        "precipitacao_mm"
    )

    umidade = clima.get(
        "umidade_percentual"
    )

    pontos_clima = 0

    if precipitacao is not None:
        if precipitacao >= 50:
            pontos_clima += 3
        elif precipitacao >= 20:
            pontos_clima += 2
        elif precipitacao > 0:
            pontos_clima += 1

    if percentual_mudanca >= 30:
        pontos_clima += 1

    if clima.get("disponivel"):
        nivel_clima = calcular_nivel_impacto(
            pontos_clima
        )

        descricao_clima = (
            f"O indicador climático combinado aponta {percentual_clima:.2f}%. Os dados disponíveis indicam precipitação diária de "
            f"{precipitacao} mm e umidade relativa de {umidade}%."
        )

        if percentual_mudanca >= 20:
            descricao_clima += (
                " A presença de alterações visuais relevantes na área "
                "merece acompanhamento, pois mudanças na cobertura da "
                "superfície podem estar relacionadas a processos "
                "ambientais locais."
            )
        else:
            descricao_clima += (
                " A análise visual apresentou baixa ou moderada extensão "
                "de alteração, sem elementos suficientes para relacionar "
                "diretamente as mudanças observadas a alterações climáticas."
            )
    else:
        nivel_clima = "Dados insuficientes"

        descricao_clima = (
            "Não existem dados climáticos suficientes para avaliar as "
            "condições de precipitação e umidade da área analisada."
        )

    # =====================================================
    # BIODIVERSIDADE
    # =====================================================

    pontos_biodiversidade = 0

    if percentual_mudanca >= 50:
        pontos_biodiversidade += 4
    elif percentual_mudanca >= 30:
        pontos_biodiversidade += 3
    elif percentual_mudanca >= 10:
        pontos_biodiversidade += 2
    elif percentual_mudanca > 0:
        pontos_biodiversidade += 1

    nivel_biodiversidade = calcular_nivel_impacto(
        pontos_biodiversidade
    )

    if percentual_mudanca < 5:
        descricao_biodiversidade = (
            "Foram identificadas poucas alterações visuais. Não existem "
            "dados suficientes para associar diretamente o resultado a "
            "possíveis impactos sobre espécies ou habitats."
        )
    else:
        descricao_biodiversidade = (
            f"A análise identificou {percentual_mudanca:.2f}% de alteração "
            f"visual na área comparada. Caso a região possua vegetação "
            f"nativa ou habitats naturais, mudanças extensas na superfície "
            f"podem representar um fator de atenção para a biodiversidade. "
            f"A confirmação de impactos sobre espécies exige informações "
            f"ecológicas e geográficas adicionais."
        )

    # =====================================================
    # SOLO E ATIVIDADES HUMANAS
    # =====================================================

    pontos_solo = 0

    if percentual_mudanca >= 40:
        pontos_solo += 4
    elif percentual_mudanca >= 20:
        pontos_solo += 3
    elif percentual_mudanca >= 5:
        pontos_solo += 2
    elif percentual_mudanca > 0:
        pontos_solo += 1

    if intensidade_media >= 50:
        pontos_solo += 2
    elif intensidade_media >= 25:
        pontos_solo += 1

    nivel_solo = calcular_nivel_impacto(
        pontos_solo
    )

    if percentual_mudanca < 5:
        descricao_solo = (
            f"A comparação identificou {percentual_mudanca:.2f}% de "
            f"alteração visual, com intensidade média de "
            f"{intensidade_media:.2f}. O resultado indica baixa diferença "
            f"visual entre as imagens."
        )
    else:
        descricao_solo = (
            f"A comparação identificou {percentual_mudanca:.2f}% de pixels "
            f"com alteração visual acima do limiar, com intensidade média "
            f"de {intensidade_media:.2f}. Essas diferenças podem estar "
            f"relacionadas a mudanças na aparência ou cobertura da "
            f"superfície, mas não confirmam automaticamente alterações "
            f"específicas no uso ou ocupação do solo."
        )

    # =====================================================
    # RETORNO FINAL
    # =====================================================

    return {
        "comunidades": {
            "titulo": "Comunidades e pessoas",
            "nivel": nivel_comunidades,
            "descricao": descricao_comunidades,
            "dados": {
                "mudanca_visual_percentual": round(
                    percentual_mudanca,
                    2
                ),
                "intensidade_media": round(
                    intensidade_media,
                    2
                ),
                "latitude": localizacao.get(
                    "latitude"
                ),
                "longitude": localizacao.get(
                    "longitude"
                )
            },
            "fonte": (
                localizacao.get("fonte")
                or "Análise visual do Amazônia IA"
            ),
            "data": data_consulta
        },

        "agua": {
            "titulo": "Água e recursos hídricos",
            "nivel": nivel_agua,
            "descricao": descricao_agua,
            "dados": {
                "mudanca_visual_percentual": round(
                    percentual_mudanca,
                    2
                )
            },
            "fonte": "Análise visual do Amazônia IA",
            "data": data_consulta
        },

        "temperatura": {
            "titulo": "Temperatura e conforto térmico",
            "nivel": nivel_temperatura,
            "descricao": descricao_temperatura,
            "dados": {
                "temperatura_atual_c": temperatura_atual,
                "temperatura_maxima_c": temperatura_maxima
            },
            "fonte": clima.get("fonte"),
            "data": data_consulta
        },

        "clima": {
            "titulo": "Clima e regime de chuvas",
            "nivel": nivel_clima,
            "descricao": descricao_clima,
            "dados": {
                "precipitacao_mm": precipitacao,
                "umidade_percentual": umidade
            },
            "fonte": clima.get("fonte"),
            "data": data_consulta
        },

        "biodiversidade": {
            "titulo": "Biodiversidade",
            "nivel": nivel_biodiversidade,
            "descricao": descricao_biodiversidade,
            "dados": {
                "mudanca_visual_percentual": round(
                    percentual_mudanca,
                    2
                )
            },
            "fonte": "Análise visual do Amazônia IA",
            "data": data_consulta
        },

        "solo": {
            "titulo": "Solo e atividades humanas",
            "nivel": nivel_solo,
            "descricao": descricao_solo,
            "dados": {
                "mudanca_visual_percentual": round(
                    percentual_mudanca,
                    2
                ),
                "intensidade_media": round(
                    intensidade_media,
                    2
                )
            },
            "fonte": (
                "Análise de comparação de imagens "
                "do Amazônia IA"
            ),
            "data": data_consulta
        }
    }


def calcular_indicadores_percentuais(imagem_recente, mascara_mudanca, intensidade_media, percentual_mudanca, distribuicao):
    """Calcula indicadores aproximados por categoria usando pixels alterados.

    Esses indicadores não identificam automaticamente classes ambientais; eles
    representam a proporção de pixels alterados que apresenta características
    visuais compatíveis com cada tema.
    """
    vermelho = imagem_recente[:, :, 0].astype(np.float32)
    verde = imagem_recente[:, :, 1].astype(np.float32)
    azul = imagem_recente[:, :, 2].astype(np.float32)

    total = float(mascara_mudanca.size or 1)
    alterados = float(np.sum(mascara_mudanca) or 1)

    vegetacao = (verde > vermelho * 1.05) & (verde > azul * 1.05)
    agua = (azul > vermelho * 1.08) & (azul > verde * 1.02)
    solo = (vermelho >= verde) & (verde >= azul) & ((vermelho - azul) > 12)

    percentual = float(percentual_mudanca)
    intensidade = max(0.0, min(float(intensidade_media) / 255.0 * 100.0, 100.0))
    quadrantes = distribuicao.get("quadrantes", {})
    concentracao = max(quadrantes.values(), default=percentual)

    def percentual_categoria(mascara):
        return round(float(np.sum(mascara & mascara_mudanca) / total * 100.0), 2)

    return {
        "comunidades": round(min(100.0, percentual * (concentracao / 100.0)), 2),
        "agua": percentual_categoria(agua),
        "temperatura": round(intensidade, 2),
        "clima": round(min(100.0, percentual * 0.5 + intensidade * 0.5), 2),
        "biodiversidade": percentual_categoria(vegetacao),
        "solo": percentual_categoria(solo),
        "mudanca_geral": round(percentual, 2),
    }


# =========================================================
# COMPARAÇÃO DE IMAGENS
# =========================================================

def comparar_imagens(
    caminho_anterior,
    caminho_recente,
    id_analise
):

    print()
    print("=" * 60)
    print("INICIANDO COMPARAÇÃO AUTOMÁTICA")
    print("=" * 60)

    imagem_anterior = preparar_imagem(
        caminho_anterior
    )

    imagem_recente = preparar_imagem(
        caminho_recente
    )

    array_anterior = np.array(
        imagem_anterior
    ).astype(np.int16)

    array_recente = np.array(
        imagem_recente
    ).astype(np.int16)

    diferenca = np.abs(
        array_recente -
        array_anterior
    )

    diferenca_media_pixel = np.mean(
        diferenca,
        axis=2
    )

    LIMIAR_MUDANCA = 25

    mascara_mudanca = (
        diferenca_media_pixel >
        LIMIAR_MUDANCA
    )

    total_pixels = mascara_mudanca.size

    pixels_alterados = int(
        np.sum(mascara_mudanca)
    )

    percentual_mudanca = (
        pixels_alterados /
        total_pixels
    ) * 100

    intensidade_media = float(
        np.mean(diferenca_media_pixel)
    )

    if percentual_mudanca < 5:

        classificacao = (
            "Poucas mudanças visuais detectadas"
        )

        nivel = "baixo"

    elif percentual_mudanca < 20:

        classificacao = (
            "Mudanças visuais moderadas detectadas"
        )

        nivel = "medio"

    else:

        classificacao = (
            "Mudanças visuais significativas detectadas"
        )

        nivel = "alto"

    distribuicao = analisar_distribuicao(
        mascara_mudanca
    )

    indicadores_percentuais = calcular_indicadores_percentuais(
        np.array(imagem_recente),
        mascara_mudanca,
        intensidade_media,
        percentual_mudanca,
        distribuicao
    )

    intensidade_info = analisar_intensidade(
        intensidade_media
    )

    possiveis_causas = gerar_possiveis_causas(
        percentual_mudanca,
        intensidade_media,
        distribuicao
    )

    interpretacao = gerar_interpretacao(
        percentual_mudanca,
        intensidade_media,
        distribuicao
    )

    conclusao = gerar_conclusao(
        percentual_mudanca,
        nivel,
        distribuicao
    )

    explicacao_cores = gerar_explicacao_cores()

    condicoes_reais = gerar_condicoes_reais(
        percentual_mudanca,
        intensidade_media,
        distribuicao
    )

    # =====================================================
    # IMAGEM DE DIFERENÇA
    # =====================================================

    imagem_diferenca = Image.fromarray(
        np.uint8(
            np.clip(
                diferenca * 2,
                0,
                255
            )
        )
    )

    imagem_diferenca = ImageEnhance.Contrast(
        imagem_diferenca
    ).enhance(2)

    # =====================================================
    # MAPA COLORIDO
    # =====================================================

    altura, largura = mascara_mudanca.shape

    mapa_mudanca = np.zeros(
        (altura, largura, 3),
        dtype=np.uint8
    )

    # Fundo verde escuro
    mapa_mudanca[:] = [
        20,
        45,
        30
    ]

    # Alterações
    mapa_mudanca[
        mascara_mudanca
    ] = [
        255,
        90,
        40
    ]

    imagem_mapa = Image.fromarray(
        mapa_mudanca
    )

    # =====================================================
    # NOMES DOS ARQUIVOS
    # =====================================================

    nome_base = f"analise_{id_analise}"

    arquivo_anterior = (
        f"{nome_base}_anterior.jpg"
    )

    arquivo_recente = (
        f"{nome_base}_recente.jpg"
    )

    arquivo_diferenca = (
        f"{nome_base}_diferenca.jpg"
    )

    arquivo_mapa = (
        f"{nome_base}_mapa.jpg"
    )

    caminho_resultado_anterior = (
        RESULTADOS_DIR /
        arquivo_anterior
    )

    caminho_resultado_recente = (
        RESULTADOS_DIR /
        arquivo_recente
    )

    caminho_diferenca = (
        RESULTADOS_DIR /
        arquivo_diferenca
    )

    caminho_mapa = (
        RESULTADOS_DIR /
        arquivo_mapa
    )

    # =====================================================
    # SALVAR RESULTADOS
    # =====================================================

    imagem_anterior.save(
        caminho_resultado_anterior,
        quality=95
    )

    imagem_recente.save(
        caminho_resultado_recente,
        quality=95
    )

    imagem_diferenca.save(
        caminho_diferenca,
        quality=95
    )

    imagem_mapa.save(
        caminho_mapa,
        quality=95
    )

    print()
    print("Pixels alterados:", pixels_alterados)
    print("Percentual:", f"{percentual_mudanca:.2f}%")
    print("Intensidade:", f"{intensidade_media:.2f}")
    print("Classificação:", classificacao)
    print("=" * 60)

    return {

        "percentual_mudanca":
            round(
                float(percentual_mudanca),
                2
            ),

        "intensidade_media":
            round(
                float(intensidade_media),
                2
            ),

        "pixels_alterados":
            pixels_alterados,

        "classificacao":
            classificacao,

        "nivel":
            nivel,

        "interpretacao":
            interpretacao,

        "conclusao":
            conclusao,

        "intensidade_detalhada":
            intensidade_info,

        "distribuicao":
            distribuicao,

        "indicadores_percentuais":
            indicadores_percentuais,

        "possiveis_causas":
            possiveis_causas,

        "explicacao_cores":
            explicacao_cores,

        "condicoes_reais":
            condicoes_reais,

        "limitacoes": [

            "A comparação identifica diferenças visuais entre os pixels.",

            "O resultado não confirma automaticamente a ocorrência de desmatamento.",

            "Diferenças de iluminação podem influenciar o resultado.",

            "Sombras e nuvens podem gerar alterações visuais.",

            "Diferenças de alinhamento entre as imagens podem influenciar a análise."
        ],

        "imagem_anterior":
            f"/static/resultados/{arquivo_anterior}",

        "imagem_recente":
            f"/static/resultados/{arquivo_recente}",

        "imagem_diferenca":
            f"/static/resultados/{arquivo_diferenca}",

        "imagem_mapa":
            f"/static/resultados/{arquivo_mapa}"
    }


# =========================================================
# PÁGINA PRINCIPAL
# =========================================================

@app.route("/")
def inicio():

    return render_template(
        "index.html"
    )


# =========================================================
# TESTE DO SERVIDOR
# =========================================================

@app.route("/teste")
def teste():

    return jsonify({
        "sucesso": True,
        "mensagem":
            "Servidor Amazônia IA funcionando!"
    })


# =========================================================
# ANALISAR IMAGENS
# =========================================================

@app.route(
    "/analisar",
    methods=["POST"]
)
def analisar():

    caminho_anterior = None
    caminho_recente = None

    try:

        imagem_anterior = request.files.get(
            "imagem_antiga"
        )

        imagem_recente = request.files.get(
            "imagem_nova"
        )

        latitude = request.form.get(
            "latitude"
        )

        longitude = request.form.get(
            "longitude"
        )

        # =================================================
        # VALIDAR IMAGEM ANTERIOR
        # =================================================

        if imagem_anterior is None:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "A imagem anterior não foi enviada."
            }), 400

        if not imagem_anterior.filename:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Selecione a imagem anterior."
            }), 400

        # =================================================
        # VALIDAR IMAGEM RECENTE
        # =================================================

        if imagem_recente is None:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "A imagem recente não foi enviada."
            }), 400

        if not imagem_recente.filename:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Selecione a imagem recente."
            }), 400

        # =================================================
        # VALIDAR FORMATOS
        # =================================================

        if not arquivo_permitido(
            imagem_anterior.filename
        ):

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Formato da imagem anterior não permitido."
            }), 400

        if not arquivo_permitido(
            imagem_recente.filename
        ):

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Formato da imagem recente não permitido."
            }), 400

        # =================================================
        # CONVERTER COORDENADAS
        # =================================================

        try:

            if latitude and longitude:

                latitude = float(latitude)
                longitude = float(longitude)

                if not (-90 <= latitude <= 90):
                    raise ValueError

                if not (-180 <= longitude <= 180):
                    raise ValueError

            else:

                latitude = None
                longitude = None

        except ValueError:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Latitude ou longitude inválida."
            }), 400

        # =================================================
        # ID DA ANÁLISE
        # =================================================

        id_analise = uuid.uuid4().hex[:12]

        nome_anterior = secure_filename(
            imagem_anterior.filename
        )

        nome_recente = secure_filename(
            imagem_recente.filename
        )

        if not nome_anterior:

            nome_anterior = (
                f"imagem_anterior_{id_analise}.jpg"
            )

        if not nome_recente:

            nome_recente = (
                f"imagem_recente_{id_analise}.jpg"
            )

        caminho_anterior = (
            UPLOAD_DIR /
            f"{id_analise}_anterior_{nome_anterior}"
        )

        caminho_recente = (
            UPLOAD_DIR /
            f"{id_analise}_recente_{nome_recente}"
        )

        # =================================================
        # SALVAR UPLOADS
        # =================================================

        imagem_anterior.save(
            str(caminho_anterior)
        )

        imagem_recente.save(
            str(caminho_recente)
        )

        # =================================================
        # VALIDAR IMAGENS
        # =================================================

        with Image.open(
            caminho_anterior
        ) as teste_imagem:

            teste_imagem.verify()

        with Image.open(
            caminho_recente
        ) as teste_imagem:

            teste_imagem.verify()

        # =================================================
        # COMPARAR IMAGENS
        # =================================================

        resultado_analise = comparar_imagens(
            caminho_anterior,
            caminho_recente,
            id_analise
        )

        # =================================================
        # DADOS AMBIENTAIS
        # =================================================

        dados_ambientais = coletar_dados_ambientais(
            latitude,
            longitude
        )

        # =================================================
        # IMPACTOS
        # =================================================

        impactos_reais = gerar_impactos_reais(
            resultado_analise,
            dados_ambientais
        )

        resultado_analise["latitude"] = latitude
        resultado_analise["longitude"] = longitude

        resultado_analise[
            "dados_ambientais"
        ] = dados_ambientais

        resultado_analise[
            "impactos_reais"
        ] = impactos_reais

        # =================================================
        # SALVAR HISTÓRICO
        # =================================================

        salvar_historico(
            id_analise,
            resultado_analise
        )

        # =================================================
        # RETORNAR RESULTADO
        # =================================================

        return jsonify({

            "sucesso": True,

            "mensagem":
                "Análise concluída com sucesso!",

            "id_analise":
                id_analise,

            "resultado":
                resultado_analise
        })

    except UnidentifiedImageError:

        return jsonify({
            "sucesso": False,
            "mensagem":
                "Um dos arquivos enviados não é uma imagem válida."
        }), 400

    except Exception as erro:

        print()
        print("=" * 60)
        print("ERRO NA ROTA /ANALISAR")
        print("=" * 60)
        print("Tipo:", type(erro).__name__)
        print("Erro:", str(erro))

        return jsonify({
            "sucesso": False,
            "mensagem":
                "Erro interno durante a análise.",
            "erro":
                str(erro)
        }), 500

    finally:

        for caminho in [
            caminho_anterior,
            caminho_recente
        ]:

            try:

                if (
                    caminho is not None
                    and caminho.exists()
                ):

                    caminho.unlink()

            except Exception:
                pass


# =========================================================
# HISTÓRICO
# =========================================================

@app.route(
    "/historico",
    methods=["GET"]
)
def historico():

    try:

        conexao = conectar_banco()
        cursor = conexao.cursor()

        cursor.execute("""
            SELECT *
            FROM analises
            ORDER BY id DESC
        """)

        analises = cursor.fetchall()

        conexao.close()

        lista = [
            dict(analise)
            for analise in analises
        ]

        return jsonify({
            "sucesso": True,
            "total": len(lista),
            "analises": lista
        })

    except Exception as erro:

        print(
            "ERRO AO BUSCAR HISTÓRICO:",
            str(erro)
        )

        return jsonify({
            "sucesso": False,
            "mensagem":
                "Erro ao carregar o histórico."
        }), 500


# =========================================================
# BUSCAR UMA ANÁLISE
# =========================================================

@app.route(
    "/historico/<id_analise>",
    methods=["GET"]
)
def buscar_analise(id_analise):

    try:

        conexao = conectar_banco()
        cursor = conexao.cursor()

        cursor.execute("""
            SELECT *
            FROM analises
            WHERE id_analise = ?
        """, (
            id_analise,
        ))

        analise = cursor.fetchone()

        conexao.close()

        if analise is None:

            return jsonify({
                "sucesso": False,
                "mensagem":
                    "Análise não encontrada."
            }), 404

        return jsonify({
            "sucesso": True,
            "analise":
                dict(analise)
        })

    except Exception as erro:

        return jsonify({
            "sucesso": False,
            "mensagem":
                "Erro ao buscar a análise.",
            "erro":
                str(erro)
        }), 500


# =========================================================
# ASSISTENTE GEMINI
# =========================================================

@app.route(
    "/perguntar",
    methods=["POST"]
)
def perguntar():

    try:

        if client is None:

            return jsonify({
                "sucesso": False,

                "resposta": (
                    "O Assistente Amazônia IA ainda não "
                    "está configurado. Verifique o arquivo .env."
                )
            }), 500

        dados = request.get_json(
            silent=True
        )

        if not dados:

            return jsonify({
                "sucesso": False,
                "resposta":
                    "Nenhuma pergunta foi recebida."
            }), 400

        pergunta = str(
            dados.get(
                "pergunta",
                ""
            )
        ).strip()

        if not pergunta:

            return jsonify({
                "sucesso": False,
                "resposta":
                    "Digite uma pergunta."
            }), 400

        contexto = f"""
Você é o Assistente Amazônia IA.

Responda sempre em português do Brasil.

Você faz parte de um projeto acadêmico chamado Amazônia IA,
voltado para tecnologia, Inteligência Artificial, análise de
imagens e monitoramento ambiental da Amazônia.

O sistema permite comparar imagens de diferentes períodos
para identificar mudanças visuais.

REGRAS IMPORTANTES:

1. Seja natural, educado e amigável.
2. Responda diretamente à pergunta.
3. Use linguagem simples e compreensível.
4. Não invente resultados científicos.
5. Não afirme que ocorreu desmatamento apenas porque existe
diferença visual entre duas imagens.
6. Explique que diferenças visuais podem ter múltiplas causas,
como iluminação, sombras, nuvens, alinhamento, resolução,
qualidade da imagem ou mudanças reais na superfície.
7. Você pode explicar:
- Inteligência Artificial;
- Amazônia;
- monitoramento ambiental;
- Sentinel-2;
- NDVI;
- vegetação;
- sustentabilidade;
- processamento de imagens;
- análise de mudanças visuais.
8. Use poucos emojis.
9. Seja objetivo.
10. Quando necessário, deixe claro que uma mudança visual
não representa confirmação automática de desmatamento.

PERGUNTA DO USUÁRIO:

{pergunta}
"""

        resposta_gemini = (
            client.models.generate_content(
                model="gemini-3.6-flash",
                contents=contexto
            )
        )

        resposta = getattr(
            resposta_gemini,
            "text",
            None
        )

        if not resposta:

            resposta = (
                "Não consegui gerar uma resposta agora. "
                "Tente novamente."
            )

        return jsonify({
            "sucesso": True,
            "resposta":
                resposta
        })

    except Exception as erro:

        print()
        print("=" * 60)
        print("ERRO NO GEMINI")
        print("=" * 60)
        print("Tipo:", type(erro).__name__)
        print("Erro:", str(erro))

        return jsonify({
            "sucesso": False,

            "resposta": (
                "Ocorreu um erro ao consultar "
                "o Assistente Amazônia IA."
            ),

            "erro":
                str(erro)
        }), 500


# =========================================================
# ERRO: ARQUIVO MUITO GRANDE
# =========================================================

@app.errorhandler(413)
def arquivo_muito_grande(erro):

    return jsonify({
        "sucesso": False,

        "mensagem": (
            "As imagens são muito grandes. "
            "O limite permitido é de 100 MB."
        )
    }), 413


# =========================================================
# ERRO 404
# =========================================================

@app.errorhandler(404)
def pagina_nao_encontrada(erro):

    return jsonify({
        "sucesso": False,

        "mensagem":
            "Página ou rota não encontrada."
    }), 404


# =========================================================
# INICIAR SERVIDOR
# =========================================================

if __name__ == "__main__":

    criar_banco()

    print()
    print("=" * 60)
    print("AMAZÔNIA IA")
    print("=" * 60)
    print("App:", BASE_DIR / "app.py")
    print("Projeto:", PROJETO_DIR)
    print("Templates:", TEMPLATES_DIR)
    print("Static:", STATIC_DIR)
    print("Uploads:", UPLOAD_DIR)
    print("Resultados:", RESULTADOS_DIR)
    print("Banco:", BANCO_ARQUIVO)

    print()

    print(
        "Index encontrado:",
        (TEMPLATES_DIR / "index.html").exists()
    )

    print()
    print("=" * 60)
    print("SITE INICIADO!")
    print("=" * 60)
    print("http://127.0.0.1:5001")
    print()

    app.run(
        host="127.0.0.1",
        port=5001,
        debug=True
    )