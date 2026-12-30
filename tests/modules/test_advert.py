import datetime as dt
import uuid
from pathlib import Path

import pytest_asyncio
from fastapi.testclient import TestClient

from app.core.associations import models_associations
from app.core.feed import cruds_feed
from app.core.feed.types_feed import NewsStatus
from app.core.groups import models_groups
from app.core.groups.groups_type import GroupType
from app.core.users import models_users
from app.modules.advert import models_advert
from app.modules.advert.endpoints_advert import AdvertPermissions
from tests.commons import (
    add_object_to_db,
    create_api_access_token,
    create_groups_with_permissions,
    create_user_with_groups,
    get_TestingSessionLocal,
)

admin_group: models_groups.CoreGroup
advertiser_group: models_groups.CoreGroup

advert: models_advert.Advert
association: models_associations.CoreAssociation
user_admin: models_users.CoreUser
user_advertiser: models_users.CoreUser
user_simple: models_users.CoreUser

token_admin: str = ""
token_advertiser: str = ""
token_simple: str = ""


@pytest_asyncio.fixture(scope="module", autouse=True)
async def init_objects() -> None:
    global admin_group, advertiser_group
    admin_group = await create_groups_with_permissions(
        [AdvertPermissions.manage_advertisers],
        "advert_admin",
    )
    advertiser_group = await create_groups_with_permissions(
        [],
        "CAA advertiser",
    )

    global user_admin
    user_admin = await create_user_with_groups([admin_group.id])

    global token_admin
    token_admin = create_api_access_token(user_admin)

    global association
    association = models_associations.CoreAssociation(
        id=uuid.uuid4(),
        name="AMAP",
        group_id=advertiser_group.id,
    )
    await add_object_to_db(association)

    user_advertiser = await create_user_with_groups(
        [advertiser_group.id],
    )

    global token_advertiser
    token_advertiser = create_api_access_token(user_advertiser)

    global user_simple
    user_simple = await create_user_with_groups(
        [],
    )

    global token_simple
    token_simple = create_api_access_token(user_simple)

    global advert
    advert = models_advert.Advert(
        id=uuid.uuid4(),
        advertiser_id=association.id,
        title="Advert",
        content="Example of advert",
        date=dt.datetime.now(tz=dt.UTC),
        post_to_feed=False,
        notification=True,
    )

    await add_object_to_db(advert)


def test_get_adverts(client: TestClient) -> None:
    response = client.get(
        "/advert/adverts",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0


def test_get_advert_by_id(client: TestClient) -> None:
    response = client.get(
        f"/advert/adverts/{advert.id}",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 200


def test_get_advert_filtering_by_advertisers(client: TestClient) -> None:
    response = client.get(
        f"/advert/adverts?advertisers={association.id}",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0


def test_create_advert(client: TestClient) -> None:
    response = client.post(
        "/advert/adverts",
        json={
            "title": "Advert2",
            "content": "2nd example of advert",
            "advertiser_id": str(association.id),
            "post_to_feed": True,
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_advertiser}"},
    )
    assert response.status_code == 201


def test_edit_advert(client: TestClient) -> None:
    response = client.patch(
        f"/advert/adverts/{advert.id}",
        json={"content": "Advert Content Edited"},
        headers={"Authorization": f"Bearer {token_advertiser}"},
    )
    assert response.status_code == 204


async def test_delete_advert(client: TestClient) -> None:
    advert = models_advert.Advert(
        id=uuid.uuid4(),
        advertiser_id=association.id,
        title="Advert",
        content="Example of advert",
        date=dt.datetime.now(tz=dt.UTC),
        post_to_feed=False,
        notification=True,
    )

    await add_object_to_db(advert)

    response = client.delete(
        f"/advert/adverts/{advert.id}",
        headers={"Authorization": f"Bearer {token_advertiser}"},
    )
    assert response.status_code == 204


async def test_admin_can_only_delete_the_adverts_of_other_associations(
    client: TestClient,
) -> None:
    token = create_api_access_token(await create_user_with_groups([GroupType.admin]))
    advert_id = create_advert_with_news(client)

    response = client.patch(
        f"/advert/adverts/{advert_id}",
        json={"content": "Edited by an admin"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403

    with Path("assets/images/default_advert.png").open("rb") as image:
        response = client.post(
            f"/advert/adverts/{advert_id}/picture",
            files={"image": ("advert.png", image, "image/png")},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 403

    response = client.delete(
        f"/advert/adverts/{advert_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 204


def test_delete_advert_as_non_member(client: TestClient) -> None:
    # Managing the advertisers does not give the right to delete their adverts
    for token in (token_simple, token_admin):
        response = client.delete(
            f"/advert/adverts/{advert.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403


def create_advert_with_news(client: TestClient) -> str:
    response = client.post(
        "/advert/adverts",
        json={
            "title": "Advert with a news",
            "content": "Example of advert",
            "advertiser_id": str(association.id),
            "post_to_feed": True,
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_advertiser}"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


async def get_adverts_with_news() -> set[str]:
    async with get_TestingSessionLocal()() as db:
        return {
            str(news.news_related_module_object_id)
            for news in await cruds_feed.get_news(
                status=list(NewsStatus),
                limit=1000,
                db=db,
            )
            if news.news_related_module_root == "advert"
        }


async def test_delete_advert_removes_its_news(client: TestClient) -> None:
    deleted_advert_id = create_advert_with_news(client)
    other_advert_id = create_advert_with_news(client)
    assert {deleted_advert_id, other_advert_id} <= await get_adverts_with_news()

    response = client.delete(
        f"/advert/adverts/{deleted_advert_id}",
        headers={"Authorization": f"Bearer {token_advertiser}"},
    )

    assert response.status_code == 204
    adverts_with_news = await get_adverts_with_news()
    assert deleted_advert_id not in adverts_with_news
    assert other_advert_id in adverts_with_news


def test_create_picture(client: TestClient) -> None:
    with Path("assets/images/default_advert.png").open("rb") as image:
        response = client.post(
            f"/advert/adverts/{advert.id}/picture",
            files={"image": ("advert.png", image, "image/png")},
            headers={"Authorization": f"Bearer {token_advertiser}"},
        )

    assert response.status_code == 204


def test_get_picture(client: TestClient) -> None:
    response = client.get(
        f"/advert/adverts/{advert.id}/picture",
        headers={"Authorization": f"Bearer {token_simple}"},
    )

    assert response.status_code == 200
