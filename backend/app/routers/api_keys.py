from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.api_key import ApiKey as ApiKeyModel
from app.models.user import User as UserModel
from app.routers.auth import get_current_user
from app.schemas.api_key import ApiKey, ApiKeyCreate, ApiKeyCreated
from app.services.api_keys import DISPLAY_LENGTH, generate_key, hash_key

# These endpoints need a login session: an API key can't create or revoke keys.
router = APIRouter(prefix="/api/api-keys", tags=["api-keys"])


@router.get("", response_model=list[ApiKey])
def list_api_keys(
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user)
):
    return db.query(ApiKeyModel).filter(
        ApiKeyModel.user_id == current_user.id
    ).order_by(ApiKeyModel.id.desc()).all()


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
def create_api_key(
    request: ApiKeyCreate,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user)
):
    key = generate_key()
    db_key = ApiKeyModel(
        user_id=current_user.id,
        name=request.name,
        key_hash=hash_key(key),
        prefix=key[:DISPLAY_LENGTH],
    )
    db.add(db_key)
    db.commit()
    db.refresh(db_key)
    return ApiKeyCreated(
        id=db_key.id,
        name=db_key.name,
        prefix=db_key.prefix,
        created_at=db_key.created_at,
        last_used_at=db_key.last_used_at,
        key=key,
    )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: int,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user)
):
    db_key = db.query(ApiKeyModel).filter(
        ApiKeyModel.id == key_id,
        ApiKeyModel.user_id == current_user.id,
    ).first()
    if not db_key:
        raise HTTPException(status_code=404, detail="API key not found")

    db.delete(db_key)
    db.commit()
    return None
