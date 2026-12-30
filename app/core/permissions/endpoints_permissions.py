"""
File defining the API itself, using fastAPI and schemas, and calling the cruds functions

Group management is part of the core of Hyperion. These endpoints allow managing membership between users and groups.
"""

import logging
from typing import TYPE_CHECKING, cast

from fastapi import APIRouter, Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import schemas_auth
from app.core.auth.dependencies_auth import is_user_token, is_user_token_super_admin
from app.core.groups import cruds_groups
from app.core.permissions import cruds_permissions, schemas_permissions
from app.core.permissions.cruds_permissions import CACHE_KEY_PREFIX
from app.core.permissions.factory_permissions import CorePermissionsFactory
from app.core.users import schemas_users
from app.core.users.dependencies_users import get_request_user
from app.dependencies import get_db, get_redis_client
from app.module import full_name_permissions_list, permissions_list
from app.types.module import CoreModule

if TYPE_CHECKING:
    from app.core.permissions.type_permissions import ModulePermissions

router = APIRouter(tags=["Permissions"])

core_module = CoreModule(
    root="permissions",
    tag="Permissions",
    router=router,
    factory=CorePermissionsFactory(),
)

hyperion_security_logger = logging.getLogger("hyperion.security")


@router.get(
    "/permissions/list",
    response_model=list[str],
    status_code=200,
)
async def read_permissions_list(
    token: schemas_auth.FunctionalTokenData = Depends(is_user_token()),
):
    """
    Return all permissions from database
    """

    return full_name_permissions_list


@router.get(
    "/permissions/",
    response_model=list[schemas_permissions.CorePermission],
    status_code=200,
)
async def read_permissions(
    db: AsyncSession = Depends(get_db),
    token: schemas_auth.FunctionalTokenData = Depends(is_user_token()),
):
    """
    Return all permissions from database
    """

    return await cruds_permissions.get_permissions(permissions_list, db)


@router.get(
    "/permissions/{permission_name}",
    response_model=schemas_permissions.CorePermission,
    status_code=200,
)
async def read_permission(
    permission_name: str,
    db: AsyncSession = Depends(get_db),
    token: schemas_auth.FunctionalTokenData = Depends(is_user_token_super_admin()),
):
    """
    Return permission with name from database
    """

    if permission_name not in permissions_list:
        raise HTTPException(
            status_code=404,
            detail="Permission not found",
        )
    permission = cast(
        "ModulePermissions",
        permission_name,
    )

    return await cruds_permissions.get_permissions_by_permission_name(
        db,
        permission,
    )


@router.post(
    "/permissions/",
    response_model=schemas_permissions.CorePermission,
    status_code=201,
)
async def create_permission(
    permission: schemas_permissions.CoreGroupPermission
    | schemas_permissions.CoreAccountTypePermission,
    db: AsyncSession = Depends(get_db),
    token: schemas_auth.FunctionalTokenData = Depends(is_user_token_super_admin()),
    user: schemas_users.CoreUser = Depends(get_request_user()),
    redis_client: Redis | None = Depends(get_redis_client),
):
    """
    Create a new permission in database
    """

    if permission.permission_name not in permissions_list:
        raise HTTPException(
            status_code=404,
            detail="Permission not found",
        )
    if isinstance(permission, schemas_permissions.CoreGroupPermission):
        if await cruds_groups.get_group_by_id(db, permission.group_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Group not found",
            )
        await cruds_permissions.create_group_permission(permission, db)
    else:
        await cruds_permissions.create_account_type_permission(permission, db)

    hyperion_security_logger.info(
        "Create_permission: Super Admin user created a new permission",
        extra={
            "admin_id": user.id,
            "admin_email": user.email,
            "permission_name": permission.permission_name,
            "group_id": getattr(permission, "group_id", None),
            "account_type": getattr(permission, "account_type", None),
        },
    )

    if redis_client is not None:
        await redis_client.delete(CACHE_KEY_PREFIX + permission.permission_name)
    return await cruds_permissions.get_permissions_by_permission_name(
        db,
        permission.permission_name,
    )


@router.delete(
    "/permissions/",
    status_code=204,
)
async def delete_permission(
    permission: schemas_permissions.CoreGroupPermission
    | schemas_permissions.CoreAccountTypePermission,
    db: AsyncSession = Depends(get_db),
    token: schemas_auth.FunctionalTokenData = Depends(is_user_token_super_admin()),
    user: schemas_users.CoreUser = Depends(get_request_user()),
    redis_client: Redis | None = Depends(get_redis_client),
):
    """
    Delete a permission from database by name
    """

    if permission.permission_name not in permissions_list:
        raise HTTPException(
            status_code=404,
            detail="Permission not found",
        )
    permission_name = cast(
        "ModulePermissions",
        permission.permission_name,
    )
    if isinstance(permission, schemas_permissions.CoreGroupPermission):
        if await cruds_groups.get_group_by_id(db, permission.group_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Group not found",
            )
        group_permission_db = await cruds_permissions.get_group_permission_by_group_id_and_permission_name(
            db,
            permission_name,
            permission.group_id,
        )
        if not group_permission_db:
            raise HTTPException(
                status_code=404,
                detail="Permission not found",
            )
        await cruds_permissions.delete_group_permission(db, permission)
    else:
        account_type_permission_db = await cruds_permissions.get_account_type_permission_by_account_type_and_permission_name(
            db,
            permission_name,
            permission.account_type,
        )
        if not account_type_permission_db:
            raise HTTPException(
                status_code=404,
                detail="Permission not found",
            )
        await cruds_permissions.delete_account_type_permission(db, permission)

    hyperion_security_logger.info(
        "Delete_permission: Super Admin user deleted a permission",
        extra={
            "admin_id": user.id,
            "admin_email": user.email,
            "permission_name": permission.permission_name,
            "group_id": getattr(permission, "group_id", None),
            "account_type": getattr(permission, "account_type", None),
        },
    )

    if redis_client is not None:
        await redis_client.delete(CACHE_KEY_PREFIX + permission.permission_name)
    return {"message": "Permission deleted successfully"}
