
import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv

# ==========================================
# CONFIGURAÇÃO
# ==========================================

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL não foi configurada no arquivo .env"
    )

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql://",
        1
    )

# ID do canal utilizado atualmente pela TV
CANAL_ID = 1

# ==========================================
# CONEXÃO COM NEON POSTGRESQL
# ==========================================

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    pool_size=5,
    max_overflow=2,
    connect_args={
        "connect_timeout": 10
    }
)


# ==========================================
# TESTAR CONEXÃO COM O BANCO
# ==========================================

def testar_conexao():

    try:
        with engine.connect() as conn:

            resultado = conn.execute(
                text("""
                    SELECT
                        current_database() AS banco,
                        current_user AS usuario,
                        version() AS versao
                """)
            )

            dados = resultado.fetchone()

            return {
                "sucesso": True,
                "banco": dados.banco,
                "usuario": dados.usuario,
                "versao": dados.versao
            }

    except SQLAlchemyError as erro:

        return {
            "sucesso": False,
            "erro": str(erro)
        }


# ==========================================
# BUSCAR INFORMAÇÕES DO CANAL
# ==========================================

def buscar_canal():

    with engine.connect() as conn:

        resultado = conn.execute(
            text("""
                SELECT
                    id,
                    nome,
                    descricao
                FROM canais
                WHERE id = :canal_id
            """),
            {"canal_id": CANAL_ID}
        )

        canal = resultado.fetchone()

        if not canal:
            return None

        return {
            "id": canal.id,
            "nome": canal.nome,
            "descricao": canal.descricao
        }


# ==========================================
# LISTAR VÍDEOS DO CANAL
# ==========================================

def listar_videos():

    with engine.connect() as conn:

        resultado = conn.execute(
            text("""
                SELECT
                    id,
                    titulo,
                    youtube_id,
                    duracao
                FROM videos
                WHERE canal_id = :canal_id
                ORDER BY ordem ASC
            """),
            {"canal_id": CANAL_ID}
        )

        videos = resultado.fetchall()

        return [
            {
                "titulo": video.titulo,
                "youtube_id": video.youtube_id,
                "duracao": video.duracao
            }
            for video in videos
        ]


# ==========================================
# BUSCAR CANAL COM SUA PROGRAMAÇÃO
# ==========================================

def carregar_canal():

    canal = buscar_canal()

    if not canal:
        return None

    canal["videos"] = listar_videos()

    # Mantém a mesma estrutura do dicionário
    # utilizado anteriormente no app.py

    return {
        "nome": canal["nome"],
        "descricao": canal["descricao"],
        "videos": canal["videos"]
    }


# ==========================================
# ADICIONAR VÍDEO À PROGRAMAÇÃO
# ==========================================

def adicionar_video(titulo, youtube_id, duracao):

    with engine.begin() as conn:

        # Verifica se o canal existe
        canal = conn.execute(
            text("""
                SELECT id
                FROM canais
                WHERE id = :canal_id
            """),
            {"canal_id": CANAL_ID}
        ).fetchone()

        if not canal:
            raise ValueError("Canal não encontrado")

        # Descobre a próxima posição da programação
        resultado = conn.execute(
            text("""
                SELECT COALESCE(MAX(ordem), 0) + 1
                FROM videos
                WHERE canal_id = :canal_id
            """),
            {"canal_id": CANAL_ID}
        )

        proxima_ordem = resultado.scalar_one()

        # Insere o vídeo
        conn.execute(
            text("""
                INSERT INTO videos (
                    canal_id,
                    titulo,
                    youtube_id,
                    duracao,
                    ordem
                )
                VALUES (
                    :canal_id,
                    :titulo,
                    :youtube_id,
                    :duracao,
                    :ordem
                )
            """),
            {
                "canal_id": CANAL_ID,
                "titulo": titulo,
                "youtube_id": youtube_id,
                "duracao": duracao,
                "ordem": proxima_ordem
            }
        )

    return {
        "titulo": titulo,
        "youtube_id": youtube_id,
        "duracao": duracao
    }


# ==========================================
# REMOVER VÍDEO DA PROGRAMAÇÃO
# ==========================================

