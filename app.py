
from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import datetime, time as datetime_time
from urllib.parse import parse_qs, urlparse
import os
import re
import requests

from database import (
    testar_conexao,
    carregar_canal,
    listar_canais as db_listar_canais,
    buscar_canal as db_buscar_canal,
    listar_videos as db_listar_videos,
    adicionar_video as db_adicionar_video,
    remover_video as db_remover_video,
    trocar_videos as db_trocar_videos,
    adicionar_canal as db_adicionar_canal
)

from dotenv import load_dotenv

load_dotenv()


app = Flask(__name__)

CORS(
    app,
    resources={
        r"^/$": {"methods": ["GET", "OPTIONS"]},

        r"^/(?:health|database/health|database/testar-dados|canal/agora|canal/videos)$": {
            "methods": ["GET", "OPTIONS"]
        },

        r"^/canais$": {
            "methods": ["GET", "POST", "OPTIONS"]
        },

        r"^/canais/[0-9]+/videos$": {
            "methods": ["GET", "OPTIONS"]
        },

        r"^/(?:canal/adicionar-video|youtube/extrair)$": {
            "methods": ["POST", "OPTIONS"]
        },

        r"^/canais/[0-9]+/videos/[0-9]+$": {
            "methods": ["DELETE", "OPTIONS"]
        },

        r"^/canal/trocar-videos$": {
            "methods": ["PUT", "OPTIONS"]
        },
    },
    origins="*",
    allow_headers=["Content-Type", "Authorization"],
)


# ==================================
# FUNÇÃO PARA CALCULAR TEMPO DESDE 00:00
# ==================================

def get_tempo_desde_inicio_do_dia():
    """
    Calcula os segundos desde 00:00 de hoje.
    A programação não depende do horário em que a API iniciou.
    """

    agora = datetime.now()
    inicio_do_dia = datetime.combine(agora.date(), datetime_time())

    tempo_decorrido = (agora - inicio_do_dia).total_seconds()

    return int(tempo_decorrido)


# ==================================
# FUNÇÃO PARA IDENTIFICAR O VÍDEO ATUAL
# ==================================

def get_video_atual(videos):

    if not videos:
        return None

    duracao_total = sum(
        video["duracao"] for video in videos
    )

    if duracao_total <= 0:
        raise ValueError("Duração total da programação inválida")

    tempo_atual = get_tempo_desde_inicio_do_dia() % duracao_total
    acumulado = 0

    for i, video in enumerate(videos):

        if tempo_atual < acumulado + video["duracao"]:

            proximo = videos[(i + 1) % len(videos)]

            return {
                "titulo": video["titulo"],
                "youtube_id": video["youtube_id"],
                "segundo_atual": tempo_atual - acumulado,
                "proximo_video": proximo["titulo"],
                "proximo_youtube_id": proximo["youtube_id"]
            }

        acumulado += video["duracao"]

    return None


# ==================================
# FUNÇÃO PARA EXTRAIR DADOS YOUTUBE
# ==================================

def extrair_dados_youtube(url):

    parsed_url = urlparse(url)
    hostname = (parsed_url.hostname or '').lower()

    video_id = ''

    if hostname == 'youtu.be':

        video_id = parsed_url.path.strip('/').split('/')[0]

    elif hostname in {
        'youtube.com',
        'www.youtube.com',
        'm.youtube.com',
        'music.youtube.com',
        'youtube-nocookie.com',
        'www.youtube-nocookie.com',
    }:

        if parsed_url.path == '/watch':

            video_id = parse_qs(
                parsed_url.query
            ).get('v', [''])[0]

        else:

            path_parts = parsed_url.path.strip('/').split('/')

            if (
                len(path_parts) > 1
                and path_parts[0] in {'embed', 'shorts', 'live', 'v'}
            ):
                video_id = path_parts[1]

    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        return None

    api_key = os.getenv('yt_API')

    if not api_key:
        raise RuntimeError(
            'A variável de ambiente yt_API não está configurada'
        )

    response = requests.get(
        f'https://api.fetchtranscript.com/v1/videos/{video_id}',
        headers={'X-API-Key': api_key},
        timeout=10,
    )

    response.raise_for_status()

    info = response.json()

    if (
        not isinstance(info, dict)
        or not isinstance(info.get('title'), str)
        or not isinstance(info.get('duration'), (int, float))
        or isinstance(info.get('duration'), bool)
        or info['duration'] < 0
    ):
        raise requests.RequestException(
            'A API retornou metadados inválidos'
        )

    return {
        'titulo': info['title'],
        'youtube_id': info.get('video_id', video_id),
        'duracao': info['duration'],
    }


