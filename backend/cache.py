import hashlib
import chromadb


class TranslationCache:
    def __init__(self, persist: bool = False, path: str = ".cache/chromadb"):
        if persist:
            self._client = chromadb.PersistentClient(path=path)
        else:
            self._client = chromadb.EphemeralClient()
        self._translations = self._client.get_or_create_collection("translations")
        self._generations = self._client.get_or_create_collection("generations")
        self._agent_generations = self._client.get_or_create_collection("agent_generations")

    def _key(self, *parts: str) -> str:
        return hashlib.sha256("\x00".join(parts).encode()).hexdigest()

    def get(self, source_lang: str, target_lang: str, code: str) -> str | None:
        key = self._key(source_lang, target_lang, code)
        results = self._translations.get(ids=[key])
        docs = results.get("documents") or []
        return docs[0] if docs else None

    def set(self, source_lang: str, target_lang: str, code: str, translation: str) -> None:
        key = self._key(source_lang, target_lang, code)
        self._translations.upsert(
            documents=[translation],
            metadatas=[{"key": key}],
            ids=[key],
        )

    def get_generated(self, lang: str, prompt: str, *, agent: bool = False) -> str | None:
        collection = self._agent_generations if agent else self._generations
        key = self._key(lang, prompt)
        results = collection.get(ids=[key])
        docs = results.get("documents") or []
        return docs[0] if docs else None

    def set_generated(self, lang: str, prompt: str, code: str, *, agent: bool = False) -> None:
        collection = self._agent_generations if agent else self._generations
        key = self._key(lang, prompt)
        collection.upsert(
            documents=[code],
            metadatas=[{"key": key}],
            ids=[key],
        )
