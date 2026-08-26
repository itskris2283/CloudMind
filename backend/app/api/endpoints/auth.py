from datetime import datetime
from fastapi import APIRouter, HTTPException, status
from app.database.mongodb import get_db
from app.models.user import UserCreate, UserLogin
from app.auth.jwt import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.schemas.api import api_response

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register")
async def register(data: UserCreate):
    db = get_db()
    existing = await db.users.find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = {
        "name": data.name,
        "email": data.email,
        "password_hash": hash_password(data.password),
        "created_at": datetime.utcnow(),
        "last_login": None,
        "preferences": {},
        "subscription_tier": "free",
    }

    result = await db.users.insert_one(user)
    user_id = str(result.inserted_id)

    access_token = create_access_token({"sub": user_id, "email": data.email})
    refresh_token = create_refresh_token({"sub": user_id, "email": data.email})

    return api_response(
        data={
            "user": {"id": user_id, "name": data.name, "email": data.email},
            "access_token": access_token,
            "refresh_token": refresh_token,
        }
    )


@router.post("/login")
async def login(data: UserLogin):
    db = get_db()
    user = await db.users.find_one({"email": data.email})
    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    await db.users.update_one(
        {"_id": user["_id"]}, {"$set": {"last_login": datetime.utcnow()}}
    )

    user_id = str(user["_id"])
    access_token = create_access_token({"sub": user_id, "email": data.email})
    refresh_token = create_refresh_token({"sub": user_id, "email": data.email})

    return api_response(
        data={
            "user": {"id": user_id, "name": user["name"], "email": user["email"]},
            "access_token": access_token,
            "refresh_token": refresh_token,
        }
    )


@router.post("/refresh")
async def refresh(token_data: dict):
    token = token_data.get("token", "")
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    access_token = create_access_token(
        {"sub": payload["sub"], "email": payload["email"]}
    )
    return api_response(data={"access_token": access_token})


@router.get("/me")
async def get_me():
    return api_response(data={"message": "Authentication required"})
