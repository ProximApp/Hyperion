import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture

from app.core.associations import models_associations
from app.core.feed import models_feed
from app.core.feed.permissions_feed import FeedPermissions
from app.core.feed.types_feed import NewsStatus
from app.core.groups import models_groups
from app.core.mypayment import models_mypayment
from app.core.mypayment.types_mypayment import WalletType
from app.core.tickets import models_tickets
from app.core.users import models_users
from app.modules.calendar import models_calendar
from app.modules.calendar.endpoints_calendar import CalendarPermissions
from app.modules.calendar.types_calendar import Decision
from tests.commons import (
    add_object_to_db,
    create_api_access_token,
    create_groups_with_permissions,
    create_user_with_groups,
    get_TestingSessionLocal,
)

admin_group: models_groups.CoreGroup
group_amap: models_groups.CoreGroup
group_bde: models_groups.CoreGroup

calendar_event: models_calendar.Event
calendar_event_to_delete: models_calendar.Event
confirmed_calendar_event: models_calendar.Event

association: models_associations.CoreAssociation

calendar_user_admin: models_users.CoreUser
calendar_user_simple: models_users.CoreUser
token_bde: str
token_admin: str
token_simple: str
token_amap: str

simple_user_ical_secret = "simple_user_ical_secret"


ticket_event: models_tickets.TicketEvent


