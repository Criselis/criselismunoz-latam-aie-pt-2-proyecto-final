"""
Profiles router: management of user profiles (name, phone, address).
All routes under /profiles.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user
from app.cache import INVENTORY_PREFIX, cache
from app.crud import profiles as crud_profiles
from app.schemas import ProfileOut, ProfileUpdate

router = APIRouter(prefix="/profiles", tags=["profiles"])


def _to_profile_out(profile: dict) -> ProfileOut:
    return ProfileOut(
        name=profile.get("name"),
        phone=profile.get("phone"),
        address=profile.get("address"),
        updated_at=profile["updated_at"],
    )


@router.get("/me", response_model=ProfileOut)
async def get_my_profile(current_user: dict = Depends(get_current_user)):
    """Get the profile of the currently authenticated user."""
    profile = crud_profiles.get_profile_by_user_id(current_user["id"])
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil no encontrado",
        )
    return _to_profile_out(profile)


@router.put("/me", response_model=ProfileOut)
async def update_my_profile(
    body: ProfileUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Update the profile of the currently authenticated user."""
    updated = crud_profiles.update_profile(current_user["id"], body)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Perfil no encontrado",
        )
    if body.name is not None:
        cache.invalidate(INVENTORY_PREFIX)  # order rows show the author's name
    return _to_profile_out(updated)