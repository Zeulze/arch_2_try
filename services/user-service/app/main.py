import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from pydantic import BaseModel, EmailStr
from pydantic_settings import BaseSettings
from sqlalchemy import DateTime, String, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Settings(BaseSettings):
    service_name: str = "user-service"
    http_port: int = 8000
    database_url: str
    jwt_secret: str
    jwt_issuer: str = "architecture-course"
    jwt_exp_minutes: int = 60


settings = Settings() 


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        try:
            await conn.execute(
                text(
                    "ALTER TABLE users "
                    "ALTER COLUMN created_at TYPE TIMESTAMPTZ "
                    "USING created_at AT TIME ZONE 'UTC'"
                )
            )
        except Exception:
            pass


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def issue_token(user_id: int, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "iss": settings.jwt_issuer,
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_exp_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: EmailStr
    created_at: datetime


root_path = os.getenv("ROOT_PATH", "")
app = FastAPI(title="user-service", version="0.1.0", root_path=root_path)


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response


app.add_middleware(RequestIdMiddleware)


@app.on_event("startup")
async def on_startup() -> None:
    await init_db()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await engine.dispose()


@app.get("/health")
async def health():
    return {"status": "ok", "service": settings.service_name}


@app.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterIn, db: Annotated[AsyncSession, Depends(get_db)]):
    q = await db.execute(select(User).where(User.email == str(payload.email)))
    if q.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="email already registered")

    user = User(email=str(payload.email), password_hash=sha256_hex(payload.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserOut(id=user.id, email=user.email, created_at=user.created_at)


@app.post("/auth/login", response_model=TokenOut)
async def login(payload: LoginIn, db: Annotated[AsyncSession, Depends(get_db)]):
    q = await db.execute(select(User).where(User.email == str(payload.email)))
    user = q.scalar_one_or_none()
    if user is None or user.password_hash != sha256_hex(payload.password):
        raise HTTPException(status_code=401, detail="invalid credentials")

    return TokenOut(access_token=issue_token(user.id, user.email))


@app.get("/users/{user_id}", response_model=UserOut)
async def get_user(user_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    q = await db.execute(select(User).where(User.id == user_id))
    user = q.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="not found")
    return UserOut(id=user.id, email=user.email, created_at=user.created_at)


@app.get("/internal/users/by-email/{email}", response_model=UserOut)
async def internal_by_email(email: str, db: Annotated[AsyncSession, Depends(get_db)]):
    q = await db.execute(select(User).where(User.email == email))
    user = q.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="not found")
    return UserOut(id=user.id, email=user.email, created_at=user.created_at)


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("HTTP_PORT", "8000")))


if __name__ == "__main__":
    main()

