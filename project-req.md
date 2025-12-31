# AI-Agentic PDF → Audiobook Platform

## 1. Project Scope & Goals

### What you are building

A cloud-native, AI-agentic system that:

* Converts **PDF books into high-quality audiobooks**
* Uses **advanced document understanding** (OCR + Gemini)
* Uses **advanced TTS** (ElevenLabs streaming, long-form, voice cloning)
* Is **preview-first** and **cost-efficient**
* Is **fully self-service** for authenticated users
* Is **resilient, incremental, and scalable**

### Non-goals (important)

* No admin dashboards
* No client-side TTS calls
* No full-document OCR by default
* No “single mega-agent”

---

## 2. High-Level Architecture

```
Frontend (React + Firebase)
        |
        | HTTPS (JWT)
        v
API Layer (FastAPI, Cloud Run)
        |
        | Pub/Sub Events
        v
Google ADK Orchestrator
        |
        | Tasks / Jobs
        v
Workers (OCR, TTS, Stitching)
        |
        v
GCS + Firestore + CDN
```

---

## 3. Google Cloud Setup (Step-by-Step)

### 3.1 Create Project & Enable APIs

Enable:

* Cloud Run
* Firestore (Native mode)
* Cloud Storage
* Pub/Sub
* Cloud Tasks
* Secret Manager
* Vertex AI
* Document AI

### 3.2 Storage Buckets

Create GCS buckets:

```
gs://pdf-input/
gs://text-extracted/
gs://audio-final/
gs://audio-temp/   (with lifecycle delete after 7 days)
```

### 3.3 Firestore Collections

```
users/{uid}
books/{bookId}
books/{bookId}/chapters/{chapterId}
jobs/{jobId}
jobs/{jobId}/chunks/{chunkId}
voices/{voiceId}
```

---

## 4. Authentication & Security

### Firebase Auth

* Email/password
* Google OAuth
* Email verification required for:

  * PDF upload
  * Voice cloning
  * Full audiobook playback

### Backend Auth Enforcement

* Every API call validates Firebase ID token
* Extract `uid` and enforce ownership
* Public endpoints:

  * Landing content
  * TTS preview (rate-limited)

---

## 5. Frontend Build (React + Tailwind)

### 5.1 Pages

#### Public

* `/`

  * Landing
  * Featured audiobooks
  * Preview-first TTS playground
* `/browse`

  * Categories
  * Book cards (locked playback)

#### Authenticated

* `/library`
* `/book/:id`
* `/convert`
* `/jobs/:jobId`
* `/voices`

---

### 5.2 Public Preview-First UX

**Components**

* Voice selector (demo voices only)
* TTS settings (stability, similarity, style)
* Text input (char-limited)
* Play button → streaming audio

**API**

```
POST /public/tts/preview
```

**Controls**

* Rate limit per IP
* CAPTCHA
* Cache by (textHash + settings)

---

### 5.3 Audio Player

* Chapter-based
* Uses signed URLs
* Supports resume & seek
* Never streams via backend

---

## 6. Backend API (FastAPI)

### 6.1 Public Endpoints

```
POST /public/tts/preview
GET  /books
GET  /books/{id}
```

### 6.2 Authenticated Endpoints

```
POST /books
POST /books/{id}/upload-url
POST /jobs
GET  /jobs/{id}
POST /jobs/{id}/retry
POST /voices/clone/upload-url
POST /voices/clone
GET  /voices
GET  /chapters/{id}/audio-url
```

---

## 7. Google ADK – Agent System Design

### Why ADK

* Deterministic orchestration
* Tool-based reasoning
* Incremental recovery
* Production-grade agent control

---

## 8. Agents (Detailed)

### 8.1 ConversionOrchestratorAgent (Root)

**Responsibilities**

* Enforce job state machine
* Invoke sub-agents
* Write checkpoints to Firestore
* Decide what runs next

**States**

```
VALIDATING
EXTRACTING
SEGMENTING
CHUNKING
TTS
STITCHING
READY
FAILED
```

---

### 8.2 PdfValidationAgent

**Checks**

* MIME & structure
* Encryption
* Embedded JS
* Malware scan
* Page count
* Classification:

  * Digital
  * Scanned
  * Hybrid

**Output**

```json
{
  "type": "HYBRID",
  "requiresOCR": true,
  "warnings": []
}
```

---

### 8.3 ExtractionRouterAgent

**Logic**

1. Native extraction first
2. Measure text density
3. OCR only weak pages via Document AI
4. Merge into canonical page model

**Page Model**

```json
{
  "page": 12,
  "text": "...",
  "source": "OCR",
  "confidence": 0.93
}
```

---

### 8.4 ChapterSegmentationAgent (Gemini)

**Input**

* TOC text
* Heading candidates
* Sample pages

**Prompt Output**

```json
{
  "chapters": [
    { "title": "Chapter 1", "start": 5, "end": 22 }
  ]
}
```

**Key Rule**
Never send full PDF—only snippets.

---

### 8.5 ChunkPlanningAgent

**Responsibilities**

* Sentence-aware splitting
* Respect ElevenLabs model limits
* Hash chunks for incremental rebuilds

---

### 8.6 PronunciationPolicyAgent

**Responsibilities**

* Apply user dictionaries
* Suggest new terms
* Trigger partial re-generation

---

### 8.7 RecoveryAgent

**Triggers**

* Chunk failures
* OCR confidence drop
* Stitch failures

**Actions**

* Reduce chunk size
* Sanitize text
* Switch extraction strategy
* Retry only affected parts

---

### 8.8 PublishingAgent

**Final Steps**

* Validate all chapters
* Generate manifest
* Mark book READY

---

## 9. Worker Services

### OCR Worker

* Calls Document AI
* Page-selective
* Stateless

### TTS Worker

* Calls ElevenLabs
* Streaming for preview
* Long-form for production
* Retries with backoff

### Stitch Worker

* ffmpeg / pydub
* Generates chapter MP3s
* Deletes temp chunks

---

## 10. ElevenLabs Integration

### Preview

* Streaming API
* Small limits
* Cached

### Production

* Long-form models
* Chunk fan-out
* Pronunciation dictionaries

### Voice Cloning

* Upload samples
* Consent checkbox
* Store only `elevenVoiceId`

---

## 11. Performance & Cost Controls

* Preview before conversion
* Selective OCR only
* Minimal Gemini context
* Chunk hashing
* Parallelism with throttles
* CDN audio delivery
* Lifecycle cleanup

---

## 12. Deployment Strategy

### Cloud Run

* API service
* ADK orchestrator
* OCR/TTS/Stitch workers

### CI/CD

* Build per service
* Infra via Terraform or gcloud
* Secrets via Secret Manager

---

## 13. MVP Build Order (Recommended)

1. Public TTS preview
2. Auth + PDF upload
3. Validation + native extraction
4. Gemini segmentation
5. ElevenLabs TTS
6. Stitching + playback
7. Voice cloning
8. Recovery + retries

---

## 14. Final Outcome

You end up with:

* A **consumer-grade audiobook platform**
* **Agentic intelligence where it matters**
* **Low latency previews**
* **Incremental, resilient conversions**
* **Production-safe AI usage**

---
