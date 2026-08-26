import chromadb
from chromadb.config import Settings as ChromaSettings
from app.config.settings import settings

chroma_client = None


def get_chroma_client():
    global chroma_client
    if chroma_client is None:
        chroma_client = chromadb.PersistentClient(
            path=settings.CHROMADB_PATH,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return chroma_client


def get_or_create_collection(name: str):
    client = get_chroma_client()
    try:
        return client.get_collection(name)
    except ValueError:
        return client.create_collection(name)
