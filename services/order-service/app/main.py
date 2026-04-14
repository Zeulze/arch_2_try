import json
import os
import uuid
from datetime import datetime, timezone
from typing import Annotated

import aio_pika
import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import DateTime, Integer, String, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column



class Settings(BaseSettings):
    service_name: str = "order-service"
    http_port: int = 8000
    database_url: str
    rabbitmq_url: str
    user_service_base_url: str
    exchange_name: str = "domain-events"
    jwt_secret: str
    jwt_issuer: str = "architecture-course"


settings = Settings()


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    item: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


class EventBus:
    def __init__(self) -> None:
        self._conn: aio_pika.RobustConnection | None = None
        self._channel: aio_pika.RobustChannel | None = None
        self._exchange: aio_pika.Exchange | None = None

    async def connect(self) -> None:
        self._conn = await aio_pika.connect_robust(settings.rabbitmq_url)
        self._channel = await self._conn.channel(publisher_confirms=True)
        self._exchange = await self._channel.declare_exchange(
            settings.exchange_name, aio_pika.ExchangeType.TOPIC, durable=True
        )

    async def publish(self, routing_key: str, message: dict) -> None:
        if self._exchange is None:
            raise RuntimeError("event bus not connected")
        body = json.dumps(message).encode("utf-8")
        await self._exchange.publish(
            aio_pika.Message(body=body, content_type="application/json", delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key=routing_key,
        )

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()


event_bus = EventBus()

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


class CreateOrderIn(BaseModel):
    item: str = Field(..., examples=["book"])
    quantity: int = Field(..., ge=1, le=100, examples=[1])


class OrderOut(BaseModel):
    id: int
    user_id: int
    item: str
    quantity: int
    created_at: datetime


root_path = os.getenv("ROOT_PATH", "")
app = FastAPI(title="order-service", version="0.1.0", root_path=root_path)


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
    await event_bus.connect()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await event_bus.close()
    await engine.dispose()


@app.get("/health")
async def health():
    return {"status": "ok", "service": settings.service_name}


async def resolve_user_id_by_email(email: str) -> int:
    url = f"{settings.user_service_base_url}/internal/users/by-email/{email}"
    async with httpx.AsyncClient(timeout=3.0) as client:
        r = await client.get(url)
        if r.status_code == 404:
            raise HTTPException(status_code=400, detail="unknown user")
        if r.status_code >= 400:
            raise HTTPException(status_code=502, detail="user-service error")
        return int(r.json()["id"])


@app.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: CreateOrderIn,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user_id = user.user_id

    order = Order(user_id=user_id, item=payload.item, quantity=payload.quantity)
    db.add(order)
    await db.commit()
    await db.refresh(order)

    await event_bus.publish(
        "order.created",
        {
            "event": "order.created",
            "order_id": order.id,
            "user_id": order.user_id,
            "item": order.item,
            "quantity": order.quantity,
            "created_at": order.created_at.isoformat(),
        },
    )

    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        item=order.item,
        quantity=order.quantity,
        created_at=order.created_at,
    )


@app.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: int,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    q = await db.execute(select(Order).where(Order.id == order_id))
    order = q.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="not found")
    if order.user_id != user.user_id:
        raise HTTPException(status_code=403, detail="forbidden")
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        item=order.item,
        quantity=order.quantity,
        created_at=order.created_at,
    )


@app.post("/orders/legacy", response_model=OrderOut, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_order_legacy(payload: dict, db: Annotated[AsyncSession, Depends(get_db)]):
    """
    Backward-compat endpoint (hidden from Swagger).
    Expected payload: { user_email, item, quantity }
    """
    user_email = str(payload.get("user_email", ""))
    item = str(payload.get("item", ""))
    quantity = int(payload.get("quantity", 1))
    if not user_email or not item:
        raise HTTPException(status_code=422, detail="invalid payload")
    user_id = await resolve_user_id_by_email(user_email)

    order = Order(user_id=user_id, item=item, quantity=quantity)
    db.add(order)
    await db.commit()
    await db.refresh(order)
    await event_bus.publish(
        "order.created",
        {
            "event": "order.created",
            "order_id": order.id,
            "user_id": order.user_id,
            "item": order.item,
            "quantity": order.quantity,
            "created_at": order.created_at.isoformat(),
        },
    )
    return OrderOut(id=order.id, user_id=order.user_id, item=order.item, quantity=order.quantity, created_at=order.created_at)


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("HTTP_PORT", "8000")))


if __name__ == "__main__":
    main()

