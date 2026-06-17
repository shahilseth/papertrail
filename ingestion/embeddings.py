"""Local embedding model wrapper (BAAI/bge-small-en-v1.5, 384-dim)."""

import os

from sentence_transformers import SentenceTransformer

_model = None


def get_model():
    global _model
    if _model is None:
        model_name = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
        _model = SentenceTransformer(model_name)
    return _model


def embedding_dimension():
    return get_model().get_sentence_embedding_dimension()


def embed_texts(texts, batch_size=32):
    model = get_model()
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=False,
        normalize_embeddings=True,
    )
    return embeddings.tolist()
