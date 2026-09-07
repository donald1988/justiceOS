# Document Processing Architecture

## Status

Design only (Phase 1E/4). No document upload, storage, or processing pipeline exists yet.

## Storage Split

Binary document content is never stored in MySQL. Files live in secure object storage (Azure Blob Storage in production); MySQL stores only metadata: ownership, checksum, classification, permissions, and processing status. This keeps the transactional database small, backup-friendly, and free of large-object performance problems.

## Supported Formats (Release 1)

PDF, DOCX, TXT, CSV, images, emails, and scanned documents. Audio and video are reserved for later.

## Capabilities

Upload, folders, tags, categories, versions (append-only — a new version never overwrites prior content), preview, download, search, share, revoke, archive, AI classification, and AI summary.

## Processing Pipeline

```text
Upload
  -> Quarantine
  -> Security Scan
  -> Checksum
  -> MIME / Signature Validation
  -> Encrypted Storage
  -> Text Extraction
  -> OCR
  -> Classification
  -> Metadata Extraction
  -> Chunking
  -> Search Index
  -> Embeddings
  -> AI Summary
  -> Timeline Candidates
```

Every stage after upload runs asynchronously via Celery so the upload request itself stays fast; a document is not visible/searchable/AI-eligible until it clears quarantine and the security scan.

## Profession-Aware Taxonomy, One Platform

Documents use one shared classification taxonomy, not a separate document system per specialization:

```text
Pleadings, Contracts, Correspondence, Evidence, Discovery, Medical Records,
Police Reports, Financial Records, Court Orders, Witness Statements,
Depositions, Exhibits, Research, Client Documents, Other
```

`ProfessionalCapabilityProfile` (see [professional-profile.md](professional-profile.md)) may reorder or emphasize categories relevant to a professional type (for example a personal injury attorney sees Medical Records/Insurance emphasized; a criminal defense attorney sees Police Reports/Discovery emphasized) purely as a UI/recommendation layer over the same underlying taxonomy and storage.

## Classification and Access

Every document has a security classification: `PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `PRIVILEGED`, `HIGHLY_RESTRICTED`. Documents default to `CONFIDENTIAL` unless an explicit policy sets otherwise. Search, AI retrieval, and the client portal all honor classification as a hard ceiling, consistent with [permissions.md](permissions.md) and [rag-architecture.md](rag-architecture.md).

## Auditing

Document upload, view, download, and share are all audited events per [security.md](security.md); document processing state transitions are recorded so a failed scan or extraction is traceable, not silent.
