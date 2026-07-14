import random
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.db.models import Count, Q

from .models import (
    Directory, Document, IndexingJob, JobStageLog, STAGE_NAMES, STAGE_LABELS,
    ModelConfig, VectorDBConnection, AuditLogEntry,
)


def _log(request, action, category="system", level="INFO", detail="", related_job=None):
    AuditLogEntry.objects.create(
        actor=getattr(request.user, "username", "demo_admin") or "demo_admin",
        category=category,
        level=level,
        action=action,
        detail=detail,
        ip_address="127.0.0.1",
        related_job=related_job,
    )


@login_required
def dashboard(request):
    directories = Directory.objects.all()
    total_docs = Document.objects.count()
    indexed = Document.objects.filter(status="indexed").count()
    failed = Document.objects.filter(status="failed").count()
    processing = Document.objects.filter(status__in=["processing", "queued"]).count()

    recent_jobs = IndexingJob.objects.select_related("directory").all()[:6]
    running_jobs = IndexingJob.objects.filter(status="running").count()
    failed_jobs_24h = IndexingJob.objects.filter(status="failed").count()

    cfg = ModelConfig.objects.first()
    recent_logs = AuditLogEntry.objects.all()[:8]

    total_vectors = sum(d.vector_count for d in Document.objects.all())

    context = {
        "directories": directories,
        "total_docs": total_docs,
        "indexed": indexed,
        "failed": failed,
        "processing": processing,
        "recent_jobs": recent_jobs,
        "running_jobs": running_jobs,
        "failed_jobs_24h": failed_jobs_24h,
        "cfg": cfg,
        "recent_logs": recent_logs,
        "total_vectors": total_vectors,
        "health_pct": round((indexed / total_docs) * 100) if total_docs else 100,
        "active": "dashboard",
    }
    return render(request, "panel/dashboard.html", context)


@login_required
def documents_view(request):
    directories = Directory.objects.annotate(doc_total=Count("documents"))
    dir_id = request.GET.get("directory")
    status = request.GET.get("status")
    q = request.GET.get("q", "").strip()

    docs = Document.objects.select_related("directory").all()
    if dir_id:
        docs = docs.filter(directory_id=dir_id)
    if status:
        docs = docs.filter(status=status)
    if q:
        docs = docs.filter(name__icontains=q)

    context = {
        "directories": directories,
        "docs": docs[:200],
        "selected_dir": int(dir_id) if dir_id else None,
        "selected_status": status,
        "q": q,
        "status_choices": Document.STATUS_CHOICES,
        "active": "documents",
    }
    return render(request, "panel/documents.html", context)


@login_required
def document_detail(request, doc_id):
    doc = get_object_or_404(Document, id=doc_id)
    jobs = doc.jobs.all()[:10]
    context = {"doc": doc, "jobs": jobs, "active": "documents"}
    return render(request, "panel/document_detail.html", context)


@login_required
def document_reindex(request, doc_id):
    doc = get_object_or_404(Document, id=doc_id)
    doc.status = "queued"
    doc.save()
    job = IndexingJob.objects.create(
        directory=doc.directory,
        document=doc,
        status="queued",
        current_stage="queued",
        trigger="manual",
        embedder="text-embedding-3-large",
        vector_db="pgvector",
        docs_total=1,
    )
    _log(request, f"Manual reindex triggered for '{doc.name}'", category="indexing",
         detail=f"job={job.job_id}", related_job=job)
    messages.success(request, f"Reindex job {job.job_id} queued for '{doc.name}'.")
    return redirect("document_detail", doc_id=doc.id)


@login_required
def pipeline_view(request):
    status = request.GET.get("status")
    trigger = request.GET.get("trigger")
    jobs = IndexingJob.objects.select_related("directory", "document").all()
    if status:
        jobs = jobs.filter(status=status)
    if trigger:
        jobs = jobs.filter(trigger=trigger)

    context = {
        "jobs": jobs[:150],
        "status_choices": IndexingJob.JOB_STATUS,
        "trigger_choices": IndexingJob.TRIGGER_CHOICES,
        "selected_status": status,
        "selected_trigger": trigger,
        "stage_names": STAGE_NAMES,
        "stage_labels": STAGE_LABELS,
        "active": "pipeline",
    }
    return render(request, "panel/pipeline.html", context)


@login_required
def job_detail(request, job_id):
    job = get_object_or_404(IndexingJob, job_id=job_id)
    logs = job.stage_logs.all()
    stages = [
        {"key": s, "label": STAGE_LABELS[s], "state": job.stage_status(s)}
        for s in STAGE_NAMES
    ]
    context = {"job": job, "logs": logs, "stages": stages, "active": "pipeline"}
    return render(request, "panel/job_detail.html", context)


