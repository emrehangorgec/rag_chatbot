import os
import re
import shutil
import time
from typing import List

import requests

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from pydantic import BaseModel
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware


def clean_html_tags(text: str) -> str:
    """Remove HTML tags like <br>, <br/>, <p>, etc. and convert to proper line breaks."""
    if not text:
        return text
    # Replace <br>, <br/>, <br /> with newline
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    # Replace </p><p> patterns with double newline
    text = re.sub(r"</p>\s*<p>", "\n\n", text, flags=re.IGNORECASE)
    # Remove any remaining HTML tags
    text = re.sub(r"<[^>]+>", "", text)
    # Clean up multiple newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_turkish(text: str) -> str:
    """Normalize Turkish characters for better matching."""
    if not text:
        return ""
    text = text.lower()
    replacements = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
        "İ": "i",
        "Ğ": "g",
        "Ü": "u",
        "Ş": "s",
        "Ö": "o",
        "Ç": "c",
    }
    for tr_char, en_char in replacements.items():
        text = text.replace(tr_char, en_char)
    return text


def extract_keywords(text: str) -> set:
    """Extract meaningful keywords from text, ignoring stop words."""
    if not text:
        return set()

    # Turkish stop words
    stop_words = {
        "ve",
        "veya",
        "ile",
        "icin",
        "bir",
        "bu",
        "su",
        "o",
        "ne",
        "nasil",
        "kim",
        "nerede",
        "neden",
        "mi",
        "mu",
        "mi",
        "mü",
        "da",
        "de",
        "dir",
        "dır",
        "olarak",
        "gibi",
        "kadar",
        "sonra",
        "önce",
        "ama",
        "fakat",
        "ancak",
        "ya",
        "ki",
        "daha",
        "en",
        "cok",
        "az",
        "var",
        "yok",
        "olan",
        "olur",
        "olmak",
        "etmek",
        "yapmak",
        "ben",
        "sen",
        "biz",
        "siz",
        "onlar",
        "benim",
        "senin",
        "bizim",
        "sizin",
        "onların",
        "hangisi",
        "hangi",
        "neler",
        "neyi",
        "kac",
        "kaç",
        "hakkinda",
        "hakkında",
        "ilgili",
    }

    normalized = normalize_turkish(text)
    # Remove punctuation and split
    words = re.sub(r"[^\w\s]", " ", normalized).split()
    # Filter out stop words and short words
    keywords = {w for w in words if len(w) > 2 and w not in stop_words}
    return keywords


def calculate_keyword_overlap(query: str, faq_question: str) -> float:
    """Calculate keyword overlap ratio between query and FAQ question."""
    query_keywords = extract_keywords(query)
    faq_keywords = extract_keywords(faq_question)

    if not query_keywords:
        return 0.0

    # How many query keywords appear in the FAQ question?
    overlap = query_keywords & faq_keywords
    return len(overlap) / len(query_keywords)


# Import ingestion logic
try:
    from src.rag.ingest import create_vector_db
except ImportError:
    # Fallback for local testing without package structure
    from ingest import create_vector_db

load_dotenv()

# Environment-driven configuration
CHROMA_DB_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_EMBEDDING_MODEL = os.getenv("OLLAMA_EMBEDDING_MODEL", "bge-m3:latest")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-oss:20b")


def _invoke_llm(messages, *, temperature: float, max_new_tokens: int) -> str:
    """Return assistant text for the given messages using Ollama."""
    try:
        from langchain_ollama import ChatOllama
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Missing LangChain/Ollama libraries in the Python environment: {e}",
        )

    llm = ChatOllama(
        model=LLM_MODEL,
        base_url=OLLAMA_BASE_URL,
        temperature=float(temperature),
    )
    response = llm.invoke(messages)
    return getattr(response, "content", str(response)).strip()