# ==================================
# HEALTH CHECK
# ==================================

@app.route('/health', methods=['GET'])
def health():

    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'service': 'projetopadock-api'
    }), 200


# ==================================
# HOME
# ==================================

@app.route('/', methods=['GET'])
def home():

    return jsonify({
        'message': 'Welcome to Projeto tv teste API',
        'version': '1.0.0',
        'environment': os.getenv('FLASK_ENV', 'development')
    }), 200


# ==================================
# PROGRAMAÇÃO ATUAL
# ==================================

@app.route('/canal/agora', methods=['GET'])
def canal_agora():

    try:

        # Carrega o canal e os vídeos diretamente do Neon
        canal = carregar_canal()

        if not canal or not canal["videos"]:

            return jsonify({
                "erro": "Canal sem vídeos"
            }), 404

        videos = canal["videos"]

        # Soma a duração de todos os vídeos
        duracao_total = sum(
            video["duracao"] for video in videos
        )

        if duracao_total <= 0:

            return jsonify({
                "erro": "Duração total da programação inválida"
            }), 500

        # Calcula o tempo desde 00:00
        tempo_decorrido = get_tempo_desde_inicio_do_dia()

        # Mantém a programação em repetição contínua
        tempo_atual = tempo_decorrido % duracao_total

        # Identifica o vídeo atual
        acumulado = 0

        for i, video in enumerate(videos):

            if tempo_atual < acumulado + video["duracao"]:

                segundo = tempo_atual - acumulado

                # Identifica o próximo vídeo
                proximo = videos[(i + 1) % len(videos)]

                return jsonify({
                    "canal": canal["nome"],
                    "video_atual": video["titulo"],
                    "youtube_id": video["youtube_id"],
                    "segundo_atual": segundo,
                    "proximo_video": proximo["titulo"],
                    "proximo_youtube_id": proximo["youtube_id"]
                }), 200

            acumulado += video["duracao"]

        return jsonify({
            "erro": "Não foi possível identificar o vídeo atual"
        }), 500

    except Exception as e:

        return jsonify({
            "erro": str(e)
        }), 500


# ==================================
# LISTAR CANAIS
# ==================================

@app.route('/canais', methods=['GET'])
def listar_canais():

    try:

        canais = db_listar_canais()

        return jsonify([
            {
                "nome": canal["nome"],
                "descricao": canal.get("descricao", ""),
                "total_videos": len(canal.get("videos", [])),
                "duracao_total_segundos": sum(
                    video["duracao"]
                    for video in canal.get("videos", [])
                ),
                "agora": get_video_atual(canal.get("videos", []))
            }
            for canal in canais
        ]), 200

    except Exception as e:

        return jsonify({
            "erro": str(e)
        }), 500


# ==================================
# ADICIONAR NOVO CANAL
# ==================================

@app.route('/canais', methods=['POST'])
def adicionar_canal():

    try:

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({
                "sucesso": False,
                "erro": "Envie os dados do canal."
            }), 400

        nome = data.get("nome")
        descricao = data.get("descricao", "")

        if not isinstance(nome, str) or not nome.strip():

            return jsonify({
                "sucesso": False,
                "erro": "O nome do canal é obrigatório."
            }), 400

        if not isinstance(descricao, str):

            return jsonify({
                "sucesso": False,
                "erro": "A descrição precisa ser um texto."
            }), 400

        canal = db_adicionar_canal(
            nome.strip(),
            descricao.strip()
        )

        return jsonify({
            "sucesso": True,
            "mensagem": "Canal cadastrado com sucesso.",
            "canal": canal
        }), 201

    except Exception as e:

        return jsonify({
            "sucesso": False,
            "erro": str(e)
        }), 500


# ==================================
# LISTAR VÍDEOS DO CANAL
# ==================================

@app.route('/canal/videos', methods=['GET'])
def listar_videos():

    try:

        # Busca os vídeos diretamente do Neon
        canal = carregar_canal()

        if not canal:

            return jsonify({
                "erro": "Canal não encontrado"
            }), 404

        videos = canal["videos"]

        return jsonify({
            "canal": canal["nome"],
            "total_videos": len(videos),
            "duracao_total_segundos": sum(
                video["duracao"] for video in videos
            ),
            "videos": videos
        }), 200

    except Exception as e:

        return jsonify({
            "erro": str(e)
        }), 500


