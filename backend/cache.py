import hashlib
import chromadb


class TranslationCache:
    def __init__(self, persist: bool = False, path: str = ".cache/chromadb"):
        if persist:
            self._client = chromadb.PersistentClient(path=path)
        else:
            self._client = chromadb.EphemeralClient()
        self._collection = self._client.get_or_create_collection("translations")

    def _key(self, source_lang: str, target_lang: str, code: str) -> str:
        return hashlib.sha256(
            f"{source_lang}\x00{target_lang}\x00{code}".encode()
        ).hexdigest()

    def get(self, source_lang: str, target_lang: str, code: str) -> str | None:
        key = self._key(source_lang, target_lang, code)
        results = self._collection.get(where={"key": key})
        docs = results.get("documents") or []
        return docs[0] if docs else None

    def set(self, source_lang: str, target_lang: str, code: str, translation: str) -> None:
        key = self._key(source_lang, target_lang, code)
        self._collection.upsert(
            documents=[translation],
            metadatas=[{"key": key}],
            ids=[key],
        )
