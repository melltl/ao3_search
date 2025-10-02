from fastapi import FastAPI, Query
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
import faiss
import numpy as np


app = FastAPI(title="AO3 ")

model = SentenceTransformer("BAAI/bge-m3")

works = [
    {"id": 1, "title": "Fake Dating AU", "summary": "X e Y fingem namorar para enganar amigos", "url": "https://ao3.org/work/1"},
    {"id": 2, "title": "Enemies to Lovers", "summary": "Dois rivais descobrem sentimentos inesperados", "url": "https://ao3.org/work/2"},
    {"id": 3, "title": "Coffee Shop AU", "summary": "Um encontro casual em uma cafeteria muda tudo", "url": "https://ao3.org/work/3"},
    {"id": 4, "title": "Fake Relationship Drama", "summary": "Eles precisam fingir um relacionamento para salvar reputações", "url": "https://ao3.org/work/4"}
]


embeddings = model.encode([w["summary"] for w in works])
dim = embeddings.shape[1]
index = faiss.IndexFlatIP(dim)  
faiss.normalize_L2(embeddings) 
index.add(embeddings)


class Result(BaseModel):
    title: str
    url: str
    score: float

@app.get("/recommend", response_model=list[Result])
def recommend(query: str = Query(..., description="Ex: 'fake dating com ship X'"), top_k: int = 3):

    q_emb = model.encode([query])
    faiss.normalize_L2(q_emb)
    
    scores, ids = index.search(q_emb, top_k)
    

    results = []
    for score, idx in zip(scores[0], ids[0]):
        w = works[idx]
        results.append(Result(title=w["title"], url=w["url"], score=float(score)))
    return results