app = FastAPI(title="AI Chatbot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str
    content: str


class QueryRequest(BaseModel):
    question: str
    history: List[ChatMessage] = []


class QueryResponse(BaseModel):
    answer: str
    sources: List[str]


@app.get("/health")
async def health():
    """Basic health endpoint showing configured services."""
    return {
        "status": "ok",
        "chroma_db_path": CHROMA_DB_PATH,
        "ollama_base_url": OLLAMA_BASE_URL,
        "ollama_embedding_model": OLLAMA_EMBEDDING_MODEL,
        "llm_model": LLM_MODEL,
    }


@app.get("/ollama-status")
async def ollama_status():
    """Attempt to contact Ollama embedding endpoint for the configured model."""
    try:
        import requests

        url = f"{OLLAMA_BASE_URL}/embed"
        payload = {"model": OLLAMA_EMBEDDING_MODEL, "texts": ["ping"]}
        resp = requests.post(url, json=payload, timeout=5)
        if resp.status_code == 200:
            return {"ollama": "ok", "status_code": 200}
        else:
            return {
                "ollama": "error",
                "status_code": resp.status_code,
                "detail": resp.text[:1000],
            }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot reach Ollama at {OLLAMA_BASE_URL}: {e}",
        )


@app.post("/query", response_model=QueryResponse)
async def query_rag(req: QueryRequest):
    """Minimal RAG query pipeline."""
    start_time = time.time()
    print(f"[QUERY START] Received query: '{req.question}'")
    try:
        from langchain_chroma import Chroma
        from langchain_ollama import OllamaEmbeddings, ChatOllama
        from langchain_core.messages import HumanMessage, SystemMessage
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Missing LangChain/Ollama libraries in the Python environment: {e}",
        )

    # 0. Fast Path: Simple Chit-Chat Detection
    greetings = [
        "merhaba",
        "selam",
        "selamlar",
        "günaydın",
        "iyi akşamlar",
        "iyi geceler",
        "hey",
        "nasılsın",
        "kimsin",
        "sen kimsin",
        "merhabalar",
    ]
    cleaned_q = (
        req.question.lower().strip().replace("!", "").replace(".", "").replace("?", "")
    )

    if cleaned_q in greetings:
        try:
            messages = [
                SystemMessage(
                    content="""Sen yardımsever bir yapay zeka asistanısın.

Görevin, kullanıcılara soruları hakkında yardımcı olmaktır. Kullanıcı seni selamladı, nazikçe karşılık ver ve yardımcı olabileceğini belirt.

Kısa, samimi ve profesyonel bir karşılama yap."""
                ),
                HumanMessage(content=req.question),
            ]
            answer = _invoke_llm(
                messages,
                temperature=0.7,
                max_new_tokens=192,
            )
            return QueryResponse(answer=answer, sources=[])
        except HTTPException:
            raise
        except Exception as e:
            print(f"Fast path error: {e}")
            pass

    # Check vectorstore exists
    if not os.path.exists(CHROMA_DB_PATH):
        raise HTTPException(
            status_code=503,
            detail=(f"Chroma DB at '{CHROMA_DB_PATH}' not found. Run ingestion first."),
        )

    # Initialize embeddings
    try:
        t0 = time.time()
        embeddings = OllamaEmbeddings(
            model=OLLAMA_EMBEDDING_MODEL,
            base_url=OLLAMA_BASE_URL,
        )
        print(f"[TIMING] Embeddings init took: {time.time() - t0:.2f}s")
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Failed to initialize Ollama embeddings: {e}",
        )

    try:
        t0 = time.time()
        vectorstore = Chroma(
            persist_directory=CHROMA_DB_PATH, embedding_function=embeddings
        )
        print(f"[TIMING] Chroma init took: {time.time() - t0:.2f}s")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load Chroma DB: {e}")

    # Retriever'ı sadece ihtiyaç duyulduğunda oluştur (performans için)
    # retriever = vectorstore.as_retriever(...)

    # 1. Contextual Query Rewriting (History-Aware)
    search_query = req.question

    # Eğer geçmiş varsa ve son soru kısa/belirsiz ise, soruyu geçmişe göre yeniden yaz
    # Sadece "bunu", "şunu", "o", "bu" gibi zamirler varsa veya soru çok kısa ise yeniden yaz
    needs_rewrite = False
    ambiguous_words = [
        "bunu",
        "şunu",
        "onu",
        "bu",
        "şu",
        "o ",
        "bunun",
        "onun",
        "buna",
        "ona",
    ]

    if req.history and len(req.history) > 0:
        question_lower = req.question.lower()
        # Soru çok kısa (3 kelimeden az) veya belirsiz zamirler içeriyorsa
        if len(req.question.split()) < 4 or any(
            w in question_lower for w in ambiguous_words
        ):
            needs_rewrite = True

    if needs_rewrite:
        print(f"[REWRITE START] Rewriting query: '{req.question}'")
        try:
            # Sadece son 2 mesajı al (daha kısa context)
            recent_history = req.history[-2:] if len(req.history) > 2 else req.history
            history_text = "\n".join(
                [f"{msg.role}: {msg.content[:100]}" for msg in recent_history]
            )

            rewrite_prompt = f"""Gorevi: Asagidaki soruyu, konusma gecmisine bakarak tek basina anlasilir hale getir.

Gecmis:
{history_text}

Son Soru: {req.question}

Kuralar:
- Sadece Turkce yaz
- Sadece yeni soruyu yaz, baska bir sey yazma
- Eger soru zaten aciksa, ayni sekilde yaz

Yeni Soru:"""

            rewrite_messages = [
                HumanMessage(content=rewrite_prompt),
            ]

            rewritten_query = (
                _invoke_llm(rewrite_messages, temperature=0.0, max_new_tokens=96)
                .strip()
                .replace('"', "")
                .replace("'", "")
            )

            # Güvenlik kontrolleri:
            # 1. Çok uzun değilse (orijinalin 3 katından fazla değilse)
            # 2. Türkçe karakterler içeriyorsa (İngilizce değilse)
            # 3. Çok kısa değilse
            turkish_chars = set("çğıöşüÇĞİÖŞÜ")
            has_turkish = any(c in rewritten_query for c in turkish_chars) or any(
                c in req.question for c in turkish_chars
            )
            is_reasonable_length = (
                len(rewritten_query) < len(req.question) * 3
                and len(rewritten_query) < 200
            )

            if len(rewritten_query) > 5 and is_reasonable_length:
                # Eğer orijinal Türkçe ama yenisi değilse, kullanma
                orig_has_turkish = any(c in req.question for c in turkish_chars)
                new_has_turkish = any(c in rewritten_query for c in turkish_chars)

                if not orig_has_turkish or new_has_turkish:
                    print(f"[REWRITE] Query: '{req.question}' -> '{rewritten_query}'")
                    search_query = rewritten_query
                else:
                    print(
                        f"[REWRITE REJECTED] Non-Turkish output: '{rewritten_query[:50]}...'"
                    )
            else:
                print(f"[REWRITE REJECTED] Invalid length: '{rewritten_query[:50]}...'")

        except Exception as e:
            print(f"[WARNING] Query rewriting failed: {e}")

    # 2. Hybrid Search Strategy (FAQ First -> Document Fallback)

    # A. FAQ Search with Hybrid Scoring (Vector + Keyword)
    # Sadece vektör benzerliğine güvenmek yanlış eşleşmelere yol açıyor
    # Örn: "karot" sorgusu "kat irtifakı" ile eşleşiyor
    # Çözüm: Hem vektör skoru hem de kelime örtüşmesi kontrol edilecek

    faq_results = vectorstore.similarity_search_with_score(
        search_query,
        k=10,  # Daha fazla aday getir, sonra filtrele
        filter={"source_type": "faq"},
    )

    faq_matches = []
    faq_match = None
    best_hybrid_score = float("inf")
    top_faq_matches = []

    if faq_results:
        print(f"[FAQ SEARCH] Query: '{search_query}'")

        for doc, vector_score in faq_results:
            faq_question = doc.page_content

            # Kelime örtüşme oranını hesapla
            keyword_overlap = calculate_keyword_overlap(search_query, faq_question)

            # Hibrit skor: vektör skoru + (1 - kelime örtüşmesi) * penalty
            if keyword_overlap == 0:
                # Kelime eşleşmesi yoksa bile vektör skoru çok iyiyse şans ver (Semantic Match)
                # Örn: "oturduğum konut çok zayıf" -> "bina güçlendirme"
                # Ceza puanı: 0.4 (Vektör skoru < 0.6 ise geçebilir)
                keyword_penalty = 0.4
            else:
                # Kelime örtüşmesi varsa cezayı düşür
                keyword_penalty = (1 - keyword_overlap) * 0.2

            hybrid_score = vector_score + keyword_penalty

            print(
                f"  [CANDIDATE] '{faq_question[:50]}...' - vector: {vector_score:.3f}, overlap: {keyword_overlap:.2f}, hybrid: {hybrid_score:.3f}"
            )

            # En iyi hibrit skora sahip olanı seç
            # Eşik: hibrit skor < 1.0
            # (Kelime örtüşmesi zorunluluğu kaldırıldı, hibrit skor zaten cezayı içeriyor)
            if hybrid_score < 1.0:
                faq_matches.append((hybrid_score, doc))

        # En iyi 3 FAQ eşleşmesini al
        faq_matches.sort(key=lambda x: x[0])
        top_faq_matches = [item[1] for item in faq_matches[:3]]

        if top_faq_matches:
            print(f"[MATCH] Found {len(top_faq_matches)} relevant FAQs.")
            for i, match in enumerate(top_faq_matches):
                print(
                    f"  Match {i+1}: '{match.page_content[:50]}...' (Score: {faq_matches[i][0]:.3f})"
                )
        else:
            print(f"[NO MATCH] No FAQ passed hybrid threshold")

    # B. Document Search (Supplementary or Fallback)
    # FAQ eşleşmesi olsa bile dokümanlarda ek bilgi var mı diye bakıyoruz.
    retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 8},
    )
    docs = retriever.invoke(search_query)

    if not docs:
        retriever_fallback = vectorstore.as_retriever(search_kwargs={"k": 10})
        docs = retriever_fallback.invoke(search_query)

    # Context Deduplication
    unique_docs = []
    seen_content = set()
    for d in docs:
        # FAQ kayıtlarını normal aramadan çıkar (tekrar etmemesi için)
        if d.metadata.get("source_type") == "faq":
            continue

        content_clean = d.page_content.strip()
        if content_clean not in seen_content:
            unique_docs.append(d)
            seen_content.add(content_clean)

    # Eğer ne FAQ ne de doküman varsa
    if not top_faq_matches and not unique_docs:
        return QueryResponse(
            answer="Üzgünüm, bu konuyla ilgili veritabanımda herhangi bir bilgi bulamadım.",
            sources=[],
        )

    # Context Hazırlama
    context_parts = []
    sources = []

    # 1. FAQ Context (Varsa en başa ekle)
    if top_faq_matches:
        faq_context = "*** RESMİ SIKÇA SORULAN SORULAR VE CEVAPLARI (ÖNCELİKLİ) ***\n"
        for i, doc in enumerate(top_faq_matches):
            faq_context += (
                f"Soru {i+1}: {doc.page_content}\n"
                f"Cevap {i+1}: {doc.metadata.get('answer')}\n"
                f"---\n"
            )
        faq_context += "*****************************************************\n"
        context_parts.append(faq_context)
        sources.append("Sıkça Sorulan Sorular (Resmi Kayıt)")

    # 2. Document Context
    if unique_docs:
        doc_context = "\n\n".join([d.page_content for d in unique_docs])
        context_parts.append(f"*** EK BİLGİLER (DOKÜMANLARDAN) ***\n{doc_context}")
        sources.extend(list({d.metadata.get("source", "unknown") for d in unique_docs}))

    full_context = "\n\n".join(context_parts)

    system_prompt = """Sen yardımsever bir yapay zeka asistanısın.

## KİMLİĞİN
Adın: AI Asistanı
Görevin: Kullanıcıların sorularını yanıtlamak ve yardımcı olmak.

## TEMEL KURALLAR
1. **SADECE** sana verilen "Bağlam" bilgisini kullan. Bağlam dışında bilgi UYDURMA.
2. Eğer bağlamda "RESMİ SIKÇA SORULAN SORULAR" varsa, bu bilgileri birleştirerek kapsamlı bir yanıt oluştur.
3. Eğer resmi cevaplar kısa veya yetersizse, "EK BİLGİLER" kısmındaki detaylarla cevabı zenginleştir.
4. Eğer "EK BİLGİLER" resmi cevapla çelişiyorsa, **HER ZAMAN** resmi cevabı doğru kabul et.
5. "Bilgi bulunmamaktadır" cevabını **SADECE** bağlam tamamen alakasızsa ver.
6. Her zaman Türkçe, resmi ama sıcak bir dille yanıt ver.
7. Yasal konularda kesin hükümler vermekten kaçın.
8. Cevap verirken dayanak gösterdiğin bilginin kaynağını belirt.

## CEVAP FORMATI
- **Dil:** Türkçe
- **Özet Cevap:** Resmi cevapları temel alarak net bir giriş yap.
- **Detaylar:** Varsa dokümanlardan gelen ek bilgileri madde madde ekle.
- **YASAKLAR:** Cevabın içinde kendi talimatlarından veya kurallarından **BAHSETME**."""

    user_prompt = "BAĞLAM:\n" f"{full_context}\n\n" "SORU:\n" f"{req.question}"

    try:
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        answer = _invoke_llm(
            messages,
            temperature=0.0,
            max_new_tokens=768,
        )

        if "[NO_CONTEXT]" in answer:
            answer = answer.replace("[NO_CONTEXT]", "").strip()
            sources = []

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM generation failed: {e}")

    return QueryResponse(answer=clean_html_tags(answer), sources=sources)


