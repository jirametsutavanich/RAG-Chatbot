from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer
from PyPDF2 import PdfReader
import uvicorn
import httpx
import faiss
from pydantic import BaseModel
import re
from pythainlp.tokenize import word_tokenize
from pythainlp.util import normalize
import pandas as pd
import io  # <-- เพิ่มตรงนี้

# ---------------------------
# 🔧 1. INITIAL SETUP
# ---------------------------

app = FastAPI()

# เปิด CORS ให้ frontend เรียกได้
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# โหลดโมเดล embedding
model = SentenceTransformer('BAAI/bge-m3')

# ตัวแปรเก็บ chunks และ vector index
chunks: List[str] = []
index = None  # FAISS index จะอยู่ตรงนี้

# ---------------------------
# 🔧 2. CLEAN TEXT 
# ---------------------------

def clean_thai_text(text: str) -> str:
    """
    ฟังก์ชันทำความสะอาดข้อความภาษาไทยแบบรวม:
    - Normalize อักษรไทย
    - ลบช่องว่างผิดระหว่างอักษรไทย
    - ลบช่องว่างระหว่างไทยกับสระลอย/วรรณยุกต์
    - ลบช่องว่างซ้ำซ้อน
    """
    # Normalize อักษร
    text = normalize(text)

    # ลบช่องว่างระหว่างอักษรไทย เช่น บ า ร ์ → บาร์
    text = re.sub(
        r'(?<=[\u0E00-\u0E7F])\s+(?=[\u0E00-\u0E7F])',
        '',
        text
    )

    # ลบช่องว่างระหว่างไทยกับสระลอย/วรรณยุกต์
    text = re.sub(
        r'(?<=[\u0E00-\u0E7F])\s+(?=[\u0E31-\u0E3A\u0E47-\u0E4E])',
        '',
        text
    )

    # --- Clean ภาษาอังกฤษ ---
    # ลบ Zero-width space
    text = re.sub(r'[\u200B\u200C\u200D]', '', text)

    # แทน smart quotes → ปกติ
    text = text.replace("“", '"').replace("”", '"')
    text = text.replace("‘", "'").replace("’", "'")

    # ลบ tab / newline
    text = text.replace("\t", " ").replace("\n", " ")

    # ลบช่องว่างซ้ำซ้อน
    text = re.sub(r'\s+', ' ', text)

    return text.strip()

# ---------------------------
# 🔧 3. TEXT SPLITTER (ใช้ตัดคำภาษาไทย)
# ---------------------------

def split_text(text: str, max_len=500):
    """
    แบ่งข้อความออกเป็น chunks โดยใช้ word_tokenize ภาษาไทย
    ให้แต่ละ chunk มีความยาวไม่เกิน max_len ตัวอักษร
    """
    words = word_tokenize(text, engine='newmm')
    chunks = []
    current_chunk = []
    current_len = 0

    for w in words:
        current_len += len(w) + 1
        if current_len > max_len:
            chunks.append("".join(current_chunk))
            current_chunk = [w]
            current_len = len(w) + 1
        else:
            current_chunk.append(w)

    if current_chunk:
        chunks.append("".join(current_chunk))

    return chunks

# ---------------------------
# 🔧 4. ฟังก์ชันช่วยแปลง CSV เป็นข้อความอิสระ
# ---------------------------

def row_to_text_flexible(row):
    parts = []
    for col, val in row.items():
        if pd.notna(val) and str(val).strip() != "":
            clean_val = clean_thai_text(str(val))
            parts.append(f"{col}: {clean_val}")
    return ", ".join(parts)

# ---------------------------
# 🔧 5. UPLOAD & PROCESS FILE
# ---------------------------

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """
    - อ่านไฟล์ PDF/TXT/CSV
    - ทำความสะอาดข้อความ (แก้ไขช่องว่างผิด)
    - แบ่งเป็น chunks (สำหรับ PDF/TXT)
    - หรือแปลงแต่ละแถว CSV เป็นข้อความ
    - สร้าง embeddings
    - เก็บลง FAISS index
    """

    content = await file.read()

    global chunks, index

    if file.filename.endswith(".pdf"):
        reader = PdfReader(file.file)
        full_text = ""
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                extracted = clean_thai_text(extracted)
                full_text += extracted + ""
        text_chunks = split_text(full_text)

    elif file.filename.endswith(".csv"):
        try:
            df = pd.read_csv(io.BytesIO(content))
            text_chunks = [row_to_text_flexible(row) for _, row in df.iterrows()]
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {str(e)}")

    else:
        full_text = content.decode("utf-8")
        full_text = clean_thai_text(full_text)
        text_chunks = split_text(full_text)

    chunks = text_chunks

    # สร้าง embeddings
    embeddings = model.encode(chunks)
    embeddings = np.array(embeddings).astype("float32")

    # สร้าง FAISS index ใหม่ทุกครั้ง
    d = embeddings.shape[1]  # dimension
    index = faiss.IndexFlatL2(d)
    index.add(embeddings)

    return {"message": f"Uploaded and processed {len(chunks)} text chunks."}

# ---------------------------
# 🔧 6. CHECK CURRENT CHUNKS
# ---------------------------

@app.get("/chunks")
def get_chunks():
    """ดู chunks ปัจจุบันทั้งหมด"""
    return {"chunks": chunks, "count": len(chunks)}

# ---------------------------
# 🔧 7. MODEL FOR QUERY REQUEST
# ---------------------------

class QueryRequest(BaseModel):
    question: str

# ---------------------------
# 🔧 8. CALL OLLAMA LLM (LLAMA 3.2)
# ---------------------------

def call_llama(question: str, context: str):
    """
    ส่ง context + question เข้า Llama 3.2 (Ollama)
    เพื่อสรุปและตอบให้เป็นธรรมชาติ
    """

    prompt = f"""
You are an AI assistant. Answer the question using ONLY the information provided in the context below.  
Do not add extra assumptions, guesses, or any information that is not explicitly contained in the context.  
If the answer is not found in the context, reply that you don't know.

Respond clearly and naturally in the SAME language as the question (Thai or English).

### Context:
{context}

### Question:
{question}

### Answer (concise, accurate, and human-like):
"""

    response = httpx.post(
        "http://localhost:11434/api/generate",
        json={
            "model": "llama3.2",
            "prompt": prompt,
            "stream": False
        }
    )

    data = response.json()
    return data.get("response", "")

# ---------------------------
# 🔧 7. QUERY SEARCH (RAG)
# ---------------------------

@app.post("/query")
def query(request: QueryRequest):
    """
    ขั้นตอน:
    1. เปลี่ยนคำถาม → vector
    2. vector search หา chunk ใกล้เคียงที่สุด
    3. รวม chunks เป็น context
    4. ส่ง context เข้า Llama 3.2 เพื่อสรุปคำตอบ
    """

    global index, chunks

    if not index or len(chunks) == 0:
        raise HTTPException(status_code=400, detail="No document uploaded yet.")

    # Step 1 — question → vector
    question_vector = model.encode([request.question]).astype("float32")

    # Step 2 — vector search
    D, I = index.search(question_vector, k=3)
    retrieved_chunks = [chunks[i] for i in I[0]]

    # Step 3 — รวม context
    context = "\n\n".join(retrieved_chunks)

    # Step 4 — ส่งเข้า Llama 3.2
    final_answer = call_llama(request.question, context)

    return {
        "answer": final_answer,
        "retrieved_chunks": retrieved_chunks,
        "similarity_scores": D[0].tolist()
    }

# ---------------------------
# 🔧 10. RUN SERVER
# ---------------------------

if __name__ == "__main__":
    uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=True)
