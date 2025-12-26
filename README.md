# RAG Chatbot Template

Bu repo, RAG (Retrieval-Augmented Generation) mimarisi kullanan modern bir chatbot şablonudur. Kendi dokümanlarınızı ekleyerek hızlıca özelleştirebilirsiniz.

<img width="1779" height="1621" alt="rag_chatbot" src="https://github.com/user-attachments/assets/e582c5ce-9d99-4909-83e4-d9f0fce70eae" />

## Özellikler

- **RAG Pipeline:** Chroma vektör veritabanı + embedding ile dokümanlardan bağlam çekip yanıt üretir.
- **Backend:** FastAPI tabanlı API.
- **Frontend:** Next.js tabanlı sohbet arayüzü.
- **Docker ile Kolay Çalıştırma:** Tek komutla ayağa kalkar.

## Gereksinimler

- Docker + Docker Compose
- Ollama (LLM/embedding için)

## Çalıştırma (adım adım)

### 1) Ollama’yı kurun ve çalıştırın

1. Ollama’yı kurun.
2. Ollama servisinin çalıştığını doğrulayın:

```bash
ollama --version
```

3. Kullanacağınız modelleri indirin (örnek):

```bash
ollama pull bge-m3:latest
ollama pull gpt-oss:20b
```

Not: `gpt-oss:20b` ağır bir model olabilir. Kendi makinenize uygun bir modeli `LLM_MODEL` ile değiştirebilirsiniz.

### 2) Ortam değişkenlerini ayarlayın (.env)

1. Proje kök dizinindeki `.env` dosyasını kontrol edin.
2. Local çalıştırmada varsayılan olarak şunlar kullanılır:
	- `OLLAMA_BASE_URL=http://localhost:11434`
	- `OLLAMA_EMBEDDING_MODEL=bge-m3:latest`
	- `LLM_MODEL=gpt-oss:20b`

Docker ile çalıştıracaksanız: `docker-compose.yml` içindeki backend servisi `OLLAMA_BASE_URL_DOCKER` değişkenini kullanır (varsayılan `http://host.docker.internal:11434`).

### 3) Uygulamayı başlatın (Docker)

1. Container’ları build edip başlatın:

```bash
docker-compose up --build
```

2. Uygulamayı açın:

- Frontend: http://localhost:3000
- Backend (FastAPI docs): http://localhost:8001/docs

### 4) Doküman yükleyin ve indeksleyin

1. Tarayıcıdan doküman ekranını açın:
	- http://localhost:3000/documents
2. PDF dokümanınızı yükleyin.
3. Yükleme sonrası indeksleme (ingestion) backend tarafında arka planda çalışır.

Not: Bu template, başlangıçta `chroma_db/` boş gelecek şekilde tasarlanmıştır. İlk ingestion’dan sonra vektör veritabanı oluşur.

### 5) Sohbeti deneyin

1. Sohbet ekranını açın:
	- http://localhost:3000
2. Yüklediğiniz dokümanlar hakkında soru sorun.

## Yapılandırma (Environment)

- `OLLAMA_BASE_URL` (local/host varsayılan: `http://localhost:11434`)
- `OLLAMA_BASE_URL_DOCKER` (docker-compose için; varsayılan: `http://host.docker.internal:11434`)
- `OLLAMA_EMBEDDING_MODEL` (varsayılan: `bge-m3:latest`)
- `LLM_MODEL` (varsayılan: `gpt-oss:20b`)

## Lisans

MIT
