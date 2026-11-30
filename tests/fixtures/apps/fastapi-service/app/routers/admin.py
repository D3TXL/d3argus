from fastapi import APIRouter

from app.deps import DbSession
from app.models import User

router = APIRouter()


@router.get("/users")
def list_users(db: DbSession) -> list[User]:
    return db.query(User).all()


@router.post("/users/{user_id}/disable")
def disable_user(user_id: int, db: DbSession) -> User:
    user = db.get(User, user_id)
    user.disabled = True
    db.commit()
    return user
