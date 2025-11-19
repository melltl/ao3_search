import os
import os
from typing import List, Dict, Any

try:
    import chromadb
    from chromadb.config import Settings
except Exception:
    chromadb = None

from openai import OpenAI

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
CHROMA_PERSIST = os.getenv("CHROMA_PERSIST_DIR", "./chromadb")


def _get_client(collection_name: str = "ao3_works"):
    if chromadb is None:
        raise RuntimeError("chromadb is not installed or could not be imported")

    # Try the straightforward client creation. Newer Chroma versions may require
    # a different initialization pattern; capture warnings/errors and provide
    # clear instructions to the user.
    try:
        client = chromadb.Client(Settings(chroma_db_impl="duckdb+parquet", persist_directory=CHROMA_PERSIST))
        coll = client.get_or_create_collection(name=collection_name)
        return client, coll
    except Exception as e:
        # If there's an old persistence directory, give explicit migration instructions
        msg = str(e)
        # If the persist dir exists, recommend migration or deletion
        if CHROMA_PERSIST and os.path.exists(CHROMA_PERSIST):
            raise RuntimeError(
                "ChromaDB persistence detected but the installed chromadb appears to use a deprecated configuration.\n"
                "Options:\n"
                "  1) If you don't need existing data, delete the folder '{persist}' and restart the app.\n"
                "     Windows PowerShell: Remove-Item -Recurse -Force {persist}\n"
                "  2) If you want to preserve/migrate data, install the migration tool and run it:\n"
                "     pip install chroma-migrate\n"
                "     chroma-migrate\n"
                "  3) Alternatively, upgrade/downgrade chromadb to a compatible version.\n"
                "Original error: {orig}\n"
                .format(persist=CHROMA_PERSIST, orig=msg)
            )
        # Otherwise, raise the original error
        raise


def _get_openai_client():
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is required for embeddings")
    return OpenAI(api_key=OPENAI_API_KEY)


def _get_embeddings(texts: List[str]) -> List[List[float]]:
    """Call OpenAI embeddings API and return list of vectors."""
    if not texts:
        return []
    client = _get_openai_client()
    resp = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    # resp.data is a list with {'embedding': [...]} entries
    embeddings = [item["embedding"] for item in resp.data]
    return embeddings


def upsert_works(works: List[Dict[str, Any]], collection_name: str = "ao3_works"):
    """Upsert a list of works into ChromaDB collection, computing embeddings via OpenAI."""
    if not works:
        return
    client, coll = _get_client(collection_name)

    ids = [w.get("url") or f"work:{i}" for i, w in enumerate(works)]
    documents = [(w.get("summary") or w.get("title") or "") for w in works]
    metadatas = [{"title": w.get("title"), "author": w.get("author"), "tags": w.get("tags", [])} for w in works]

    # compute embeddings in batches (simple approach)
    embeddings = _get_embeddings(documents)

    coll.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)


def semantic_search(query: str, n_results: int = 8, collection_name: str = "ao3_works"):
    """Perform a semantic search in the ChromaDB collection using OpenAI embeddings for the query."""
    client, coll = _get_client(collection_name)
    q_emb = _get_embeddings([query])[0]
    resp = coll.query(query_embeddings=[q_emb], n_results=n_results)

    results = []
    ids = resp.get("ids", [[]])[0]
    distances = resp.get("distances", [[]])[0]
    metadatas = resp.get("metadatas", [[]])[0]
    documents = resp.get("documents", [[]])[0]

    for i, id_ in enumerate(ids):
        results.append({
            "id": id_,
            "score": distances[i] if i < len(distances) else None,
            "metadata": metadatas[i] if i < len(metadatas) else {},
            "document": documents[i] if i < len(documents) else "",
        })

    return results
    return results
