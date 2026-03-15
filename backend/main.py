import os
import sys
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Any

# Add src to path so we can import rag_gemini
sys.path.append(os.path.join(os.path.dirname(__file__), "src"))

try:
    from rag_gemini import generate_answer
except ImportError as e:
    print(f"Error importing rag_gemini: {e}")
    # Fallback to avoid crash if env not set up yet
    generate_answer = None

import pickle
METADATA_PATH = os.path.join(os.path.dirname(__file__), "metadata.pkl")

class SearchResult(BaseModel):
    id: str
    title: str
    tag: str
    meta: str
    description: str
    image: str
    url: str
    file_name: str
    upload_date: str
    match_count: int

app = FastAPI(title="LegalFinanceApp API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    query: str

class Source(BaseModel):
    title: str
    authority: str
    preview: str
    confidence: float
    url: str

class ChatResponse(BaseModel):
    content: str
    sources: List[Source]


from fastapi.staticfiles import StaticFiles
import glob

# Mount the data directory to serve PDF files statically
# Use absolute path to avoid CWD-dependent bugs
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)
app.mount("/data", StaticFiles(directory=DATA_DIR), name="data")

@app.get("/")
async def root():
    return {"message": "LegalFinanceApp API is running", "docs": "/docs"}

@app.get("/api/documents")
async def get_documents():
    """
    Lists all PDF documents in the backend/data directory with robust error handling.
    """
    try:
        # Get absolute path to data directory
        base_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(base_dir, "data")
        
        print(f"Scanning directory: {data_dir}")

        if not os.path.exists(data_dir):
            print(f"Data directory not found: {data_dir}")
            return []

        # List all PDF files
        files = os.listdir(data_dir)
        pdf_files = [f for f in files if f.lower().endswith('.pdf')]
        
        print(f"Found {len(pdf_files)} PDF files: {pdf_files}")

        documents = []
        for idx, filename in enumerate(pdf_files):
            try:
                # Create a simple document object
                title = filename.replace(".pdf", "").replace("_", " ").replace("-", " ")
                
                # Simple heuristic for tags based on filename
                tag = "Legal"
                if "act" in title.lower():
                    tag = "Act"
                elif "rule" in title.lower():
                    tag = "Rules"
                elif "form" in title.lower():
                    tag = "Form"
                elif "guid" in title.lower():
                    tag = "Guide"
                
                # Construct URL - ensure it points to the static mount if exists, or direct file serving
                # For now, pointing to the same endpoint pattern we used before
                doc_url = f"http://localhost:8000/data/{filename}"

                # Get file stats for date
                file_path = os.path.join(data_dir, filename)
                mtime = os.path.getmtime(file_path)
                from datetime import datetime
                upload_date = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")

                doc = {
                    "id": str(idx + 1),
                    "title": title,
                    "tag": tag,
                    "meta": f"PDF • {upload_date}",
                    "description": f"Official legal document: {title}",
                    "image": "https://images.unsplash.com/photo-1589829085413-56de8ae18c73?q=80&w=2000&auto=format&fit=crop",
                    "url": doc_url,
                    "file_name": filename,
                    "upload_date": upload_date
                }
                documents.append(doc)
            except Exception as e:
                print(f"Error processing file {filename}: {e}")
                continue
                
        return documents

    except Exception as e:
        print(f"Critical error in get_documents: {e}")
        # Return empty list instead of 500 to avoid breaking frontend loop
        return []

@app.get("/api/search", response_model=List[SearchResult])
async def search_documents(q: str):
    """
    Search within document contents for keyword frequency.
    """
    if not q:
        return []
    
    try:
        if not os.path.exists(METADATA_PATH):
            print(f"Metadata file not found: {METADATA_PATH}")
            return []
            
        with open(METADATA_PATH, "rb") as f:
            data = pickle.load(f)
            texts = data.get("texts", [])
            metadata = data.get("metadata", [])
            
        # Strategy: Aggregate match counts per filename
        match_counts = {} # filename -> count
        q_lower = q.lower()
        
        for text, meta in zip(texts, metadata):
            count = text.lower().count(q_lower)
            if count > 0:
                filename = meta.get("source")
                if filename:
                    match_counts[filename] = match_counts.get(filename, 0) + count
        
        # Now get the actual document objects and attach match_count
        all_docs = await get_documents()
        results = []
        
        for doc in all_docs:
            count = match_counts.get(doc["file_name"], 0)
            if count > 0:
                results.append({**doc, "match_count": count})
            elif q_lower in doc["title"].lower() or q_lower in doc["description"].lower():
                # Even if no text match, if title/desc matches, include with count 0 (or 1 as heuristic)
                results.append({**doc, "match_count": 0})
        
        # Sort by match_count descending
        results.sort(key=lambda x: x["match_count"], reverse=True)
        return results
        
    except Exception as e:
        print(f"Search error: {e}")
        return []

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    if generate_answer is None:
        raise HTTPException(status_code=500, detail="Backend RAG module not loaded correctly")
        
    try:
        # Get answer from RAG
        answer, sources_raw = generate_answer(request.query)
        
        # Map sources_raw to Source model
        # Inspecting rag_gemini.py, "sources" is a list of metadata dicts.
        # We need to see what keys are in metadata.
        # Assuming metadata has keys like 'source', 'page', etc.
        # If not, we might need to adapt.
        # But looking at "mockSources" in `geminiService.ts`:
        # title, authority, preview, confidence, url.
        
        mapped_sources = []
        seen_sources = set()

        # Build list of available PDFs at call time to avoid undefined variable
        try:
            available_pdfs = set(os.listdir(DATA_DIR))
        except Exception:
            available_pdfs = set()
        
        for s in sources_raw:
            # Construct a unique key to avoid duplicates
            source_name = s.get("source", "Unknown Source")
            if source_name in seen_sources:
                continue
            seen_sources.add(source_name)
            
            # Try to infer details from metadata
            title = source_name
            authority = "Legal Documents"  # Default
            if "act" in title.lower():
                authority = "Government Act"
            elif "rule" in title.lower():
                authority = "Rules"
                
            mapped_sources.append(Source(
                title=title,
                authority=authority,
                preview=f"Referenced in {source_name}",
                confidence=0.9,
                url=f"http://localhost:8000/data/{source_name}" if source_name in available_pdfs else "#"
            ))
            
        return ChatResponse(content=answer, sources=mapped_sources)
    except Exception as e:
        print(f"Error in chat_endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- Task Persistence ---
import json

TASKS_FILE = os.path.join(DATA_DIR, "tasks.json")

class CalendarEvent(BaseModel):
    id: str
    date: int
    month: str
    year: int
    title: str
    desc: str
    urgency: str
    type: str

def load_tasks():
    if not os.path.exists(TASKS_FILE):
        return []
    try:
        with open(TASKS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []

def save_tasks(tasks):
    with open(TASKS_FILE, "w") as f:
        json.dump(tasks, f, indent=2)

@app.get("/api/tasks", response_model=List[CalendarEvent])
async def get_tasks():
    return load_tasks()

@app.post("/api/tasks", response_model=List[CalendarEvent])
async def save_task(task: CalendarEvent):
    tasks = load_tasks()
    # Remove existing task with same ID if it exists (update scenario)
    tasks = [t for t in tasks if t.get("id") != task.id]
    tasks.append(task.dict())
    save_tasks(tasks)
    return tasks

@app.delete("/api/tasks/{task_id}", response_model=List[CalendarEvent])
async def delete_task(task_id: str):
    tasks = load_tasks()
    tasks = [t for t in tasks if t.get("id") != task_id]
    save_tasks(tasks)
    return tasks


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
