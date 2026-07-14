import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone

from panel.models import (
    Directory, Document, IndexingJob, JobStageLog, STAGE_NAMES,
    ModelConfig, VectorDBConnection, AuditLogEntry,
)

random.seed(42)

DIRECTORIES = [
    dict(name="HR Policies", path="/data/sources/hr-policies", source_type="SharePoint",
         description="Employee handbook, leave policy, benefits documentation"),
    dict(name="Product Documentation", path="/data/sources/product-docs", source_type="Local Filesystem",
         description="User guides, release notes, API references"),
    dict(name="Legal Contracts", path="/data/sources/legal-contracts", source_type="S3 Bucket",
         description="MSAs, NDAs, vendor agreements", vector_db_override="Pinecone (legal-isolated)"),
    dict(name="Engineering Wiki", path="/data/sources/eng-wiki", source_type="Confluence",
         description="Architecture decisions, runbooks, onboarding docs"),
    dict(name="Customer Support KB", path="/data/sources/support-kb", source_type="Google Drive",
         description="Troubleshooting guides, FAQ, macros"),
]

DOC_NAME_POOL = {
    "HR Policies": ["Employee_Handbook_v{}.pdf", "Leave_Policy_{}.docx", "Benefits_Overview_{}.pdf",
                    "Code_of_Conduct.pdf", "Remote_Work_Guidelines.md", "Payroll_FAQ_{}.docx"],
    "Product Documentation": ["Getting_Started_Guide.md", "API_Reference_v{}.html", "Release_Notes_{}.md",
                               "Integration_Guide_Salesforce.pdf", "Admin_Console_Manual.docx", "Changelog_{}.md"],
    "Legal Contracts": ["MSA_Template_{}.pdf", "NDA_Standard_{}.pdf", "Vendor_Agreement_AcmeCorp.pdf",
                         "DPA_GDPR_Addendum.pdf", "SOW_Q{}_2026.pdf"],
    "Engineering Wiki": ["ADR-{}-vector-store-choice.md", "Runbook_Incident_Response.md", "Onboarding_Backend.md",
                          "Architecture_Overview_{}.md", "Postmortem_{}.md", "Deployment_Pipeline.md"],
    "Customer Support KB": ["Troubleshooting_Login_Issues.pdf", "FAQ_Billing_{}.docx", "Macro_Refunds.txt",
                             "Escalation_Matrix.pdf", "Known_Issues_{}.md", "Setup_Guide_Mobile.pdf"],
}

FILE_TYPE_MAP = {".pdf": "pdf", ".docx": "docx", ".md": "md", ".html": "html", ".txt": "txt"}

STATUS_WEIGHTS = [("indexed", 62), ("processing", 6), ("queued", 5), ("pending", 8), ("failed", 9), ("stale", 10)]

ERROR_MESSAGES = [
    "Embedding API rate limit exceeded (429) after 3 retries",
    "PDF parser failed: encrypted document, password required",
    "Chunking timeout: document exceeded 50MB size limit",
    "Vector store upsert failed: index dimension mismatch (1536 vs 3072)",
    "Source connector auth token expired mid-sync",
    "OCR extraction produced empty text — possible scanned image PDF",
]

TRIGGERS = ["manual", "scheduled", "webhook", "bulk_reindex"]


def weighted_status():
    keys = [k for k, w in STATUS_WEIGHTS]
    weights = [w for k, w in STATUS_WEIGHTS]
    return random.choices(keys, weights=weights, k=1)[0]


