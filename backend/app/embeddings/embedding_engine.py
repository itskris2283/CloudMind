from typing import List, Dict, Any, Optional
from app.database.chroma import get_or_create_collection
from app.config.settings import settings


class EmbeddingEngine:
    def __init__(self):
        self.model = None
        self._model_name = settings.EMBEDDING_MODEL

    def _get_model(self):
        if self.model is None:
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer(self._model_name)
        return self.model

    def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        model = self._get_model()
        embeddings = model.encode(texts, show_progress_bar=False)
        return [emb.tolist() for emb in embeddings]

    async def index_resources(self, project_id: str, resources: List[Dict[str, Any]]):
        collection = get_or_create_collection(f"resource_embeddings")

        await self.delete_project_embeddings(project_id)

        texts = []
        ids = []
        metadatas = []

        for resource in resources:
            text = self._resource_to_text(resource)
            texts.append(text)
            resource_type = resource.get("type", "unknown").replace(".", "_")
            resource_name = resource.get("name", "unknown")
            ids.append(f"{project_id}_{resource_type}_{resource_name}")
            metadatas.append(
                {
                    "project_id": project_id,
                    "resource_name": resource.get("name", ""),
                    "resource_type": resource.get("type", ""),
                    "provider": resource.get("provider", ""),
                }
            )

        if texts:
            embeddings = self.generate_embeddings(texts)
            collection.add(
                embeddings=embeddings,
                documents=texts,
                ids=ids,
                metadatas=metadatas,
            )

    async def search(
        self, query: str, project_id: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        collection = get_or_create_collection(f"resource_embeddings")

        query_embedding = self.generate_embeddings([query])[0]
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={"project_id": project_id},
        )

        documents = []
        if results and results.get("documents"):
            for i, doc in enumerate(results["documents"][0]):
                documents.append(
                    {
                        "content": doc,
                        "metadata": results["metadatas"][0][i]
                        if results.get("metadatas")
                        else {},
                        "distance": results["distances"][0][i]
                        if results.get("distances")
                        else 0,
                    }
                )

        return documents

    async def delete_project_embeddings(self, project_id: str):
        collection = get_or_create_collection(f"resource_embeddings")
        collection.delete(where={"project_id": project_id})

    def _resource_to_text(self, resource: Dict[str, Any]) -> str:
        parts = [
            f"Resource type: {resource.get('type', 'unknown')}",
            f"Name: {resource.get('name', 'unknown')}",
            f"Provider: {resource.get('provider', 'unknown')}",
        ]
        if resource.get("properties"):
            props = resource["properties"]
            if isinstance(props, dict):
                for key, value in list(props.items())[:10]:
                    parts.append(f"{key}: {value}")
        if resource.get("tags"):
            tags = resource["tags"]
            if isinstance(tags, dict):
                parts.append(f"Tags: {', '.join(f'{k}={v}' for k, v in tags.items())}")
        if resource.get("purpose"):
            parts.append(f"Purpose: {resource['purpose']}")
        if resource.get("description"):
            parts.append(f"Description: {resource['description']}")

        return ". ".join(parts)
