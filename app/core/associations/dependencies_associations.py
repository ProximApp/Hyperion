from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.associations import cruds_associations, models_associations
from app.core.auth.dependencies_auth import is_user_token
from app.core.auth.schemas_auth import FunctionalTokenData
from app.dependencies import get_db


async def is_user_in_association(
    association_id: UUID,
    token: FunctionalTokenData = Depends(is_user_token()),
    db: AsyncSession = Depends(get_db),
) -> FunctionalTokenData:
    """
    Check if a user is a member of a specific association.

    The endpoint path must contains `association_id`
    """

    association = await cruds_associations.get_association_by_id(
        association_id=association_id,
        db=db,
    )
    if association is None or not is_user_member_of_an_association(
        token=token,
        association=association,
    ):
        raise HTTPException(
            status_code=403,
            detail="User is not a member of the association",
        )

    return token


def is_user_member_of_an_association(
    token: FunctionalTokenData,
    association: models_associations.CoreAssociation,
) -> bool:
    """
    Check if the user is a member of the association
    """

    return token.is_from_any_group([association.group_id])


async def is_user_member_of_an_association_id(
    token: FunctionalTokenData,
    association_id: UUID,
    db: AsyncSession,
) -> bool:
    """
    Check if the user is a member of the association
    """

    association = await cruds_associations.get_association_by_id(
        db=db,
        association_id=association_id,
    )
    if association is None:
        return False
    return is_user_member_of_an_association(token=token, association=association)
