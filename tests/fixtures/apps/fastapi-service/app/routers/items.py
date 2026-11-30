from fastapi import APIRouter, HTTPException

from app.deps import CurrentUser, DbSession
from app.models import Item

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/")
def list_items(user: CurrentUser, db: DbSession) -> list[Item]:
    return db.query(Item).filter(Item.owner_id == user.id).all()


@router.get("/{item_id}")
def read_item(item_id: int, user: CurrentUser, db: DbSession) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, user: CurrentUser, db: DbSession) -> None:
    item = db.query(Item).filter(Item.id == item_id, Item.owner_id == user.id).first()
    if item is None:
        raise HTTPException(status_code=404)
    db.delete(item)
    db.commit()


@router.post("/{item_id}/share")
def share_item(item_id: int, db: DbSession) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404)
    item.shared = True
    db.commit()
    return item