@pytest_asyncio.fixture(scope="module", autouse=True)
async def init_objects() -> None:
    global admin_group, group_amap
    admin_group = await create_groups_with_permissions(
        [
            CalendarPermissions.manage_events,
            CalendarPermissions.create_ical,
            FeedPermissions.manage_feed,
        ],
        "calendar_manager",
    )
    group_amap = await create_groups_with_permissions(
        [],
        "group_amap",
    )
    group_bde = await create_groups_with_permissions(
        [],
        "group_bde",
    )
    global calendar_user_admin
    calendar_user_admin = await create_user_with_groups(
        [admin_group.id],
    )

    global token_admin
    token_admin = create_api_access_token(calendar_user_admin)

    global calendar_user_simple
    calendar_user_simple = await create_user_with_groups([])
    global token_simple
    token_simple = create_api_access_token(calendar_user_simple)

    calendar_user_amap = await create_user_with_groups([group_amap.id])
    global token_amap
    token_amap = create_api_access_token(calendar_user_amap)

    calendar_user_bde = await create_user_with_groups([group_bde.id])
    global token_bde
    token_bde = create_api_access_token(calendar_user_bde)

    global association
    association = models_associations.CoreAssociation(
        id=uuid.uuid4(),
        name="Eclair",
        group_id=group_amap.id,
    )
    await add_object_to_db(association)

    global calendar_event
    calendar_event = models_calendar.Event(
        id=uuid.uuid4(),
        name="Dojo",
        association_id=association.id,
        applicant_id=calendar_user_bde.id,
        start=dt.datetime.fromisoformat("2022-09-22T20:00:00Z"),
        end=dt.datetime.fromisoformat("2022-09-22T23:00:00Z"),
        all_day=False,
        location="Skylab",
        description="Apprendre à coder !",
        decision=Decision.pending,
        recurrence_rule=None,
        ticket_url_opening=dt.datetime.now(dt.UTC) + dt.timedelta(days=6),
        ticket_url="url",
        notification=False,
        ticket_event_id=None,
    )
    await add_object_to_db(calendar_event)

    global confirmed_calendar_event
    confirmed_calendar_event = models_calendar.Event(
        id=uuid.uuid4(),
        name="Dojo",
        association_id=association.id,
        applicant_id=calendar_user_bde.id,
        start=dt.datetime.fromisoformat("2022-09-22T20:00:00Z"),
        end=dt.datetime.fromisoformat("2022-09-22T23:00:00Z"),
        all_day=False,
        location="Skylab",
        description="Apprendre à coder !",
        decision=Decision.approved,
        recurrence_rule=None,
        ticket_url_opening=dt.datetime.now(dt.UTC) - dt.timedelta(days=6),
        ticket_url="url",
        notification=False,
        ticket_event_id=None,
    )
    await add_object_to_db(confirmed_calendar_event)

    global calendar_event_to_delete
    calendar_event_to_delete = models_calendar.Event(
        id=uuid.uuid4(),
        name="Dojo",
        association_id=association.id,
        applicant_id=calendar_user_simple.id,
        start=dt.datetime.fromisoformat("2022-09-22T20:00:00Z"),
        end=dt.datetime.fromisoformat("2022-09-22T23:00:00Z"),
        all_day=False,
        location="Skylab",
        description="Apprendre à coder !",
        decision=Decision.pending,
        recurrence_rule=None,
        ticket_url_opening=None,
        ticket_url=None,
        notification=False,
        ticket_event_id=None,
    )
    await add_object_to_db(calendar_event_to_delete)

    secret = models_calendar.IcalSecret(
        user_id=calendar_user_simple.id,
        secret=simple_user_ical_secret,
    )
    await add_object_to_db(secret)

    # Ticket event linked to feed
    core_association = models_associations.CoreAssociation(
        id=uuid.uuid4(),
        name="Association",
        group_id=admin_group.id,
    )
    await add_object_to_db(core_association)
    structure = models_mypayment.Structure(
        id=uuid.uuid4(),
        name="Test Structure",
        creation=dt.datetime.now(dt.UTC),
        association_membership_id=None,
        manager_user_id=calendar_user_admin.id,
        short_id="ABC",
        siege_address_street="123 Test Street",
        siege_address_city="Test City",
        siege_address_zipcode="12345",
        siege_address_country="Test Country",
        siret="12345678901234",
        iban="FR76 1234 5678 9012 3456 7890 123",
        bic="AZERTYUIOP",
    )
    await add_object_to_db(structure)
    store_wallet = models_mypayment.Wallet(
        id=uuid.uuid4(),
        type=WalletType.STORE,
        balance=5000,  # 50€
    )
    await add_object_to_db(store_wallet)

    mypayment_store: models_mypayment.Store = models_mypayment.Store(
        id=uuid.uuid4(),
        name="Test Store",
        structure_id=structure.id,
        wallet_id=store_wallet.id,
        creation=dt.datetime.now(dt.UTC),
        association_id=core_association.id,
    )
    await add_object_to_db(mypayment_store)

    global ticket_event
    ticket_event = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        name="Ticket Event",
        open_datetime=dt.datetime.now(dt.UTC),
        close_datetime=dt.datetime.now(dt.UTC) + dt.timedelta(days=1),
        quota=100,
        disabled=False,
        store_id=mypayment_store.id,
        sessions=[],
        categories=[],
        questions=[],
    )
    await add_object_to_db(ticket_event)


