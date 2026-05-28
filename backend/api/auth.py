from typing import Annotated

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.auth import create_access_token, current_user, hash_password, verify_password
from dependencies import get_mongo
from models.user import Token

router = APIRouter(prefix="/api/auth", tags=["auth"])


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class UpdateProfileRequest(BaseModel):
    email: str | None = None
    display_name: str | None = None


def public_user(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "username": doc["username"],
        "email": doc.get("email"),
        "role": doc.get("role"),
        "disabled": doc.get("disabled", False),
        "created_at": doc.get("created_at"),
    }


@router.post("/login", response_model=Token)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    user = await mongo.users.find_one({"username": form.username})
    if not user or not verify_password(form.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return {"access_token": create_access_token({"sub": user["username"], "role": user["role"]})}


@router.get("/me")
async def me(user: Annotated[dict, Depends(current_user)]) -> dict:
    return public_user(user)


@router.put("/me")
async def update_me(payload: UpdateProfileRequest, user: Annotated[dict, Depends(current_user)], mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    update = {}
    if payload.email is not None:
        update["email"] = payload.email
    if payload.display_name is not None:
        update["display_name"] = payload.display_name
    if update:
        await mongo.users.update_one({"username": user["username"]}, {"$set": update})
    refreshed = await mongo.users.find_one({"username": user["username"]})
    return public_user(refreshed or user)


@router.post("/change-password")
async def change_password(payload: ChangePasswordRequest, user: Annotated[dict, Depends(current_user)], mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)]) -> dict:
    if not verify_password(payload.current_password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    await mongo.users.update_one({"username": user["username"]}, {"$set": {"password_hash": hash_password(payload.new_password)}})
    return {"ok": True}