# ==================================
# LISTAR VÍDEOS DE UM CANAL
# ==================================

@app.route('/canais/<int:canal_id>/videos', methods=['GET'])
def listar_videos_do_canal(canal_id):

    try:

        canal = db_buscar_canal(canal_id)

        if not canal:

            return jsonify({
                "erro": "Canal não encontrado"
            }), 404

        videos = db_listar_videos(canal_id)

        return jsonify({
            "canal": canal["nome"],
            "total_videos": len(videos),
            "duracao_total_segundos": sum(
                video["duracao"] for video in videos
            ),
            "videos": videos
        }), 200

    except Exception as e:

        return jsonify({
            "erro": str(e)
        }), 500


# ==================================
# ADICIONAR VÍDEO À PROGRAMAÇÃO
# ==================================

@app.route('/canal/adicionar-video', methods=['POST'])
def adicionar_video():

    try:

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({
                'erro': 'Dados incompletos. Necessário: titulo, youtube_id, duracao'
            }), 400

        titulo = data.get('titulo')
        youtube_id = data.get('youtube_id')
        duracao = data.get('duracao')
        canal_id = data.get('canal_id')

        if not all([titulo, youtube_id, duracao]) or canal_id is None:

            return jsonify({
                'erro': 'Dados incompletos. Necessário: titulo, youtube_id, duracao, canal_id'
            }), 400

        if isinstance(canal_id, bool) or not isinstance(canal_id, int) or canal_id <= 0:

            return jsonify({
                'erro': 'O canal_id precisa ser um número inteiro maior que zero'
            }), 400

        canal = db_buscar_canal(canal_id)

        if not canal:

            return jsonify({
                'erro': 'Canal não encontrado'
            }), 404

        # Converte a duração para inteiro
        duracao = int(duracao)

        if duracao <= 0:

            return jsonify({
                'erro': 'A duração precisa ser maior que zero'
            }), 400

        # Insere o vídeo diretamente no Neon
        novo_video = db_adicionar_video(
            titulo,
            youtube_id,
            duracao,
            canal_id
        )

        if not novo_video:

            return jsonify({
                'erro': 'Não foi possível adicionar o vídeo'
            }), 500

        return jsonify({
            'sucesso': True,
            'mensagem': 'Vídeo adicionado à programação com sucesso.'
        }), 200

    except ValueError:

        return jsonify({
            'erro': 'A duração precisa ser um número inteiro válido'
        }), 400

    except Exception as e:

        return jsonify({
            'erro': str(e)
        }), 500


# ==================================
# REMOVER VÍDEO DA PROGRAMAÇÃO
# ==================================

@app.route('/canais/<int:canal_id>/videos/<int:indice>', methods=['DELETE'])
def remover_video(canal_id, indice):

    try:

        # Consulta os vídeos atuais no Neon
        canal = db_buscar_canal(canal_id)

        if not canal:

            return jsonify({
                'erro': 'Canal não encontrado'
            }), 404

        videos = db_listar_videos(canal_id)

        # Valida o índice
        if indice < 0 or indice >= len(videos):

            return jsonify({
                'erro': f'Índice inválido. Total de vídeos: {len(videos)}'
            }), 404

        # Remove o vídeo diretamente do Neon
        video_removido = db_remover_video(indice, canal_id)

        if not video_removido:

            return jsonify({
                'erro': 'Não foi possível remover o vídeo'
            }), 500

        # Consulta novamente para obter a quantidade atualizada
        total_videos = len(db_listar_videos(canal_id))

        return jsonify({
            'sucesso': True,
            'mensagem': 'Vídeo removido da programação.',
            'video_removido': video_removido,
            'total_videos': total_videos
        }), 200

    except Exception as e:

        return jsonify({
            'erro': str(e)
        }), 500


# ==================================
# TROCAR POSIÇÃO DE DOIS VÍDEOS
# ==================================

