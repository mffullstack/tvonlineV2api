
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
# ADICIONAR NOVO CANAL
# ==========================================

def adicionar_canal(nome, descricao=""):
    with engine.begin() as conn:
        resultado = conn.execute(
            text("""
                INSERT INTO canais (nome, descricao)
                VALUES (:nome, :descricao)
                RETURNING id, nome, descricao
            """),
            {
                "nome": nome,
                "descricao": descricao
            }
        )

        return dict(resultado.mappings().one())


# ==========================================
# LISTAR TODOS OS CANAIS
# ==========================================

def listar_canais():

    with engine.connect() as conn:

        resultado = conn.execute(
            text("""
                SELECT
                    c.id,
                    c.nome,
                    c.descricao,
                    v.titulo,
                    v.youtube_id,
                    v.duracao
                FROM canais c
                LEFT JOIN videos v ON v.canal_id = c.id
                ORDER BY c.id ASC, v.ordem ASC
            """)
        )

        canais = {}

        for linha in resultado.fetchall():
            if linha.id not in canais:
                canais[linha.id] = {
                    "id": linha.id,
                    "nome": linha.nome,
                    "descricao": linha.descricao,
                    "videos": []
                }

            if linha.titulo is not None:
                canais[linha.id]["videos"].append({
                    "titulo": linha.titulo,
                    "youtube_id": linha.youtube_id,
                    "duracao": linha.duracao
                })

        return list(canais.values())


# ==========================================
# BUSCAR INFORMAÇÕES DO CANAL
# ==========================================

def buscar_canal(canal_id=CANAL_ID):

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
            {"canal_id": canal_id}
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

def listar_videos(canal_id=CANAL_ID):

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
            {"canal_id": canal_id}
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

def adicionar_video(titulo, youtube_id, duracao, canal_id=CANAL_ID):

    with engine.begin() as conn:

        # Verifica se o canal existe
        canal = conn.execute(
            text("""
                SELECT id
                FROM canais
                WHERE id = :canal_id
            """),
            {"canal_id": canal_id}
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
            {"canal_id": canal_id}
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
                "canal_id": canal_id,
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

def remover_video(indice, canal_id=CANAL_ID):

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
                "canal_id": canal_id,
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
                "canal_id": canal_id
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
                "canal_id": canal_id
            }
        )

    return video_removido


# ==========================================
# TROCAR POSIÇÃO DE DOIS VÍDEOS
# ==========================================

def trocar_videos(posicao_1, posicao_2, canal_id=CANAL_ID):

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
                "canal_id": canal_id,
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
            {"canal_id": canal_id}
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
                "canal_id": canal_id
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
                "canal_id": canal_id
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
                "canal_id": canal_id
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
