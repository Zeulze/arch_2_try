import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Annotated

import aio_pika
import boto3
import jwt
from botocore.client import Config
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from pydantic_settings import BaseSettings
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import DateTime, Integer, String, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column



class Settings(BaseSettings):
    service_name: str = "media-service"
    http_port: int = 8000
    database_url: str
    rabbitmq_url: str
    exchange_name: str = "domain-events"

    jwt_secret: str
    jwt_issuer: str = "architecture-course"

    s3_endpoint_url: str
    s3_access_key: str
    s3_secret_key: str
    s3_bucket: str
    s3_region: str = "us-east-1"


settings = Settings()


class Base(DeclarativeBase):
    pass


class MediaObject(Base):
    __tablename__ = "media_objects"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    object_key: Mapped[str] = mapped_column(String(512), unique=True, index=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
    )


async def ensure_bucket() -> None:
    def _ensure() -> None:
        c = s3_client()
        try:
            c.head_bucket(Bucket=settings.s3_bucket)
        except Exception:
            c.create_bucket(Bucket=settings.s3_bucket)

    await asyncio.to_thread(_ensure)


async def put_object(key: str, content: bytes, content_type: str) -> None:
    def _put() -> None:
        c = s3_client()
        c.put_object(Bucket=settings.s3_bucket, Key=key, Body=content, ContentType=content_type)

    await asyncio.to_thread(_put)


async def get_object_bytes(key: str) -> bytes:
    def _get() -> bytes:
        c = s3_client()
        obj = c.get_object(Bucket=settings.s3_bucket, Key=key)
        return obj["Body"].read()

    return await asyncio.to_thread(_get)


class EventConsumer:
    def __init__(self) -> None:
        self._conn: aio_pika.RobustConnection | None = None
        self._channel: aio_pika.RobustChannel | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._conn = await aio_pika.connect_robust(settings.rabbitmq_url)
        self._channel = await self._conn.channel()
        exchange = await self._channel.declare_exchange(settings.exchange_name, aio_pika.ExchangeType.TOPIC, durable=True)

        queue = await self._channel.declare_queue(
            name=f"{settings.service_name}.queue",
            durable=True,
        )
        await queue.bind(exchange, routing_key="order.*")

        async def _consume() -> None:
            async with queue.iterator() as it:
                async for message in it:
                    async with message.process():
                        _ = json.loads(message.body.decode("utf-8"))

        self._task = asyncio.create_task(_consume())

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
        if self._conn is not None:
            await self._conn.close()


consumer = EventConsumer()

auth_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    user_id: int
    email: str


def decode_access_token(token: str) -> CurrentUser:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "iss", "sub"]},
        )
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid token")

    try:
        return CurrentUser(user_id=int(payload["sub"]), email=str(payload["email"]))
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token claims")


async def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(auth_scheme)],
) -> CurrentUser:
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=401, detail="missing bearer token")
    return decode_access_token(creds.credentials)


class MediaOut(BaseModel):
    id: int
    user_id: int
    object_key: str
    filename: str
    content_type: str
    created_at: datetime


root_path = os.getenv("ROOT_PATH", "")
app = FastAPI(title="media-service", version="0.1.0", root_path=root_path)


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
    await ensure_bucket()
    await consumer.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await consumer.close()
    await engine.dispose()


@app.get("/health")
async def health():
    return {"status": "ok", "service": settings.service_name}


@app.post("/media/upload", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
async def upload_media(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
):
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="empty file")

    object_key = f"user-{user.user_id}/{int(datetime.now(timezone.utc).timestamp())}-{file.filename}"
    await put_object(object_key, content, file.content_type or "application/octet-stream")

    rec = MediaObject(
        user_id=user.user_id,
        object_key=object_key,
        filename=file.filename,
        content_type=file.content_type or "application/octet-stream",
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)

    return MediaOut(
        id=rec.id,
        user_id=rec.user_id,
        object_key=rec.object_key,
        filename=rec.filename,
        content_type=rec.content_type,
        created_at=rec.created_at,
    )


@app.get("/media/object/{media_id}")
async def download_media(
    media_id: int,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    q = await db.execute(select(MediaObject).where(MediaObject.id == media_id))
    rec = q.scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="not found")
    if rec.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="forbidden")
    content = await get_object_bytes(rec.object_key)

    async def _iter_bytes():
        yield content

    return StreamingResponse(
        _iter_bytes(),
        media_type=rec.content_type,
        headers={"Content-Disposition": f'attachment; filename="{rec.filename}"'},
    )


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("HTTP_PORT", "8000")))


if __name__ == "__main__":
    main()

