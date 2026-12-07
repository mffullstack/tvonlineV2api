
from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import datetime, time as datetime_time
import os
import time
import yt_dlp

app = Flask(__name__)
CORS(
    app,
    resources={
        r"^/$": {"methods": ["GET", "OPTIONS"]},
        r"^/(?:health|canal/agora|canais|canal/videos)$": {
            "methods": ["GET", "OPTIONS"]
        },
        r"^/(?:canal/adicionar-video|youtube/extrair)$": {
            "methods": ["POST", "OPTIONS"]
        },
        r"^/canal/remover-video/[0-9]+$": {
            "methods": ["DELETE", "OPTIONS"]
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
    Calcula os segundos desde 00:00 (meia-noite) de hoje.
    Independente de quando a API inicia ou reinicia.
    """
    agora = datetime.now()
    inicio_do_dia = datetime.combine(agora.date(), datetime_time())
    tempo_decorrido = (agora - inicio_do_dia).total_seconds()
    return int(tempo_decorrido)


# ==================================
# FUNÇÃO PARA EXTRAIR DADOS YOUTUBE
# ==================================

def extrair_dados_youtube(url):
    try:
        ydl_opts = {
            'quiet': True,
            'extract_flat': False,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            return {
                'titulo': info.get('title', 'Título desconhecido'),
                'youtube_id': info.get('id', ''),
                'duracao': info.get('duration', 0)
            }
    except Exception as e:
        return None


# ==================================
# PROGRAMAÇÃO DO CANAL
# ==================================

canal = {
    "nome": "Clàssicos do Boomerang",
    "descricao": "Programação com desenhos e animações clássicas",

    "videos": [
        
        {
            "titulo": "Hanna Barbera - Maratona de Desenhos",
            "youtube_id": "60ptmduFeog",
            "duracao": 4487
        },
        {
            "titulo": "Grandes clássicos",
            "youtube_id": "GDau-RSkDG8",
            "duracao": 5584
        },
        {
            "titulo": "Os Flinstones",
            "youtube_id": "44nVuEkn2TQ",
            "duracao": 4615
        },
        {
            "titulo": "Jonny Quest",
            "youtube_id": "2gmfRrL3BBg",
            "duracao": 1320
        },

         {
            "titulo": "Viagem ao centro da Terra",
            "youtube_id": "pKfEF2qTgko",
            "duracao": 1236
        }, 


           {
            "titulo": "Riquinho",
            "youtube_id": "Zp__Gh0_YYY",
            "duracao": 709
        },

          {
            "titulo": "O Gavião - Heróis da DC Comics",
            "youtube_id": "LWEFIN5PE1M",
            "duracao": 1241
        }, 

        {
            "titulo": "DuckTales - Os caçadores de Aventura",
            "youtube_id": "RPwGa2HAo44",
            "duracao": 1371
         },


        {
            "titulo": "Dino Boy (1966)",
            "youtube_id": "kTtnfNmS0_4",
            "duracao": 411
         },


            {
            "titulo": "ZORRO",
            "youtube_id": "yT1FAzNkPTY",
            "duracao": 1524
         },


             {
            "titulo": "HOMEM PÁSSARO",
            "youtube_id": "5AIS88-ooFc",
            "duracao": 724
            },


             {
            "titulo": "Galaxy Trio",
            "youtube_id": "qQ9qn_UJtF0",
            "duracao": 203
            },


            {
            "titulo": "Scooby doo e scobby Loo",
            "youtube_id": "n5mwarF-dek",
            "duracao": 2603
            },

           
            {
            "titulo": "O Besouro Verde (seriado 1966)",
            "youtube_id": "co6Uk_6U53g",
            "duracao": 1480
            },

            {
            "titulo": "ZORRO - Episódio 3: Zorro parte para a missão",
            "youtube_id": "spVLyfEJIYY",
            "duracao": 1525
            }, 
            
            {
            "titulo": "ARMADILHA PARA AS PANTERAS* DUBLADO",
            "youtube_id": "rYbRdPoRpHU",
            "duracao": 2899
            },

             {
            "titulo": "Família Urso",
            "youtube_id": "s0aSu4KAZ9I",
            "duracao": 9137
            },
            
            {
            "titulo": "Daniel Boone",
            "youtube_id": "V-TVjKeO0o8",
            "duracao": 2945
            },
            
            {
            "titulo": "Viagem ao Fundo Do Mar",
            "youtube_id": "dY1BbhYxdw8",
            "duracao": 3038
            },
            




            
      


        



        
        
    ]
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

    videos = canal["videos"]

    if not videos:
        return jsonify({
            "erro": "Canal sem vídeos"
        }), 404

    # Soma a duração de todos os vídeos
    duracao_total = sum(video["duracao"] for video in videos)

    # Calcula o tempo desde 00:00 de hoje (meia-noite)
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


# ==================================
# LISTAR CANAIS
# ==================================

@app.route('/canais', methods=['GET'])
def listar_canais():
    videos = canal["videos"]

    if not videos:
        return jsonify({
            "erro": "Canal sem vídeos"
        }), 404

    # Soma a duração de todos os vídeos
    duracao_total = sum(video["duracao"] for video in videos)

    # Calcula o tempo desde 00:00 de hoje (meia-noite)
    tempo_decorrido = get_tempo_desde_inicio_do_dia()

    # Mantém a programação em repetição contínua
    tempo_atual = tempo_decorrido % duracao_total

    # Identifica o vídeo atual
    acumulado = 0
    video_atual_info = None

    for i, video in enumerate(videos):
        if tempo_atual < acumulado + video["duracao"]:
            segundo = tempo_atual - acumulado
            proximo = videos[(i + 1) % len(videos)]
            video_atual_info = {
                "titulo": video["titulo"],
                "youtube_id": video["youtube_id"],
                "segundo_atual": segundo,
                "proximo_video": proximo["titulo"],
                "proximo_youtube_id": proximo["youtube_id"]
            }
            break
        acumulado += video["duracao"]

    return jsonify({
        "nome": canal["nome"],
        "descricao": canal.get("descricao", ""),
        "total_videos": len(canal["videos"]),
        "duracao_total_segundos": duracao_total,
        "agora": video_atual_info
    }), 200


# ==================================
# LISTAR VÍDEOS DO CANAL
# ==================================

@app.route('/canal/videos', methods=['GET'])
def listar_videos():
    return jsonify({
        "canal": canal["nome"],
        "total_videos": len(canal["videos"]),
        "duracao_total_segundos": sum(v["duracao"] for v in canal["videos"]),
        "videos": canal["videos"]
    }), 200


# ==================================
# ADICIONAR VÍDEO À PROGRAMAÇÃO
# ==================================

@app.route('/canal/adicionar-video', methods=['POST'])
def adicionar_video():
    try:
        data = request.get_json()

        titulo = data.get('titulo')
        youtube_id = data.get('youtube_id')
        duracao = data.get('duracao')

        if not all([titulo, youtube_id, duracao]):
            return jsonify({
                'erro': 'Dados incompletos. Necessário: titulo, youtube_id, duracao'
            }), 400

        novo_video = {
            'titulo': titulo,
            'youtube_id': youtube_id,
            'duracao': int(duracao)
        }

        canal["videos"].append(novo_video)

        return jsonify({
            'sucesso': True,
            'mensagem': f'Vídeo "{titulo}" adicionado à programação',
            'video': novo_video,
            'total_videos': len(canal["videos"])
        }), 201

    except Exception as e:
        return jsonify({
            'erro': str(e)
        }), 500


# ==================================
# REMOVER VÍDEO DA PROGRAMAÇÃO
# ==================================

@app.route('/canal/remover-video/<int:indice>', methods=['DELETE'])
def remover_video(indice):
    try:
        if indice < 0 or indice >= len(canal["videos"]):
            return jsonify({
                'erro': f'Índice inválido. Total de vídeos: {len(canal["videos"])}'
            }), 404

        video_removido = canal["videos"].pop(indice)

        return jsonify({
            'sucesso': True,
            'mensagem': f'Vídeo "{video_removido["titulo"]}" removido',
            'video_removido': video_removido,
            'total_videos': len(canal["videos"])
        }), 200

    except Exception as e:
        return jsonify({
            'erro': str(e)
        }), 500


# ==================================
# EXTRAIR DADOS DO YOUTUBE
# ==================================

@app.route('/youtube/extrair', methods=['POST'])
def youtube_extrair():
    try:
        data = request.get_json()
        url = data.get('url')

        if not url:
            return jsonify({
                'erro': 'URL do YouTube não fornecida'
            }), 400

        resultado = extrair_dados_youtube(url)

        if resultado is None:
            return jsonify({
                'erro': 'Não foi possível extrair dados da URL'
            }), 400

        return jsonify({
            'sucesso': True,
            'dados': resultado
        }), 200

    except Exception as e:
        return jsonify({
            'erro': str(e)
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

    app.run(host=host, port=port, debug=debug)