@app.route('/canal/trocar-videos', methods=['PUT'])
def trocar_videos():

    try:

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({
                'sucesso': False,
                'erro': 'Informe posicao_1 e posicao_2.'
            }), 400

        posicao_1 = data.get('posicao_1')
        posicao_2 = data.get('posicao_2')
        canal_id = data.get('canal_id')

        # Valida as posições recebidas
        if (
            isinstance(posicao_1, bool)
            or not isinstance(posicao_1, int)
            or isinstance(posicao_2, bool)
            or not isinstance(posicao_2, int)
            or posicao_1 < 1
            or posicao_2 < 1
            or canal_id is None
        ):

            return jsonify({
                'sucesso': False,
                'erro': 'As posições precisam ser números inteiros maiores que zero.'
            }), 400

        if isinstance(canal_id, bool) or not isinstance(canal_id, int) or canal_id <= 0:

            return jsonify({
                'sucesso': False,
                'erro': 'O canal_id precisa ser um número inteiro maior que zero.'
            }), 400

        canal = db_buscar_canal(canal_id)

        if not canal:

            return jsonify({
                'sucesso': False,
                'erro': 'Canal não encontrado.'
            }), 404

        if posicao_1 == posicao_2:

            return jsonify({
                'sucesso': False,
                'erro': 'As posições precisam ser diferentes.'
            }), 400

        # Executa a troca diretamente no Neon
        resultado = db_trocar_videos(
            posicao_1,
            posicao_2,
            canal_id
        )

        if resultado is None:

            return jsonify({
                'sucesso': False,
                'erro': 'Uma ou ambas as posições não foram encontradas.'
            }), 404

        return jsonify({
            'sucesso': True,
            'mensagem': 'Ordem dos vídeos alterada com sucesso.'
        }), 200

    except Exception as e:

        return jsonify({
            'sucesso': False,
            'erro': str(e)
        }), 500


# ==================================
# EXTRAIR DADOS DO YOUTUBE
# ==================================

@app.route('/youtube/extrair', methods=['POST'])
def youtube_extrair():

    try:

        data = request.get_json(silent=True) or {}

        url = data.get('url') if isinstance(data, dict) else None

        if not isinstance(url, str) or not url.strip():

            return jsonify({
                'erro': 'URL do YouTube não fornecida'
            }), 400

        url = url.strip()

        resultado = extrair_dados_youtube(url)

        if resultado is None:

            return jsonify({
                'erro': 'URL do YouTube inválida'
            }), 400

        return jsonify({
            'sucesso': True,
            'dados': resultado
        }), 200

    except requests.RequestException as e:

        return jsonify({
            'erro': f'Falha ao consultar a API FetchTranscript: {e}'
        }), 502

    except Exception as e:

        return jsonify({
            'erro': str(e)
        }), 500


# ==================================
# TESTAR CONEXÃO COM NEON
# ==================================

@app.route('/database/health', methods=['GET'])
def database_health():

    resultado = testar_conexao()

    if resultado["sucesso"]:

        return jsonify({
            "status": "connected",
            "mensagem": "Conexão com Neon PostgreSQL estabelecida",
            "database": resultado["banco"],
            "usuario": resultado["usuario"],
            "versao": resultado["versao"]
        }), 200

    return jsonify({
        "status": "error",
        "mensagem": "Não foi possível conectar ao banco de dados",
        "erro": resultado["erro"]
    }), 503


# ==================================
# TESTAR LEITURA DOS DADOS DO NEON
# ==================================

@app.route('/database/testar-dados', methods=['GET'])
def database_testar_dados():

    try:

        canal = carregar_canal()

        if not canal:

            return jsonify({
                "sucesso": False,
                "erro": "Canal não encontrado no banco"
            }), 404

        videos = canal["videos"]

        return jsonify({
            "sucesso": True,
            "mensagem": "Dados carregados do Neon com sucesso",
            "canal": canal["nome"],
            "descricao": canal["descricao"],
            "total_videos": len(videos),
            "duracao_total_segundos": sum(
                video["duracao"] for video in videos
            ),
            "videos": videos
        }), 200

    except Exception as e:

        return jsonify({
            "sucesso": False,
            "erro": str(e)
        }), 500


# ==================================
# INICIALIZAÇÃO
# ==================================

if __name__ == '__main__':

    host = os.getenv('FLASK_HOST', '0.0.0.0')
    port = int(os.getenv('FLASK_PORT', 5000))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'

    print('🚀 Iniciando Projeto Padock API')
    print(f'   Host: {host}')
    print(f'   Port: {port}')
    print(f'   Debug: {debug}')

    app.run(
        host=host,
        port=port,
        debug=debug
    )
