import uuid
from django.db import models
from django.utils import timezone


class Directory(models.Model):
    """A managed source directory / collection of documents."""
    name = models.CharField(max_length=120)
    path = models.CharField(max_length=255, help_text="Source path or connector location")
    description = models.CharField(max_length=255, blank=True)
    source_type = models.CharField(max_length=40, default="Local Filesystem", choices=[
        ("Local Filesystem", "Local Filesystem"),
        ("S3 Bucket", "S3 Bucket"),
        ("SharePoint", "SharePoint"),
        ("Confluence", "Confluence"),
        ("Google Drive", "Google Drive"),
    ])
    vector_db_override = models.CharField(max_length=60, blank=True, help_text="Optional per-source vector DB override")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "directories"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def doc_count(self):
        return self.documents.count()

    @property
    def indexed_count(self):
        return self.documents.filter(status="indexed").count()

    @property
    def failed_count(self):
        return self.documents.filter(status="failed").count()

    @property
    def pending_count(self):
        return self.documents.filter(status__in=["pending", "processing", "queued"]).count()

    @property
    def health_pct(self):
        if self.doc_count == 0:
            return 100
        return round((self.indexed_count / self.doc_count) * 100)


class Document(models.Model):
    STATUS_CHOICES = [
        ("indexed", "Indexed"),
        ("processing", "Processing"),
        ("queued", "Queued"),
        ("pending", "Pending"),
        ("failed", "Failed"),
        ("stale", "Needs Reindex"),
    ]
    FILE_TYPES = ["pdf", "docx", "md", "html", "txt", "csv", "pptx"]

    directory = models.ForeignKey(Directory, on_delete=models.CASCADE, related_name="documents")
    name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, default="pdf")
    size_kb = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    chunk_count = models.PositiveIntegerField(default=0)
    vector_count = models.PositiveIntegerField(default=0)
    checksum = models.CharField(max_length=16, blank=True)
    last_indexed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)
    error_message = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.name


STAGE_NAMES = [
    "queued",
    "extraction",
    "chunking",
    "embedding",
    "vector_upsert",
    "metadata_sync",
    "complete",
]

STAGE_LABELS = {
    "queued": "Queued",
    "extraction": "Parsing & Extraction",
    "chunking": "Chunking",
    "embedding": "Embedding Generation",
    "vector_upsert": "Vector Store Upsert",
    "metadata_sync": "Metadata Sync",
    "complete": "Complete",
}


