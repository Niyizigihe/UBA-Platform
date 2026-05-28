import logging
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from motor.motor_asyncio import AsyncIOMotorDatabase
import bcrypt

from config import get_settings
from core.time_utils import utc_now
from dependencies import get_mongo

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/users/login")
logger = logging.getLogger("uba.auth")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8")[:72], hashed_password.encode("utf-8"))


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def create_access_token(data: dict) -> str:
    settings = get_settings()
    payload = data.copy()
    payload["exp"] = utc_now() + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


async def validate_token(token: str, mongo: AsyncIOMotorDatabase) -> dict | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[get_settings().jwt_algorithm])
        username = payload.get("sub")
        if not username:
            return None
    except JWTError:
        return None
    return await mongo.users.find_one({"username": username, "disabled": {"$ne": True}})


async def current_user(
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    mongo: Annotated[AsyncIOMotorDatabase, Depends(get_mongo)],
) -> dict:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    authorization = request.headers.get("authorization")
    user = await validate_token(token, mongo)
    logger.info(
        "Auth check: %s %s | Token present: %s | Valid: %s",
        request.method,
        request.url.path,
        bool(authorization),
        bool(user),
    )
    if not user:
        raise credentials_error
    return user


def require_roles(*roles: str):
    async def checker(user: Annotated[dict, Depends(current_user)]) -> dict:
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return checker
