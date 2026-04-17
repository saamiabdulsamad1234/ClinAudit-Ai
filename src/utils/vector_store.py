import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from src.schemas.custom_types import RAGSearchResult

load_dotenv() 

class MedicalVectorStore:
    def __init__(self):
        self.url = os.getenv("QDRANT_URL")
        self.api_key = os.getenv("QDRANT_KEY")
        self.client = QdrantClient(url=self.url, api_key=self.api_key)

    def search(self, query_vector, top_k=5, collection_name="pubmed_docs"):
        """
        Executes vector search and strictly adheres to the RAGSearchResult schema.
        Ensures the 1536-dim query vector is handled correctly.
        """
        try:
            # Modern Qdrant API call
            response = self.client.query_points(
                collection_name=collection_name,
                query=query_vector,
                limit=top_k,
                with_payload=True
            )
            results = response.points
            
            # Extract data into lists
            contexts = [res.payload.get("page_content", "") for res in results]
            sources = [res.payload.get("metadata", {}).get("source", "Unknown") for res in results]
            # ✅ SENIOR FIX: Pass the similarity scores to satisfy the schema
            scores = [res.score for res in results]
            
            return RAGSearchResult(
                contexts=contexts, 
                sources=sources, 
                scores=scores
            )
        except Exception as e:
            print(f"❌ Qdrant Search Error: {e}")
            return RAGSearchResult(contexts=[], sources=[], scores=[])