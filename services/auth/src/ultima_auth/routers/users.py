from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import SecretStr

from ultima_auth.dependencies import (
    CurrentAdminDep,
    CurrentUserDep,
    UserServiceDep,
    get_current_admin,
)
from ultima_auth.models import Role, User
from ultima_auth.schemas.error import ErrorResponse
from ultima_auth.schemas.user import (
    ProfileUpdate,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)
from ultima_auth.services.user import UserChanges

router = APIRouter(
    prefix="/users",
    tags=["users"],
    responses={status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}},
)


# Маршруты /me объявлены раньше /{user_id}, иначе "me" попадёт в user_id.
@router.get("/me", response_model=UserResponse)
async def get_own_profile(user: CurrentUserDep) -> User:
    return user


@router.patch("/me", response_model=UserResponse)
async def update_own_profile(
    payload: ProfileUpdate, user: CurrentUserDep, service: UserServiceDep
) -> User:
    return await service.update_own_profile(
        user,
        current_password=payload.current_password.get_secret_value(),
        email=payload.email,
        new_password=_reveal(payload.new_password),
    )


@router.get("", dependencies=[Depends(get_current_admin)])
async def list_users(
    service: UserServiceDep,
    role: Role | None = None,
    is_active: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> UserListResponse:
    users, total = await service.list_recent(
        role=role, is_active=is_active, limit=limit, offset=offset
    )
    return UserListResponse(
        items=[UserResponse.model_validate(user) for user in users], total=total
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    dependencies=[Depends(get_current_admin)],
)
async def create_user(payload: UserCreate, service: UserServiceDep) -> User:
    return await service.create(
        payload.email, payload.password.get_secret_value(), payload.role
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(get_current_admin)],
)
async def get_user(user_id: UUID, service: UserServiceDep) -> User:
    return await service.get(user_id)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID, payload: UserUpdate, admin: CurrentAdminDep, service: UserServiceDep
) -> User:
    changes = UserChanges(
        email=payload.email,
        password=_reveal(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    return await service.update_as_admin(admin, user_id, changes)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    user_id: UUID, admin: CurrentAdminDep, service: UserServiceDep
) -> None:
    """Отключить пользователя. Запись остаётся, включить можно через PATCH."""
    await service.deactivate(admin, user_id)


def _reveal(password: SecretStr | None) -> str | None:
    return password.get_secret_value() if password is not None else None