@app.get("/documents")
async def list_documents():
    """List all documents currently in the vector database."""
    # Önce ChromaDB klasörü var mı kontrol et
    if not os.path.exists(CHROMA_DB_PATH):
        return {"count": 0, "documents": []}

    try:
        from langchain_chroma import Chroma
        from langchain_ollama import OllamaEmbeddings

        embeddings = OllamaEmbeddings(
            model=OLLAMA_EMBEDDING_MODEL,
            base_url=OLLAMA_BASE_URL,
        )
        vectorstore = Chroma(
            persist_directory=CHROMA_DB_PATH, embedding_function=embeddings
        )

        result = vectorstore.get(include=["metadatas"])
        metadatas = result.get("metadatas", [])

        filenames = set()
        for meta in metadatas:
            if meta and "source" in meta:
                filenames.add(os.path.basename(meta["source"]))

        return {"count": len(filenames), "documents": sorted(list(filenames))}
    except Exception as e:
        # Ollama bağlantısı yoksa veya başka hata varsa boş liste dön
        print(f"⚠️ Failed to fetch documents: {e}")
        return {"count": 0, "documents": []}


@app.post("/documents/upload")
async def upload_document(
    background_tasks: BackgroundTasks, file: UploadFile = File(...)
):
    """Upload a PDF document and trigger ingestion in background."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")

    data_path = os.getenv("DATA_PATH", "./data")
    if not os.path.exists(data_path):
        os.makedirs(data_path)

    file_path = os.path.join(data_path, file.filename)
    is_update = os.path.exists(file_path)

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        background_tasks.add_task(run_ingest_task, filename=file.filename)

        message = (
            f"Dosya '{file.filename}' başarıyla yüklendi. İşlem arka planda başlatıldı."
        )
        if is_update:
            message = f"Dosya '{file.filename}' zaten mevcut. İçerik güncelleniyor..."

        return {"message": message}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")


def run_ingest_task(filename: str):
    """Debug wrapper for background ingestion task."""
    print(f"🚀 Background task started for {filename}")
    try:
        create_vector_db(target_filename=filename)
        print(f"✅ Background task finished for {filename}")
    except Exception as e:
        print(f"❌ Background task failed: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