def test_get_all_events(client: TestClient) -> None:
    response = client.get(
        "/calendar/events/",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3


def test_get_confirmed_events(client: TestClient) -> None:
    response = client.get(
        "/calendar/events/confirmed",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1


def test_get_association_events_member_of_association(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/associations/{association.id}",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3


def test_get_association_events_not_member_of_association(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/associations/{association.id}",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 403


def test_get_event_by_id(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/{calendar_event.id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 200


def test_get_event_by_id_pending_but_not_member_of_association(
    client: TestClient,
) -> None:
    response = client.get(
        f"/calendar/events/{calendar_event.id}",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 403


def test_get_nonexistent_event(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 404, response.text


def test_get_ticket_url_before(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/{calendar_event.id}/ticket-url",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 400, response.text


def test_get_ticket_url_after(client: TestClient) -> None:
    response = client.get(
        f"/calendar/events/{confirmed_calendar_event.id}/ticket-url",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["ticket_url"] == "url"


def test_create_picture(client: TestClient) -> None:
    with Path("assets/images/default_advert.png").open("rb") as image:
        response = client.post(
            f"/calendar/events/{calendar_event.id}/image",
            files={"image": ("advert.png", image, "image/png")},
            headers={"Authorization": f"Bearer {token_amap}"},
        )

    assert response.status_code == 204


def test_add_event(client: TestClient) -> None:
    response = client.post(
        "/calendar/events/",
        json={
            "name": "Dojo",
            "association_id": str(association.id),
            "start": "2019-08-24T14:15:22Z",
            "end": "2019-08-24T14:15:22Z",
            "all_day": False,
            "location": "Skylab",
            "description": "Apprendre à coder !",
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 201


def test_add_event_with_missing_ticket_field(client: TestClient) -> None:
    response = client.post(
        "/calendar/events/",
        json={
            "name": "Dojo",
            "association_id": str(association.id),
            "start": "2019-08-24T14:15:22Z",
            "end": "2019-08-24T14:15:22Z",
            "all_day": False,
            "location": "Skylab",
            "description": "Apprendre à coder !",
            "ticket_url_opening": "2019-08-24T14:15:22Z",
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 422

    response = client.post(
        "/calendar/events/",
        json={
            "name": "Dojo",
            "association_id": str(association.id),
            "start": "2019-08-24T14:15:22Z",
            "end": "2019-08-24T14:15:22Z",
            "all_day": False,
            "location": "Skylab",
            "description": "Apprendre à coder !",
            "ticket_url": "https://example.com/ticket",
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 422


def event_payload(**fields: Any) -> dict[str, Any]:
    return {
        "name": "Dojo",
        "association_id": str(association.id),
        "start": "2030-08-24T14:00:00Z",
        "end": "2030-08-24T16:00:00Z",
        "all_day": False,
        "location": "Skylab",
        "description": "Apprendre à coder !",
        "notification": False,
        **fields,
    }


async def add_calendar_event(
    start: str = "2030-08-24T14:00:00+00:00",
    end: str = "2030-08-24T16:00:00+00:00",
    ticket_url: str | None = "https://example.com/ticket",
    ticket_event_id: uuid.UUID | None = None,
) -> models_calendar.Event:
    event = models_calendar.Event(
        id=uuid.uuid4(),
        name="Dojo",
        association_id=association.id,
        applicant_id=calendar_user_simple.id,
        start=dt.datetime.fromisoformat(start),
        end=dt.datetime.fromisoformat(end),
        all_day=False,
        location="Skylab",
        description="Apprendre à coder !",
        decision=Decision.pending,
        recurrence_rule=None,
        ticket_url=ticket_url,
        ticket_url_opening=dt.datetime(2030, 8, 1, tzinfo=dt.UTC),
        notification=False,
        ticket_event_id=ticket_event_id,
    )
    await add_object_to_db(event)
    return event


async def get_calendar_event(event_id: uuid.UUID) -> models_calendar.Event:
    async with get_TestingSessionLocal()() as db:
        event = await db.get(models_calendar.Event, event_id)
        assert event is not None
        return event


INVALID_FIELDS: list[dict[str, Any]] = [
    {"name": ""},
    {"name": "  "},
    {"start": "2030-08-24T14:00:00"},
    {"end": "2030-08-24T16:00:00"},
]

INVALID_LINKS: list[dict[str, Any]] = [
    {"ticket_url": url, "ticket_url_opening": "2030-08-01T00:00:00Z"}
    for url in ("example.com/ticket", "javascript:alert(1)", "https://", "ticket")
]


@pytest.mark.parametrize(
    "fields",
    [*INVALID_FIELDS, *INVALID_LINKS, {"end": "2030-08-24T13:00:00Z"}],
)
def test_add_event_with_invalid_fields(
    fields: dict[str, Any],
    client: TestClient,
) -> None:
    response = client.post(
        "/calendar/events/",
        json=event_payload(**fields),
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 422


def test_add_event_with_empty_ticket_url(client: TestClient) -> None:
    """The application sends an empty text when there is no link"""
    response = client.post(
        "/calendar/events/",
        json=event_payload(ticket_url=""),
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 201
    assert response.json()["ticket_url"] is None


@pytest.mark.parametrize("fields", [*INVALID_FIELDS, {"name": None}, {"end": None}])
def test_edit_event_with_invalid_fields(
    fields: dict[str, Any],
    client: TestClient,
) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json=fields,
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "fields",
    [{"start": "2030-08-24T17:00:00Z"}, {"end": "2030-08-24T13:00:00Z"}],
)
async def test_edit_event_with_reversed_dates(
    fields: dict[str, Any],
    client: TestClient,
) -> None:
    event = await add_calendar_event()

    response = client.patch(
        f"/calendar/events/{event.id}",
        json=fields,
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "The end date must not be before the start date"


async def test_edit_event_which_already_has_reversed_dates(client: TestClient) -> None:
    event = await add_calendar_event(end="2030-08-24T13:00:00+00:00")

    response = client.patch(
        f"/calendar/events/{event.id}",
        json={
            "name": "Coding night",
            "start": "2030-08-24T14:00:00Z",
            "end": "2030-08-24T13:00:00Z",
        },
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 204
    assert (await get_calendar_event(event.id)).name == "Coding night"


@pytest.mark.parametrize("fields", INVALID_LINKS)
async def test_edit_event_with_invalid_link(
    fields: dict[str, Any],
    client: TestClient,
) -> None:
    event = await add_calendar_event()

    response = client.patch(
        f"/calendar/events/{event.id}",
        json=fields,
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 400
    assert "it must start with http or https" in response.json()["detail"]


async def test_edit_event_which_already_has_an_invalid_link(client: TestClient) -> None:
    event = await add_calendar_event(ticket_url="example.com/ticket")

    response = client.patch(
        f"/calendar/events/{event.id}",
        json={
            "name": "Coding night",
            "ticket_url": "example.com/ticket",
            "ticket_url_opening": "2030-08-01T00:00:00Z",
        },
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 204
    assert (await get_calendar_event(event.id)).name == "Coding night"


async def test_edit_event_removes_the_ticket_event(client: TestClient) -> None:
    event = await add_calendar_event(ticket_url=None, ticket_event_id=ticket_event.id)

    response = client.patch(
        f"/calendar/events/{event.id}",
        json={"ticket_url": None, "ticket_event_id": None},
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 204
    edited_event = await get_calendar_event(event.id)
    assert edited_event.ticket_event_id is None
    assert edited_event.ticket_url_opening is None


async def test_edit_event_removes_the_ticket_url(client: TestClient) -> None:
    event = await add_calendar_event()

    response = client.patch(
        f"/calendar/events/{event.id}",
        json={"ticket_url": ""},
        headers={"Authorization": f"Bearer {token_admin}"},
    )

    assert response.status_code == 204
    edited_event = await get_calendar_event(event.id)
    assert edited_event.ticket_url is None
    assert edited_event.ticket_url_opening is None


def test_add_event_non_member_of_association(client: TestClient) -> None:
    response = client.post(
        "/calendar/events/",
        json={
            "name": "Dojo",
            "association_id": str(association.id),
            "start": "2019-08-24T14:15:22Z",
            "end": "2019-08-24T14:15:22Z",
            "all_day": False,
            "location": "Skylab",
            "description": "Apprendre à coder !",
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 403


def test_add_event_non_existing_association(client: TestClient) -> None:
    response = client.post(
        "/calendar/events/",
        json={
            "name": "Dojo",
            "association_id": str(uuid.uuid4()),
            "start": "2019-08-24T14:15:22Z",
            "end": "2019-08-24T14:15:22Z",
            "all_day": False,
            "location": "Skylab",
            "description": "Apprendre à coder !",
            "notification": False,
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 404


def test_edit_event_non_existing_id(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{uuid.uuid4()}",
        json={"description": "Apprendre à programmer"},
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_edit_event(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={"description": "Apprendre à programmer"},
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204


def test_edit_event_with_ticket_event_id_and_ticket_url(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={
            "ticket_url": "https://example.com/ticket",
            "ticket_event_id": str(uuid.uuid4()),
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "ticket_url and ticket_url_opening should not be provided when ticket_event_id is provided"
    )


def test_edit_event_with_non_existing_ticket_event_id(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={
            "ticket_event_id": str(uuid.uuid4()),
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket event not found"


def test_edit_event_between_ticket_event_id_and_ticket_url(client: TestClient) -> None:

    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={
            "ticket_event_id": str(ticket_event.id),
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204

    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={
            "ticket_url": "https://example.com/ticket",
            "ticket_url_opening": "2019-08-24T14:15:22Z",
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204

    response = client.patch(
        f"/calendar/events/{calendar_event.id}",
        json={
            "ticket_event_id": str(ticket_event.id),
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204


def test_edit_event_with_missing_ticket_field(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event_to_delete.id}",
        json={
            "ticket_url_opening": "2019-08-24T14:15:22Z",
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Ticket URL and opening time must be provided together"
    )

    response = client.patch(
        f"/calendar/events/{calendar_event_to_delete.id}",
        json={
            "ticket_url": "https://example.com/ticket",
        },
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Ticket URL and opening time must be provided together"
    )


def test_edit_event_not_member(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{confirmed_calendar_event.id}",
        json={"description": "Apprendre à programmer"},
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 403


def test_decline_event(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}/reply/declined",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204


def test_approve_event(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{calendar_event.id}/reply/approved",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204


def test_approve_non_existing_event(client: TestClient) -> None:
    response = client.patch(
        f"/calendar/events/{uuid.uuid4()}/reply/approved",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 404, response.text


def test_delete_event(client: TestClient) -> None:
    """Test if an admin can delete an event."""
    response = client.delete(
        f"/calendar/events/{calendar_event_to_delete.id}",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204


def test_delete_non_existing_event(client: TestClient) -> None:
    """Test if an admin can delete an event."""
    response = client.delete(
        f"/calendar/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 404


def test_delete_event_unauthorized_user(client: TestClient) -> None:
    """Test if a simple user can't delete an event."""
    response = client.delete(
        f"/calendar/events/{calendar_event.id}",
        headers={"Authorization": f"Bearer {token_simple}"},
    )
    assert response.status_code == 403


def test_get_ical_url(client: TestClient) -> None:
    """Test if a simple user can get the iCal URL for an event."""
    response = client.get(
        "/calendar/ical-url",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 200
    data = response.json()

    response2 = client.get(
        "/calendar/ical-url",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response2.status_code == 200
    data2 = response2.json()

    assert data2 == data


def test_recreate_ical(client: TestClient) -> None:
    response = client.post(
        "/calendar/ical/create",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204


def test_get_ical(client: TestClient) -> None:
    """Test if a simple user can get the iCal URL for an event."""
    response = client.get(
        f"/calendar/ical?secret={simple_user_ical_secret}",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 200


def test_get_ical_invalid_secret(client: TestClient) -> None:
    """Test if a simple user can get the iCal URL for an event."""
    response = client.get(
        "/calendar/ical?secret=invalid",
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 403


async def add_event_with_news(
    name: str,
    decision: Decision = Decision.approved,
    news_count: int = 1,
    notification: bool = False,
    recurrence_rule: str | None = None,
    ticket_event_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Create an event and its published feed news. More than one news is a duplicate."""
    event_id = uuid.uuid4()
    start = dt.datetime.fromisoformat("2022-09-22T20:00:00Z")
    end = dt.datetime.fromisoformat("2022-09-22T23:00:00Z")
    await add_object_to_db(
        models_calendar.Event(
            id=event_id,
            name=name,
            association_id=association.id,
            applicant_id=calendar_user_admin.id,
            start=start,
            end=end,
            all_day=False,
            location="Skylab",
            description=None,
            decision=decision,
            recurrence_rule=recurrence_rule,
            ticket_url_opening=None,
            ticket_url=None,
            notification=notification,
            ticket_event_id=ticket_event_id,
        ),
    )
    for _ in range(news_count):
        await add_object_to_db(
            models_feed.News(
                id=uuid.uuid4(),
                title=name,
                start=start,
                end=end,
                entity=association.name,
                location="Skylab",
                news_related_module_root="event",
                news_related_module_object_id=event_id,
                action_start=None,
                module="event",
                module_object_id=event_id,
                image_directory="event",
                image_id=event_id,
                status=NewsStatus.PUBLISHED,
            ),
        )
    return event_id


def get_event_news(client: TestClient, event_id: uuid.UUID) -> list[dict[str, Any]]:
    response = client.get(
        "/feed/admin/news",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 200
    return [
        news for news in response.json() if news["module_object_id"] == str(event_id)
    ]


def get_ical_content(client: TestClient) -> str:
    response = client.get(f"/calendar/ical?secret={simple_user_ical_secret}")
    assert response.status_code == 200
    return response.text


@pytest.mark.parametrize("news_count", [1, 2])
async def test_edit_approved_event_as_member_removes_it_from_the_feed(
    client: TestClient,
    news_count: int,
) -> None:
    event_id = await add_event_with_news("Approved", news_count=news_count)

    response = client.patch(
        f"/calendar/events/{event_id}",
        json={"name": f"Not reviewed {news_count}"},
        headers={"Authorization": f"Bearer {token_amap}"},
    )
    assert response.status_code == 204

    response = client.get(
        f"/calendar/events/{event_id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.json()["decision"] == "pending"
    assert get_event_news(client, event_id) == []
    assert str(event_id) not in get_ical_content(client)


async def test_edit_approved_event_as_manager_updates_the_feed(
    client: TestClient,
) -> None:
    event_id = await add_event_with_news("Approved")

    response = client.patch(
        f"/calendar/events/{event_id}",
        json={"name": "Edited by a manager"},
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204

    news = get_event_news(client, event_id)
    assert [(n["title"], n["status"]) for n in news] == [
        ("Edited by a manager", "published"),
    ]
    assert "Edited by a manager" in get_ical_content(client)


async def test_delete_event_removes_all_its_news(client: TestClient) -> None:
    event_id = await add_event_with_news("To delete", news_count=2)

    response = client.delete(
        f"/calendar/events/{event_id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204
    assert get_event_news(client, event_id) == []


async def test_decline_approved_event_removes_it_from_the_feed(
    client: TestClient,
) -> None:
    event_id = await add_event_with_news("To decline", news_count=2)
    response = client.post(
        "/calendar/ical/create",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204
    assert str(event_id) in get_ical_content(client)

    response = client.patch(
        f"/calendar/events/{event_id}/reply/declined",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204

    assert get_event_news(client, event_id) == []
    assert str(event_id) not in get_ical_content(client)


async def test_approve_event_again_does_not_duplicate_its_news(
    client: TestClient,
    mocker: MockerFixture,
) -> None:
    send_notification = mocker.patch(
        "app.utils.communication.notifications.NotificationTool.send_notification_to_topic",
    )
    event_id = await add_event_with_news(
        "To approve",
        decision=Decision.pending,
        news_count=0,
        notification=True,
    )

    for _ in range(2):
        response = client.patch(
            f"/calendar/events/{event_id}/reply/approved",
            headers={"Authorization": f"Bearer {token_admin}"},
        )
        assert response.status_code == 204

        news = get_event_news(client, event_id)
        assert [(n["title"], n["status"]) for n in news] == [
            ("To approve", "published"),
        ]
        # Members are only notified the first time
        send_notification.assert_awaited_once()


async def test_invalid_recurrence_rule_does_not_block_the_other_events(
    client: TestClient,
) -> None:
    invalid_event_id = await add_event_with_news(
        "Invalid rule",
        recurrence_rule="FREQ=FOO",
    )
    event_id = await add_event_with_news("Valid")

    response = client.patch(
        f"/calendar/events/{event_id}",
        json={"name": "Valid and edited"},
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204
    content = get_ical_content(client)
    assert "Valid and edited" in content
    assert str(invalid_event_id) in content

    response = client.delete(
        f"/calendar/events/{invalid_event_id}",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert response.status_code == 204
