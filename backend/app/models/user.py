from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    created_at: datetime
    preferences: dict = {}


class UserInDB(BaseModel):
    id: str
    name: str
    email: str
    password_hash: str
    created_at: datetime = datetime.utcnow()
    last_login: Optional[datetime] = None
    preferences: dict = {}
    subscription_tier: str = "free"