def remover_video(indice):

    with engine.begin() as conn:

        # Localiza o vídeo pela posição da programação
        resultado = conn.execute(
            text("""
                SELECT
                    id,
                    titulo,
                    youtube_id,
                    duracao,
                    ordem
                FROM videos
                WHERE canal_id = :canal_id
                ORDER BY ordem ASC
                LIMIT 1 OFFSET :indice
            """),
            {
                "canal_id": CANAL_ID,
                "indice": indice
            }
        )

        video = resultado.fetchone()

        if not video:
            return None

        # Guarda os dados do vídeo removido
        video_removido = {
            "titulo": video.titulo,
            "youtube_id": video.youtube_id,
            "duracao": video.duracao
        }

        ordem_removida = video.ordem

        # Exclui o registro
        conn.execute(
            text("""
                DELETE FROM videos
                WHERE id = :video_id
            """),
            {"video_id": video.id}
        )

        # Evita colisões com a restrição UNIQUE
        # durante a reorganização das posições.
        deslocamento = 1000000

        conn.execute(
            text("""
                UPDATE videos
                SET ordem = ordem + :deslocamento
                WHERE canal_id = :canal_id
            """),
            {
                "deslocamento": deslocamento,
                "canal_id": CANAL_ID
            }
        )

        # Reorganiza as posições mantendo a sequência
        conn.execute(
            text("""
                UPDATE videos
                SET ordem = ordem - :deslocamento
                    - CASE
                        WHEN ordem - :deslocamento > :ordem_removida
                        THEN 1
                        ELSE 0
                      END
                WHERE canal_id = :canal_id
            """),
            {
                "deslocamento": deslocamento,
                "ordem_removida": ordem_removida,
                "canal_id": CANAL_ID
            }
        )

    return video_removido


# ==========================================
# TROCAR POSIÇÃO DE DOIS VÍDEOS
# ==========================================

def trocar_videos(posicao_1, posicao_2):

    if posicao_1 == posicao_2:
        return None

    with engine.begin() as conn:

        # Localiza os dois vídeos pelas posições
        resultado = conn.execute(
            text("""
                SELECT
                    id,
                    titulo,
                    youtube_id,
                    duracao,
                    ordem
                FROM videos
                WHERE canal_id = :canal_id
                  AND ordem IN (:posicao_1, :posicao_2)
            """),
            {
                "canal_id": CANAL_ID,
                "posicao_1": posicao_1,
                "posicao_2": posicao_2
            }
        )

        videos = resultado.mappings().all()

        # Verifica se as duas posições existem
        if len(videos) != 2:
            return None

        video_1 = next(
            v for v in videos if v["ordem"] == posicao_1
        )

        video_2 = next(
            v for v in videos if v["ordem"] == posicao_2
        )

        # Busca a maior posição atual
        maior_ordem = conn.execute(
            text("""
                SELECT COALESCE(MAX(ordem), 0)
                FROM videos
                WHERE canal_id = :canal_id
            """),
            {"canal_id": CANAL_ID}
        ).scalar_one()

        # Cria uma posição temporária
        ordem_temporaria = maior_ordem + 1

        # Move o primeiro vídeo para a posição temporária
        conn.execute(
            text("""
                UPDATE videos
                SET ordem = :ordem
                WHERE id = :id
                  AND canal_id = :canal_id
            """),
            {
                "ordem": ordem_temporaria,
                "id": video_1["id"],
                "canal_id": CANAL_ID
            }
        )

        # Coloca o segundo vídeo na primeira posição
        conn.execute(
            text("""
                UPDATE videos
                SET ordem = :ordem
                WHERE id = :id
                  AND canal_id = :canal_id
            """),
            {
                "ordem": posicao_1,
                "id": video_2["id"],
                "canal_id": CANAL_ID
            }
        )

        # Coloca o primeiro vídeo na segunda posição
        conn.execute(
            text("""
                UPDATE videos
                SET ordem = :ordem
                WHERE id = :id
                  AND canal_id = :canal_id
            """),
            {
                "ordem": posicao_2,
                "id": video_1["id"],
                "canal_id": CANAL_ID
            }
        )

        return {
            "video_1": {
                "titulo": video_1["titulo"],
                "nova_ordem": posicao_2
            },
            "video_2": {
                "titulo": video_2["titulo"],
                "nova_ordem": posicao_1
            }
        }


# ==========================================
# ENCERRAR CONEXÕES
# ==========================================

def fechar_conexoes():
    engine.dispose()
