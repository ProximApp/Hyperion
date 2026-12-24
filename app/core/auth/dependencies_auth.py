from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, HTTPException
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import (
    AsyncSession,
)

from app.core.auth import schemas_auth
from app.core.groups.groups_type import AccountType, GroupType
from app.core.permissions.type_permissions import ModulePermissions
from app.core.utils import security
from app.core.utils.config import Settings
from app.dependencies import get_db, get_redis_client, get_request_id, get_settings
from app.types.exceptions import TokenClassMismatchError
from app.types.scopes_type import ScopeType
from app.utils.auth import auth_utils


def get_token_data(
    settings: Settings = Depends(get_settings),
    token: str = Depends(security.oauth2_scheme),
    request_id: str = Depends(get_request_id),
    redis_client: Redis | None = Depends(get_redis_client),
) -> schemas_auth.FunctionalTokenData:
    """
    Dependency that returns the token payload data
    """
    token_data = auth_utils.get_token_data(
        settings=settings,
        token=token,
        request_id=request_id,
    )
    return schemas_auth.FunctionalTokenData(
        sub=token_data.sub,
        iss=token_data.iss,
        aud=token_data.aud,
        cid=token_data.cid,
        iat=token_data.iat,
        nonce=token_data.nonce,
        scopes=token_data.scopes,
        account_type=token_data.account_type,
        group_ids=token_data.group_ids,
        super_admin=token_data.super_admin,
        school_id=token_data.school_id,
        settings=settings,
        redis_client=redis_client,
    )


def get_token_with_scopes(
    scopes: list[list[ScopeType]],
) -> Callable[
    [schemas_auth.FunctionalTokenData],
    schemas_auth.FunctionalTokenData,
]:
    """
    Generate a dependency which will:
     * check the request header contain a valid JWT token
     * make sure the token contain the given scopes
     * return the token data

    This endpoint allows to require scopes other than the API scope. This should only be used by the auth endpoints.
    To restrict an endpoint from the API, use `is_user_in`.
    """

    def get_current_token_data(
        token_data: schemas_auth.FunctionalTokenData = Depends(get_token_data),
    ) -> schemas_auth.FunctionalTokenData:
        """
        Dependency that makes sure the token is valid, contains the expected scopes and returns the corresponding user_id.
        The expected scopes are passed as list of list of scopes, each list of scopes is an "AND" condition, and the list of list of scopes is an "OR" condition.
        """

        token = auth_utils.get_token_with_scopes(
            scopes=scopes,
            token_data=token_data,
        )
        if not isinstance(token, schemas_auth.FunctionalTokenData):
            raise TokenClassMismatchError(
                type(token).__name__,
                schemas_auth.FunctionalTokenData.__name__,
            )
        return token

    return get_current_token_data


def is_user_token(
    *,
    excluded_groups: list[GroupType | str] | None = None,
    included_groups: list[GroupType | str] | None = None,
    excluded_account_types: list[AccountType] | None = None,
    included_account_types: list[AccountType] | None = None,
    exclude_external: bool = False,
    super_admin_only: bool = False,
) -> Callable[[schemas_auth.FunctionalTokenData], schemas_auth.FunctionalTokenData]:
    """
    A dependency that will:
        * check if the request header contains a valid API JWT token (a token that can be used to call endpoints from the API)
        * filter the user based on the provided groups and account types
    """

    excluded_groups = excluded_groups or []
    excluded_account_types = excluded_account_types or []
    included_account_types = included_account_types or list(AccountType)

    def filter_token(
        token: schemas_auth.FunctionalTokenData = Depends(
            get_token_with_scopes([[ScopeType.API]]),
        ),
    ) -> schemas_auth.FunctionalTokenData:
        if super_admin_only and not token.super_admin:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized",
            )
        if GroupType.admin in token.group_ids or token.super_admin:
            return token
        if token.account_type in excluded_account_types:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized, user account type is not allowed",
            )
        if exclude_external and token.account_type == AccountType.external:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized, user is an external user",
            )
        if token.is_from_any_group(excluded_groups):
            raise HTTPException(
                status_code=403,
                detail=f"Unauthorized, user is a member of any of the groups {excluded_groups}",
            )
        if included_groups is not None and not token.is_from_any_group(included_groups):
            raise HTTPException(
                status_code=403,
                detail="Unauthorized, user is not a member of an allowed group",
            )
        if token.account_type not in included_account_types:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized, user account type is not allowed",
            )
        return token

    return filter_token


def is_user_token_admin() -> Callable[
    [schemas_auth.FunctionalTokenData],
    schemas_auth.FunctionalTokenData,
]:
    """
    Generate a dependency which will:
        * check if the request header contains a valid API JWT token (a token that can be used to call endpoints from the API)
        * make sure the user making the request exists and is a member of the group with the given id
        * make sure the user is not an external user if `exclude_external` is True
        * return the corresponding user `models_users.CoreUser` object
    """

    def is_user_token_admin(
        token: schemas_auth.FunctionalTokenData = Depends(
            is_user_token(included_groups=[GroupType.admin]),
        ),
    ) -> schemas_auth.FunctionalTokenData:
        """
        A dependency that checks that user is a member of the group with the given id then returns the corresponding user.
        """

        return token

    return is_user_token_admin


def is_user_token_super_admin() -> Callable[
    [schemas_auth.FunctionalTokenData],
    schemas_auth.FunctionalTokenData,
]:
    """
    Generate a dependency which will:
        * check if the request header contains a valid API JWT token (a token that can be used to call endpoints from the API)
        * make sure the user making the request exists and is a super admin
        * return the corresponding user `models_users.CoreUser` object
    """

    def _is_super_admin_token(
        token: schemas_auth.FunctionalTokenData = Depends(
            is_user_token(super_admin_only=True),
        ),
    ) -> schemas_auth.FunctionalTokenData:
        return token

    return _is_super_admin_token


def is_user_token_allowed_to(
    permissions_name: list[ModulePermissions],
) -> Callable[
    [schemas_auth.FunctionalTokenData, AsyncSession],
    Coroutine[Any, Any, schemas_auth.FunctionalTokenData],
]:

    async def _is_user_token_allowed_to(
        token: schemas_auth.FunctionalTokenData = Depends(
            get_token_with_scopes([[ScopeType.API]]),
        ),
        db: AsyncSession = Depends(get_db),
    ) -> schemas_auth.FunctionalTokenData:
        if not any(
            [
                await token.check_permission(permission_name, db)
                for permission_name in permissions_name
            ],
        ):
            raise HTTPException(
                status_code=403,
                detail="Unauthorized, user does not have the required permission",
            )

        return token

    return _is_user_token_allowed_to
