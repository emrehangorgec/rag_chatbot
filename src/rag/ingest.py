import os
import glob
import json
import hashlib
import pandas as pd
from langchain_community.document_loaders import TextLoader, PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma
from dotenv import load_dotenv

# Çevresel değişkenleri yükle
load_dotenv()

# Ayarlar
DATA_PATH = os.getenv("DATA_PATH", "./data")
DB_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")
EMBEDDING_MODEL_NAME = os.getenv("OLLAMA_EMBEDDING_MODEL", "bge-m3:latest")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
INGESTED_FILES_PATH = os.path.join(DB_PATH, "ingested_files.json")


def get_file_hash(file_path: str) -> str:
    """Dosyanın MD5 hash'ini hesaplar."""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def load_ingested_files() -> dict:
    """Daha önce işlenmiş dosyaların listesini yükler."""
    if os.path.exists(INGESTED_FILES_PATH):
        try:
            with open(INGESTED_FILES_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ Ingested files listesi yüklenemedi: {e}")
    return {}


def save_ingested_files(ingested: dict):
    """İşlenmiş dosyaların listesini kaydeder."""
    os.makedirs(os.path.dirname(INGESTED_FILES_PATH), exist_ok=True)
    with open(INGESTED_FILES_PATH, "w", encoding="utf-8") as f:
        json.dump(ingested, f, ensure_ascii=False, indent=2)


def create_vector_db(target_filename: str = None, force_reingest: bool = False):
    """
    Data klasöründeki belgeleri işler ve vektör veritabanına kaydeder.
    Dosya hash'i kontrol edilerek, zaten işlenmiş dosyalar atlanır.

    Args:
        target_filename (str, optional): Eğer belirtilirse, sadece bu dosyayı işler (ve varsa eskisini günceller).
                                         Belirtilmezse, tüm klasörü tarar ve sadece yeni/değişmiş dosyaları ekler.
        force_reingest (bool): True ise tüm dosyaları tekrar işler (hash kontrolü yapmaz).
    """
    if not os.path.exists(DATA_PATH):
        os.makedirs(DATA_PATH)
        print(
            f"UYARI: '{DATA_PATH}' klasörü bulunamadı, oluşturuldu. Lütfen içine belge ekleyin."
        )
        return

    # İşlenmiş dosyaların listesini yükle
    ingested_files = load_ingested_files()

    print(f"🧠 Embedding modeli hazırlanıyor ({EMBEDDING_MODEL_NAME})...")
    # Local Embedding Model (Ollama)
    embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL_NAME, base_url=OLLAMA_BASE_URL)

    print("💾 Veritabanı bağlanıyor...")
    # Mevcut veritabanını yükle
    db = Chroma(persist_directory=DB_PATH, embedding_function=embeddings)

    files_to_process = []

    if target_filename:
        # --- TEK DOSYA MODU (Upload sonrası tetiklenir) ---
        print(f"🎯 Hedef dosya modu: {target_filename}")
        file_path = os.path.join(DATA_PATH, target_filename)

        if not os.path.exists(file_path):
            print(f"❌ Hata: Dosya diskte bulunamadı -> {file_path}")
            return

        # Hash kontrolü - dosya değişmiş mi?
        current_hash = get_file_hash(file_path)
        stored_hash = ingested_files.get(target_filename, {}).get("hash")

        if stored_hash == current_hash and not force_reingest:
            print(f"✅ Dosya zaten işlenmiş ve değişmemiş: {target_filename}")
            print("   ↳ Tekrar işlemek için force_reingest=True kullanın.")
            return

        # Eğer dosya zaten varsa, eski kayıtları sil (Update işlemi)
        print(f"♻️  Eski kayıtlar temizleniyor: {target_filename}")
        try:
            # ID'leri bul ve sil
            existing_docs = db.get(where={"source": file_path})

            if existing_docs["ids"]:
                print(f"   ↳ {len(existing_docs['ids'])} eski parça siliniyor...")
                db.delete(ids=existing_docs["ids"])
                print("   ✅ Eski kayıtlar silindi.")
            else:
                print(
                    "   ℹ️  Eski kayıt bulunamadı (veya path eşleşmedi). Yeni dosya olarak ekleniyor."
                )

        except Exception as e:
            print(f"⚠️ Uyarı: Eski kayıtları silerken hata oluştu: {e}")

        files_to_process.append(file_path)

    else:
        # --- TOPLU TARAMA MODU (Başlangıçta veya manuel tetiklenince) ---
        print("🔍 Dosyalar taranıyor...")

        # Diskteki tüm dosyaları bul
        all_files = []
        for ext in ["*.txt", "*.pdf", "*.xlsx"]:
            found = glob.glob(os.path.join(DATA_PATH, "**", ext), recursive=True)
            all_files.extend(found)

        print(f"📁 Data klasöründe {len(all_files)} dosya bulundu.")

        # Hash kontrolü ile sadece yeni/değişmiş dosyaları işle
        skipped_count = 0
        for file_path in all_files:
            filename = os.path.basename(file_path)
            current_hash = get_file_hash(file_path)
            stored_hash = ingested_files.get(filename, {}).get("hash")

            if stored_hash == current_hash and not force_reingest:
                skipped_count += 1
                continue

            # Dosya yeni veya değişmiş
            files_to_process.append(file_path)

        if skipped_count > 0:
            print(f"⏭️  {skipped_count} dosya zaten işlenmiş, atlanıyor.")

        if not files_to_process:
            print(
                "✨ Eklenecek yeni veya değişmiş belge bulunamadı. Tüm dosyalar güncel."
            )
            return

        print(f"🆕 {len(files_to_process)} yeni/değişmiş dosya işlenecek.")

    # Dosyaları tek tek işle (Batch Processing)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        add_start_index=True,
    )

    for i, file_path in enumerate(files_to_process):
        try:
            filename = os.path.basename(file_path)
            print(f"⏳ İşleniyor ({i+1}/{len(files_to_process)}): {filename}")

            # Dosya türüne göre loader seç
            docs = []
            if file_path.lower().endswith(".pdf"):
                try:
                    # 1. Önce standart PyPDFLoader dene (Metin tabanlı PDF)
                    loader = PyPDFLoader(file_path)
                    docs = loader.load()

                    # Metin kontrolü: Eğer çıkarılan metin çok azsa, OCR dene
                    total_text_len = sum(len(d.page_content.strip()) for d in docs)

                    if (
                        total_text_len < 50
                    ):  # Eşik değer: 50 karakterden azsa muhtemelen resimdir
                        print(
                            f"   ⚠️ PDF metin içermiyor veya çok az ({total_text_len} karakter). OCR deneniyor..."
                        )
                        raise ValueError("Insufficient text content")

                except Exception:
                    # 2. OCR Fallback (Görsel tabanlı PDF)
                    try:
                        print(
                            "   🔍 OCR işlemi başlatılıyor (Bu işlem biraz sürebilir)..."
                        )
                        from pdf2image import convert_from_path
                        import pytesseract

                        # PDF sayfalarını resme çevir
                        images = convert_from_path(file_path)
                        ocr_text = ""

                        for i, image in enumerate(images):
                            # Türkçe dil desteği ile OCR yap
                            page_text = pytesseract.image_to_string(image, lang="tur")
                            ocr_text += page_text + "\n\n"

                            # Her sayfayı ayrı bir Document olarak ekle
                            if page_text.strip():
                                docs.append(
                                    Document(
                                        page_content=page_text,
                                        metadata={"source": file_path, "page": i + 1},
                                    )
                                )

                        print(
                            f"   ✅ OCR tamamlandı. {len(docs)} sayfa metne dönüştürüldü."
                        )

                    except ImportError:
                        print(
                            "   ❌ OCR kütüphaneleri eksik (pdf2image, pytesseract). Lütfen yükleyin."
                        )
                    except Exception as e_ocr:
                        print(f"   ❌ OCR hatası: {e_ocr}")

            elif file_path.lower().endswith(".xlsx"):
                # Excel işleme mantığı (FAQ)
                try:
                    df = pd.read_excel(file_path)
                    # Beklenen sütunlar: konu, konu kodu, soru, cevap
                    # Sütun isimlerini normalize et (küçük harf, boşluksuz)
                    df.columns = [c.lower().strip() for c in df.columns]

                    for _, row in df.iterrows():
                        # Soru ve cevap alanlarını bulmaya çalış
                        question = row.get("soru")
                        answer = row.get("cevap")
                        subject = row.get("konu", "Genel")
                        code = row.get("konu kodu", "")

                        if pd.notna(question) and pd.notna(answer):
                            # Document oluştur
                            # page_content = Soru (Arama için)
                            # metadata = Cevap ve diğer detaylar (Doğrudan kullanım için)
                            doc = Document(
                                page_content=str(question).strip(),
                                metadata={
                                    "source": file_path,
                                    "source_type": "faq",
                                    "answer": str(answer).strip(),
                                    "subject": str(subject).strip(),
                                    "code": str(code).strip(),
                                },
                            )
                            docs.append(doc)

                    print(f"   📊 Excel'den {len(docs)} soru-cevap çıkarıldı.")
                except Exception as e:
                    print(f"   ❌ Excel okuma hatası: {e}")
                    continue
            else:
                loader = TextLoader(file_path, encoding="utf-8")
                docs = loader.load()

            if not docs:
                print(f"   ⚠️ Uyarı: Dosya boş veya okunamadı.")
                continue

            # Parçala (Excel için gerekli değil ama standart akış bozulmasın)
            # Excel satırları zaten küçük olduğu için split edilmeyecek muhtemelen
            chunks = text_splitter.split_documents(docs)

            if chunks:
                # Veritabanına ekle
                db.add_documents(chunks)

                # Hash'i kaydet
                current_hash = get_file_hash(file_path)
                ingested_files[filename] = {
                    "hash": current_hash,
                    "chunks": len(chunks),
                    "path": file_path,
                }
                save_ingested_files(ingested_files)

                print(f"   ✅ Eklendi: {len(chunks)} parça")
            else:
                print(f"   ⚠️ Uyarı: Dosyadan metin parçası çıkarılamadı.")

        except Exception as e:
            print(f"   ❌ Hata: {filename} işlenirken hata oluştu: {e}")

    print(f"✅ İşlem tamamlandı! Veritabanı güncellendi: {DB_PATH}")
    print(f"📊 Toplam işlenmiş dosya sayısı: {len(ingested_files)}")


if __name__ == "__main__":
    create_vector_db()