@login_required
def settings_view(request):
    cfg, _ = ModelConfig.objects.get_or_create(id=1)

    LLM_OPTIONS = {
        "OpenAI": ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "o3"],
        "Anthropic": ["claude-sonnet-5", "claude-opus-4-8", "claude-haiku-4-5"],
        "Meta": ["llama-3.3-70b-instruct", "llama-3.1-8b-instruct"],
        "Mistral": ["mistral-large-2", "mixtral-8x22b"],
        "Local / Self-hosted": ["qwen2.5-32b-vllm", "llama-3.3-70b-vllm"],
    }
    EMBEDDER_OPTIONS = {
        "OpenAI": ["text-embedding-3-large", "text-embedding-3-small"],
        "Cohere": ["embed-english-v3.0", "embed-multilingual-v3.0"],
        "Voyage AI": ["voyage-3-large", "voyage-3-lite"],
        "Open Source (BGE)": ["bge-large-en-v1.5", "bge-m3"],
    }
    VECTOR_DB_OPTIONS = ["pgvector", "Pinecone", "Weaviate", "Qdrant", "Chroma", "Milvus", "Elasticsearch (kNN)"]

    if request.method == "POST":
        cfg.llm_provider = request.POST.get("llm_provider", cfg.llm_provider)
        cfg.llm_model = request.POST.get("llm_model", cfg.llm_model)
        cfg.llm_temperature = float(request.POST.get("llm_temperature", cfg.llm_temperature) or 0)
        cfg.llm_max_tokens = int(request.POST.get("llm_max_tokens", cfg.llm_max_tokens) or 0)
        cfg.llm_top_p = float(request.POST.get("llm_top_p", cfg.llm_top_p) or 0)

        cfg.embedder_provider = request.POST.get("embedder_provider", cfg.embedder_provider)
        cfg.embedder_model = request.POST.get("embedder_model", cfg.embedder_model)
        cfg.embedding_dims = int(request.POST.get("embedding_dims", cfg.embedding_dims) or 0)
        cfg.chunk_size = int(request.POST.get("chunk_size", cfg.chunk_size) or 0)
        cfg.chunk_overlap = int(request.POST.get("chunk_overlap", cfg.chunk_overlap) or 0)

        cfg.vector_db_provider = request.POST.get("vector_db_provider", cfg.vector_db_provider)
        cfg.vector_db_index = request.POST.get("vector_db_index", cfg.vector_db_index)
        cfg.similarity_metric = request.POST.get("similarity_metric", cfg.similarity_metric)
        cfg.top_k = int(request.POST.get("top_k", cfg.top_k) or 0)

        cfg.retrieval_mode = request.POST.get("retrieval_mode", cfg.retrieval_mode)
        cfg.reranker_enabled = request.POST.get("reranker_enabled") == "on"
        cfg.reranker_model = request.POST.get("reranker_model", cfg.reranker_model)
        cfg.updated_by = getattr(request.user, "username", "demo_admin") or "demo_admin"
        cfg.save()

        _log(request, "Pipeline configuration updated", category="config",
             detail=f"LLM={cfg.llm_provider}/{cfg.llm_model}, Embedder={cfg.embedder_provider}/{cfg.embedder_model}, VectorDB={cfg.vector_db_provider}")
        messages.success(request, "Configuration saved. New settings apply to future indexing and query jobs.")
        return redirect("settings")

    context = {
        "cfg": cfg,
        "llm_options": LLM_OPTIONS,
        "embedder_options": EMBEDDER_OPTIONS,
        "vector_db_options": VECTOR_DB_OPTIONS,
        "active": "settings",
    }
    return render(request, "panel/settings.html", context)


@login_required
def vector_db_settings(request):
    connections = VectorDBConnection.objects.prefetch_related("directories").all()
    directories = Directory.objects.all()
    context = {"connections": connections, "directories": directories, "active": "settings"}
    return render(request, "panel/vector_db_settings.html", context)


@login_required
def logs_view(request):
    category = request.GET.get("category")
    level = request.GET.get("level")
    q = request.GET.get("q", "").strip()

    logs = AuditLogEntry.objects.all()
    if category:
        logs = logs.filter(category=category)
    if level:
        logs = logs.filter(level=level)
    if q:
        logs = logs.filter(Q(action__icontains=q) | Q(detail__icontains=q) | Q(actor__icontains=q))

    context = {
        "logs": logs[:300],
        "category_choices": AuditLogEntry.CATEGORY_CHOICES,
        "level_choices": AuditLogEntry.LEVEL_CHOICES,
        "selected_category": category,
        "selected_level": level,
        "q": q,
        "active": "logs",
    }
    return render(request, "panel/logs.html", context)
