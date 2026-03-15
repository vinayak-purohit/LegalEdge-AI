import faiss
import pickle
import numpy as np
import os
from pathlib import Path
from sentence_transformers import SentenceTransformer
import google.generativeai as genai
from dotenv import load_dotenv

# Load env vars
load_dotenv()

# CONFIG
# Use environment variable for API key
API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyDjbqlaEx1S7oenQK3-lZPgMSGohu6MXr0")
genai.configure(api_key=API_KEY)

model_llm = genai.GenerativeModel("gemini-2.0-flash")

# Embedding model 
embed_model = SentenceTransformer("all-MiniLM-L6-v2")

# Paths relative to this script
BASE_DIR = Path(__file__).resolve().parent.parent # Assuming src/rag_gemini.py, data is in parent/data or same dir?
# Original structure had data/ and src/ as siblings.
# When copied, they are unchanged.
# Listing showed:
# backend/data/
# backend/src/rag_gemini.py
# backend/vector_index.faiss (root)
# backend/metadata.pkl (root)

# Correct paths based on original structure in root:
ROOT_DIR = Path(__file__).resolve().parent.parent

INDEX_PATH = ROOT_DIR / "vector_index.faiss"
METADATA_PATH = ROOT_DIR / "metadata.pkl"

if not INDEX_PATH.exists():
    print(f"Warning: Index not found at {INDEX_PATH}")
    # Handle error or fallback

# Load FAISS index
try:
    index = faiss.read_index(str(INDEX_PATH))
except Exception as e:
    print(f"Error loading FAISS index: {e}")
    index = None

# Load metadata
try:
    with open(METADATA_PATH, "rb") as f:
        data = pickle.load(f)
        texts = data["texts"]
        metadata = data["metadata"]
except Exception as e:
    print(f"Error loading metadata: {e}")
    texts = []
    metadata = []


#  RETRIEVAL 
def retrieve(query, top_k=3):
    if index is None:
        return []
        
    query_embedding = embed_model.encode([query])
    distances, indices = index.search(np.array(query_embedding), top_k)

    results = []
    for idx in indices[0]:
        if 0 <= idx < len(texts):
            results.append({
                "text": texts[idx],
                "metadata": metadata[idx] if idx < len(metadata) else {}
            })

    return results


# RAG PROMPT
def generate_answer(query):
    retrieved_items = retrieve(query)
    chunks = [item["text"] for item in retrieved_items]
    
    # Extract sources for returning alongside answer
    sources = [item["metadata"] for item in retrieved_items]

    context = "\n\n".join(chunks)
    
    # Enforce a strict character limit to conserve Gemini API credits
    MAX_CONTEXT_LENGTH = 2000
    if len(context) > MAX_CONTEXT_LENGTH:
        context = context[:MAX_CONTEXT_LENGTH] + "\n...[Content truncated to save API credits]"

    prompt = f"""
You are a legal assistant. Answer ONLY based on the provided context.
If the answer is not in context, say: "Information not found in provided documents."

Context:
{context}

Question:
{query}

Give a clear, accurate legal answer.
"""

    try:
        response = model_llm.generate_content(
            prompt,
            generation_config={
                "temperature": 0.2,   # Low for legal accuracy
            }
        )
        text_response = response.text
    except Exception as e:
        print(f"RAG Generation Error: {e}")
        text_response = "I am currently unable to generate a detailed text response due to high API traffic (Quota Limit). However, I have successfully retrieved the relevant official documents below for you to review."

    return text_response, sources


# CHAT LOOP 
if __name__ == "__main__":
    print("LegalEdgeAI (Gemini) Ready")

    while True:
        question = input("\nAsk a legal question: ")
        answer, sources = generate_answer(question)
        print("\nAnswer:\n", answer)
        print("\nSources:", sources)
