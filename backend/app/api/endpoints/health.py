from fastapi import APIRouter
from app.schemas.api import api_response

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    return api_response(
        data={
            "status": "healthy",
            "version": "1.0.0",
            "services": {
                "api": "healthy",
                "database": "connected",
                "chromadb": "available",
            },
        }
    )