class IndexingJob(models.Model):
    JOB_STATUS = [
        ("running", "Running"),
        ("succeeded", "Succeeded"),
        ("failed", "Failed"),
        ("queued", "Queued"),
        ("cancelled", "Cancelled"),
    ]
    TRIGGER_CHOICES = [
        ("manual", "Manual Trigger"),
        ("scheduled", "Scheduled Sync"),
        ("webhook", "Source Webhook"),
        ("bulk_reindex", "Bulk Reindex"),
    ]

    job_id = models.CharField(max_length=20, unique=True, editable=False)
    directory = models.ForeignKey(Directory, on_delete=models.CASCADE, related_name="jobs")
    document = models.ForeignKey(Document, on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs")
    status = models.CharField(max_length=20, choices=JOB_STATUS, default="queued")
    current_stage = models.CharField(max_length=30, choices=[(s, STAGE_LABELS[s]) for s in STAGE_NAMES], default="queued")
    trigger = models.CharField(max_length=20, choices=TRIGGER_CHOICES, default="manual")
    embedder = models.CharField(max_length=60, blank=True)
    vector_db = models.CharField(max_length=60, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_sec = models.PositiveIntegerField(default=0)
    docs_processed = models.PositiveIntegerField(default=0)
    docs_total = models.PositiveIntegerField(default=1)
    chunks_created = models.PositiveIntegerField(default=0)
    error_message = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def save(self, *args, **kwargs):
        if not self.job_id:
            self.job_id = f"JOB-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.job_id

    @property
    def stage_index(self):
        try:
            return STAGE_NAMES.index(self.current_stage)
        except ValueError:
            return 0

    @property
    def progress_pct(self):
        return round((self.stage_index / (len(STAGE_NAMES) - 1)) * 100)

    def stage_status(self, stage_name):
        """Return 'done' | 'active' | 'failed' | 'pending' for a given stage, used in template."""
        idx = STAGE_NAMES.index(stage_name)
        if self.status == "failed" and idx == self.stage_index:
            return "failed"
        if idx < self.stage_index:
            return "done"
        if idx == self.stage_index:
            return "done" if self.status == "succeeded" else "active"
        return "pending"


class JobStageLog(models.Model):
    """Individual stage timing/log entries for a job, for the pipeline detail view."""
    job = models.ForeignKey(IndexingJob, on_delete=models.CASCADE, related_name="stage_logs")
    stage = models.CharField(max_length=30)
    message = models.CharField(max_length=255)
    timestamp = models.DateTimeField(default=timezone.now)
    level = models.CharField(max_length=10, default="INFO", choices=[
        ("INFO", "INFO"), ("WARN", "WARN"), ("ERROR", "ERROR"), ("DEBUG", "DEBUG"),
    ])

    class Meta:
        ordering = ["timestamp"]


class ModelConfig(models.Model):
    """Singleton-ish active pipeline configuration (LLM / Embedder / Vector DB defaults)."""
    llm_provider = models.CharField(max_length=60, default="OpenAI")
    llm_model = models.CharField(max_length=80, default="gpt-4.1")
    llm_temperature = models.FloatField(default=0.2)
    llm_max_tokens = models.PositiveIntegerField(default=1024)
    llm_top_p = models.FloatField(default=1.0)

    embedder_provider = models.CharField(max_length=60, default="OpenAI")
    embedder_model = models.CharField(max_length=80, default="text-embedding-3-large")
    embedding_dims = models.PositiveIntegerField(default=3072)
    chunk_size = models.PositiveIntegerField(default=512)
    chunk_overlap = models.PositiveIntegerField(default=64)

    vector_db_provider = models.CharField(max_length=60, default="pgvector")
    vector_db_index = models.CharField(max_length=80, default="rag-prod-index")
    similarity_metric = models.CharField(max_length=20, default="cosine")
    top_k = models.PositiveIntegerField(default=6)

    retrieval_mode = models.CharField(max_length=30, default="hybrid", choices=[
        ("dense", "Dense only"), ("hybrid", "Hybrid (dense + BM25)"), ("sparse", "Sparse only"),
    ])
    reranker_enabled = models.BooleanField(default=True)
    reranker_model = models.CharField(max_length=80, default="cohere-rerank-3")

    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=80, default="admin")

    class Meta:
        verbose_name = "Pipeline Configuration"

    def __str__(self):
        return "Active Pipeline Configuration"


class VectorDBConnection(models.Model):
    """Per-source vector DB routing, shown in Settings > Vector DBs by Source."""
    name = models.CharField(max_length=80)
    provider = models.CharField(max_length=60)
    endpoint = models.CharField(max_length=120)
    namespace = models.CharField(max_length=80, blank=True)
    directories = models.ManyToManyField(Directory, blank=True, related_name="vector_connections")
    status = models.CharField(max_length=20, default="healthy", choices=[
        ("healthy", "Healthy"), ("degraded", "Degraded"), ("unreachable", "Unreachable"),
    ])
    is_default = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class AuditLogEntry(models.Model):
    LEVEL_CHOICES = [("INFO", "INFO"), ("WARN", "WARN"), ("ERROR", "ERROR")]
    CATEGORY_CHOICES = [
        ("indexing", "Indexing"),
        ("config", "Configuration"),
        ("auth", "Authentication"),
        ("query", "Query / Retrieval"),
        ("system", "System"),
    ]
    timestamp = models.DateTimeField(default=timezone.now)
    actor = models.CharField(max_length=80, default="system")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="system")
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default="INFO")
    action = models.CharField(max_length=120)
    detail = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    related_job = models.ForeignKey(IndexingJob, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-timestamp"]
        verbose_name_plural = "audit log entries"

    def __str__(self):
        return f"{self.timestamp} {self.action}"
