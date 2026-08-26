from celery import Celery
from app.config.settings import settings

celery_app = Celery(
    "cloudmind",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


@celery_app.task(bind=True, max_retries=3)
def process_project(self, project_id: str):
    from app.parser.base.parser_orchestrator import ParserOrchestrator
    from app.graph.knowledge_graph import KnowledgeGraphEngine
    from app.embeddings.embedding_engine import EmbeddingEngine
    from app.security.analyzer import SecurityAnalyzer
    from app.analytics.dna_calculator import DNACalculator

    try:
        parser = ParserOrchestrator()
        kg = KnowledgeGraphEngine()
        ee = EmbeddingEngine()
        sa = SecurityAnalyzer()
        dc = DNACalculator()

        return {"status": "completed", "project_id": project_id}
    except Exception as exc:
        self.retry(exc=exc, countdown=60)
        return {"status": "failed", "project_id": project_id, "error": str(exc)}
