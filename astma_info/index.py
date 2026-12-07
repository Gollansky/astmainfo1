"""Разбор текстового корпуса и сборка локального индекса Qdrant."""

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from astma_info.corpus import load_fragments
from astma_info.domain import DEFAULT_THRESHOLD, Fragment, Hit, SearchOptions
from astma_info.settings import ROOT, RUNTIME, Settings


class VectorIndex:
    def __init__(self, path: Path, embedder, embedding_model: str, corpus: Path = ROOT / "corpus"):
        self.client = QdrantClient(path=str(path), force_disable_check_same_thread=True)
        self.embedder = embedder
        self.embedding_model = embedding_model
        # EmbeddingGemma обучена различать документы и поисковые запросы по префиксам.
        uses_gemma = embedding_model.rsplit("/", 1)[-1].split(":", 1)[0] == "embeddinggemma"
        self.document_prefix = "title: none | text: " if uses_gemma else ""
        self.query_prefix = "task: search result | query: " if uses_gemma else ""
        self.corpus = corpus
        self.lock = RLock()
        self.collection = ""

    def build_index(self) -> int:
        fragments = load_fragments(self.corpus)
        # Имя коллекции включает отпечаток корпуса и модели. Готовый индекс переиспользуется.
        data = [asdict(fragment) for fragment in fragments]
        fingerprint = json.dumps(
            [self.embedding_model, self.document_prefix, data], ensure_ascii=False, sort_keys=True,
        )
        name = "corpus_" + hashlib.sha256(fingerprint.encode()).hexdigest()[:20]
        with self.lock:
            exists = self.client.collection_exists(name)
            if exists and self.client.count(name).count == len(fragments):
                self.collection = name
                return len(fragments)
            if exists:
                self.client.delete_collection(name)
            for start in range(0, len(fragments), 32):
                batch = fragments[start:start + 32]
                vectors = self.embedder([self.document_prefix + fragment.text for fragment in batch])
                if len(vectors) != len(batch) or not vectors[0]:
                    raise ValueError("Эмбеддер вернул некорректный набор векторов.")
                if start == 0:
                    self.client.create_collection(
                        name, vectors_config=models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE)
                    )
                self.client.upsert(
                    name,
                    points=[
                        models.PointStruct(id=str(uuid5(NAMESPACE_URL, fragment.id)), vector=vector, payload=payload)
                        for fragment, vector, payload in zip(batch, vectors, data[start:start + len(batch)], strict=True)
                    ],
                    wait=True,
                )
            self.collection = name
        return len(fragments)

    def search(self, question: str, options: SearchOptions, *, full_text: bool = False) -> list[Hit]:
        if not self.collection:
            self.build_index()
        vector = self.embedder([self.query_prefix + question])[0]
        scope = None if full_text else models.Filter(must=[
            models.FieldCondition(key="answerable", match=models.MatchValue(value=True))
        ])
        with self.lock:
            result = self.client.query_points(
                self.collection, query=vector, limit=options.limit, with_payload=True, query_filter=scope
            )
        # Сохраняем архив и попадания ниже порога для объяснимости поиска.
        return [Hit(Fragment(**point.payload), point.score) for point in result.points]


def main():
    from astma_info.ollama import Ollama

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build_index", "search"))
    parser.add_argument("question", nargs="?")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--full-text", action="store_true", help="Искать среди всех фрагментов публикаций.")
    args = parser.parse_args()
    if args.command == "search" and not args.question:
        parser.error("Для search передайте вопрос.")
    if not 0 <= args.threshold <= 1 or not 1 <= args.limit <= 12:
        parser.error("Порог должен быть от 0 до 1, limit от 1 до 12.")
    settings = Settings.from_env()
    index = VectorIndex(RUNTIME / "vectors", Ollama(settings).embed, settings.embed_model)
    try:
        count = index.build_index()
        if args.command == "build_index":
            print(f"Проиндексировано фрагментов: {count}\nИндекс Qdrant: {RUNTIME / 'vectors'}")
        else:
            for hit in index.search(
                args.question, SearchOptions(args.threshold, args.limit), full_text=args.full_text
            ):
                fragment = hit.fragment
                status = "архив" if fragment.archived else (
                    "выше порога" if hit.score >= args.threshold else "ниже порога"
                )
                print(f"{fragment.id}  v{fragment.version}  {hit.score:.3f}  {status}  {fragment.source}")
    finally:
        index.client.close()


if __name__ == "__main__":
    main()
