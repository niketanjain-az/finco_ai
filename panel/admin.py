from django.contrib import admin
from .models import (
    Directory, Document, IndexingJob, JobStageLog,
    ModelConfig, VectorDBConnection, AuditLogEntry,
)

admin.site.register(Directory)
admin.site.register(Document)
admin.site.register(IndexingJob)
admin.site.register(JobStageLog)
admin.site.register(ModelConfig)
admin.site.register(VectorDBConnection)
admin.site.register(AuditLogEntry)
