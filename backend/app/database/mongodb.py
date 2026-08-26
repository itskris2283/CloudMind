from typing import Optional
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from app.config.settings import settings

client: Optional[AsyncIOMotorClient] = None
db: Optional[AsyncIOMotorDatabase] = None


async def connect_db():
    global client, db
    client = AsyncIOMotorClient(settings.MONGODB_URI)
    db = client[settings.MONGODB_DB_NAME]
    await _create_indexes()


async def disconnect_db():
    global client
    if client:
        client.close()


async def _create_indexes():
    if db is None:
        return
    await db.users.create_index("email", unique=True)
    await db.projects.create_index("user_id")
    await db.projects.create_index([("user_id", 1), ("created_at", -1)])
    await db.resources.create_index([("project_id", 1), ("type", 1)])
    await db.resources.create_index([("project_id", 1), ("name", 1)])
    await db.resources.create_index("project_id")
    await db.relationships.create_index([("project_id", 1), ("source", 1)])
    await db.relationships.create_index([("project_id", 1), ("target", 1)])
    await db.knowledge_graph.create_index("project_id")
    await db.chat_sessions.create_index([("project_id", 1), ("created_at", -1)])
    await db.messages.create_index("session_id")
    await db.reports.create_index("project_id")
    await db.documentation.create_index("project_id")
    await db.security_analysis.create_index("project_id")
    await db.dna_profiles.create_index("project_id")
    await db.activity_logs.create_index([("project_id", 1), ("created_at", -1)])
    await db.activity_logs.create_index([("user_id", 1), ("created_at", -1)])


def get_db() -> AsyncIOMotorDatabase:
    if db is None:
        raise RuntimeError("Database not initialized")
    return db
