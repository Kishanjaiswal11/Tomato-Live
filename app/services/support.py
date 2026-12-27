from datetime import UTC, datetime
from uuid import UUID

from redis import Redis
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ServiceError, require
from app.models import Role, User
from app.order_models import Order, Status
from app.services.intent import Tool, predict
from app.services.orders import find
from app.services.tracking import snapshot


def classify(order: Order, minutes: int) -> str:
    """Classify the observed stage, never infer traffic or restaurant intent."""
    if order.status in (Status.DELIVERED, Status.CANCELLED):
        return "closed"
    start = order.paid_at if order.status == Status.PLACED and order.paid_at else order.changed_at
    if (datetime.now(UTC) - start).total_seconds() < minutes * 60:
        return "no_stage_overrun"
    if order.status == Status.PLACED:
        return "awaiting_restaurant" if order.paid_at else "awaiting_payment"
    if order.status == Status.READY:
        return "awaiting_pickup" if order.rider_id else "awaiting_assignment"
    if order.status == Status.ACCEPTED:
        return "preparation"
    return "in_transit"


def get_order_status(order: Order, redis: Redis, config: Settings) -> dict:
    facts = snapshot(order, redis, config.eta_speed_kmh)
    facts["paid"] = order.paid_at is not None
    return facts


def explain_delay(order: Order, redis: Redis, config: Settings) -> dict:
    return {
        **get_order_status(order, redis, config),
        "delay_class": classify(order, config.delay_stage_minutes),
    }


TOOLS = {Tool.STATUS: get_order_status, Tool.DELAY: explain_delay}


def limit_requests(redis: Redis, user_id: UUID, limit: int) -> None:
    """One fixed 60-second window per customer, shared across API processes."""
    count, ttl = redis.eval(
        """
        local count = redis.call('INCR', KEYS[1])
        if count == 1 then redis.call('EXPIRE', KEYS[1], 60) end
        return {count, redis.call('TTL', KEYS[1])}
    """,
        1,
        f"tomato:support:{user_id}",
    )
    if count > limit:
        raise ServiceError(
            429, "rate_limited", "Too many support requests", retry_after=max(1, ttl)
        )


def ask(
    db: Session, redis: Redis, config: Settings, user: User, order_id: UUID, question: str
) -> dict:
    require(user.role == Role.customer)
    limit_requests(redis, user.id, config.support_per_minute)
    order = find(db, order_id)
    require(order.customer_id == user.id)
    tool = predict(question)
    if not tool:
        raise ServiceError(422, "unsupported_question", "Ask about order status, ETA or delay")
    facts = TOOLS[tool](order, redis, config)
    answer = [f"Your order status is {facts['status']}."]
    answer.append("Payment succeeded." if facts["paid"] else "No successful payment is recorded.")
    if order.status == Status.READY and not order.rider_id:
        answer.append("Waiting for a rider to accept.")
    if location := facts["location"]:
        answer.append(f"The rider was last at {location['lat']:.5f}, {location['lng']:.5f}.")
        answer.append(f"Estimated remaining travel time is {facts['eta_seconds']} seconds.")
    elif order.status not in (Status.DELIVERED, Status.CANCELLED):
        answer.append("A live ETA is unavailable.")
    if tool == Tool.DELAY:
        stage = facts["delay_class"]
        if stage == "no_stage_overrun":
            answer.append("I cannot confirm a delay from the current stage duration.")
        elif stage != "closed":
            answer.append(
                f"The current stage has exceeded {config.delay_stage_minutes} minutes "
                f"({stage.replace('_', ' ')})."
            )
        answer.append("No further cause is confirmed.")
    return {"answer": " ".join(answer), "tool": tool, "facts": facts}