class Command(BaseCommand):
    help = "Seed the database with realistic demo data for the RAG admin panel."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="Delete existing demo data first")

    def handle(self, *args, **options):
        if options["flush"]:
            AuditLogEntry.objects.all().delete()
            JobStageLog.objects.all().delete()
            IndexingJob.objects.all().delete()
            Document.objects.all().delete()
            Directory.objects.all().delete()
            VectorDBConnection.objects.all().delete()
            ModelConfig.objects.all().delete()
            self.stdout.write(self.style.WARNING("Flushed existing demo data."))

        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "admin12345")
            self.stdout.write(self.style.SUCCESS("Created superuser: admin / admin12345"))

        now = timezone.now()

        # --- Directories & Documents ---
        dir_objs = {}
        for d in DIRECTORIES:
            obj, _ = Directory.objects.get_or_create(name=d["name"], defaults=d)
            dir_objs[d["name"]] = obj

        all_docs = []
        for dname, obj in dir_objs.items():
            names = DOC_NAME_POOL[dname]
            n_docs = random.randint(9, 14)
            for i in range(n_docs):
                template = random.choice(names)
                fname = template.format(random.randint(1, 9)) if "{}" in template else template
                ext = "." + fname.split(".")[-1]
                status = weighted_status()
                updated = now - timedelta(hours=random.randint(1, 900))
                doc = Document(
                    directory=obj,
                    name=fname,
                    file_type=FILE_TYPE_MAP.get(ext, ext.strip(".")),
                    size_kb=random.randint(40, 8000),
                    status=status,
                    chunk_count=random.randint(12, 480) if status in ("indexed", "stale") else 0,
                    vector_count=0,
                    checksum=f"{random.getrandbits(64):016x}"[:12],
                    updated_at=updated,
                    last_indexed_at=updated if status in ("indexed", "stale") else None,
                    error_message=random.choice(ERROR_MESSAGES) if status == "failed" else "",
                )
                doc.vector_count = doc.chunk_count
                all_docs.append(doc)
        Document.objects.bulk_create(all_docs)
        self.stdout.write(self.style.SUCCESS(f"Created {len(all_docs)} documents across {len(dir_objs)} directories."))

        # --- Indexing Jobs (with stage logs) ---
        embedders = ["text-embedding-3-large", "text-embedding-3-small", "embed-english-v3.0", "bge-large-en-v1.5"]
        vector_dbs = ["pgvector", "Pinecone", "Weaviate", "Qdrant"]

        docs_by_dir = {}
        for doc in Document.objects.select_related("directory").all():
            docs_by_dir.setdefault(doc.directory_id, []).append(doc)

        job_count = 0
        for dir_name, obj in dir_objs.items():
            docs = docs_by_dir.get(obj.id, [])
            sample_docs = random.sample(docs, min(len(docs), random.randint(5, 9)))
            for doc in sample_docs:
                started = now - timedelta(hours=random.randint(0, 720), minutes=random.randint(0, 59))
                if doc.status == "indexed":
                    job_status, stage = "succeeded", "complete"
                elif doc.status == "failed":
                    job_status, stage = "failed", random.choice(["extraction", "embedding", "vector_upsert"])
                elif doc.status in ("processing", "queued"):
                    job_status, stage = "running", random.choice(["extraction", "chunking", "embedding", "vector_upsert"])
                elif doc.status == "stale":
                    job_status, stage = "succeeded", "complete"
                else:
                    job_status, stage = "queued", "queued"

                duration = random.randint(8, 240) if job_status in ("succeeded", "failed") else 0
                finished = started + timedelta(seconds=duration) if job_status in ("succeeded", "failed") else None

                job = IndexingJob.objects.create(
                    directory=obj,
                    document=doc,
                    status=job_status,
                    current_stage=stage,
                    trigger=random.choice(TRIGGERS),
                    embedder=random.choice(embedders),
                    vector_db=obj.vector_db_override.split(" ")[0] if obj.vector_db_override else random.choice(vector_dbs),
                    started_at=started,
                    finished_at=finished,
                    duration_sec=duration,
                    docs_processed=1 if job_status == "succeeded" else 0,
                    docs_total=1,
                    chunks_created=doc.chunk_count,
                    error_message=doc.error_message if job_status == "failed" else "",
                )
                job_count += 1

                # stage logs
                idx_target = STAGE_NAMES.index(stage)
                t = started
                logs = []
                for i, s in enumerate(STAGE_NAMES):
                    if i > idx_target:
                        break
                    t = t + timedelta(seconds=random.randint(2, 25))
                    if job_status == "failed" and i == idx_target:
                        logs.append(JobStageLog(job=job, stage=s, timestamp=t, level="ERROR",
                                                 message=doc.error_message or "Stage failed unexpectedly"))
                    elif i == idx_target and job_status == "running":
                        logs.append(JobStageLog(job=job, stage=s, timestamp=t, level="INFO",
                                                 message=f"Stage '{s}' in progress…"))
                    else:
                        logs.append(JobStageLog(job=job, stage=s, timestamp=t, level="INFO",
                                                 message=f"Stage '{s}' completed successfully"))
                JobStageLog.objects.bulk_create(logs)

        self.stdout.write(self.style.SUCCESS(f"Created {job_count} indexing jobs with stage logs."))

        # --- Model Config ---
        ModelConfig.objects.get_or_create(id=1, defaults=dict(
            llm_provider="Anthropic", llm_model="claude-sonnet-5", llm_temperature=0.2,
            llm_max_tokens=1024, llm_top_p=1.0,
            embedder_provider="OpenAI", embedder_model="text-embedding-3-large",
            embedding_dims=3072, chunk_size=512, chunk_overlap=64,
            vector_db_provider="pgvector", vector_db_index="rag-prod-index",
            similarity_metric="cosine", top_k=6,
            retrieval_mode="hybrid", reranker_enabled=True, reranker_model="cohere-rerank-3",
            updated_by="admin",
        ))

        # --- Vector DB Connections ---
        VectorDBConnection.objects.get_or_create(name="Primary Cluster", defaults=dict(
            provider="pgvector", endpoint="postgresql://vector-primary.internal:5432/ragdb",
            namespace="public", status="healthy", is_default=True,
        ))
        legal_conn, _ = VectorDBConnection.objects.get_or_create(name="Legal Isolated Index", defaults=dict(
            provider="Pinecone", endpoint="https://legal-isolated-a1b2.svc.us-east-1-aws.pinecone.io",
            namespace="legal-contracts", status="healthy", is_default=False,
        ))
        legal_conn.directories.add(dir_objs["Legal Contracts"])
        support_conn, _ = VectorDBConnection.objects.get_or_create(name="Support KB Cluster", defaults=dict(
            provider="Qdrant", endpoint="https://qdrant-support.internal:6333",
            namespace="support-kb", status="degraded", is_default=False,
        ))
        support_conn.directories.add(dir_objs["Customer Support KB"])

        # --- Audit Log ---
        actions = [
            ("config", "INFO", "admin", "Updated LLM provider to Anthropic / claude-sonnet-5",
             "Previous: OpenAI / gpt-4.1"),
            ("config", "INFO", "admin", "Enabled hybrid retrieval mode", "dense -> hybrid (dense + BM25)"),
            ("indexing", "INFO", "scheduler", "Scheduled sync started for 'Engineering Wiki'", "5 documents queued"),
            ("indexing", "ERROR", "scheduler", "Indexing job failed during extraction stage", "Employee_Handbook_v3.pdf"),
            ("indexing", "WARN", "system", "Vector store upsert retried after transient timeout", "attempt 2/3"),
            ("auth", "INFO", "admin", "Admin user signed in", "session started"),
            ("query", "INFO", "chatbot", "Retrieval returned 6 chunks below similarity threshold", "query_id=q_88213"),
            ("config", "INFO", "admin", "Rotated vector DB endpoint for Support KB Cluster", "status: degraded"),
            ("system", "WARN", "system", "Embedding API latency elevated", "p95 = 2400ms"),
            ("indexing", "INFO", "webhook", "SharePoint webhook triggered incremental sync", "3 files changed"),
            ("config", "INFO", "admin", "Adjusted chunk size", "512 -> 640 tokens"),
            ("indexing", "INFO", "admin", "Bulk reindex triggered for 'Legal Contracts'", "12 documents"),
        ]
        base_t = now - timedelta(hours=40)
        entries = []
        for i, (cat, level, actor, action, detail) in enumerate(actions):
            entries.append(AuditLogEntry(
                timestamp=base_t + timedelta(hours=i * 3, minutes=random.randint(0, 50)),
                actor=actor, category=cat, level=level, action=action, detail=detail,
                ip_address=f"10.0.{random.randint(0,5)}.{random.randint(2,254)}",
            ))
        AuditLogEntry.objects.bulk_create(entries)

        self.stdout.write(self.style.SUCCESS("Demo data seeding complete."))
