import csv
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture, MockType
from sqlalchemy.ext.asyncio import AsyncSession

from app import dependencies
from app.core.associations.models_associations import CoreAssociation
from app.core.feed import models_feed, types_feed
from app.core.groups.groups_type import GroupType
from app.core.memberships import models_memberships
from app.core.mypayment import models_mypayment
from app.core.mypayment.types_mypayment import WalletType
from app.core.tickets import (
    cruds_tickets,
    models_tickets,
    schemas_tickets,
    utils_tickets,
)
from app.core.tickets.endpoints_tickets import TicketsPermissions
from app.core.tickets.types_tickets import AnswerType
from app.core.users import models_users
from app.modules.calendar import models_calendar
from app.modules.calendar.types_calendar import Decision
from app.types.exceptions import HelloAssoUnavailableError
from tests.commons import (
    add_object_to_db,
    create_api_access_token,
    create_groups_with_permissions,
    create_user_with_groups,
    get_TestingSessionLocal,
)

user: models_users.CoreUser
user_token: str

membership: models_memberships.CoreAssociationMembership
structure_manager_user: models_users.CoreUser
structure: models_mypayment.Structure
wallet: models_mypayment.Wallet
core_association: CoreAssociation
store: models_mypayment.Store

seller_can_manage_event_user: models_users.CoreUser
seller_can_manage_event_user_token: str


global_event: models_tickets.TicketEvent
event_session: models_tickets.EventSession
event_category: models_tickets.Category
free_event_category: models_tickets.Category
event_disabled_category: models_tickets.Category
event_disabled_session: models_tickets.EventSession

event_sold_out_category: models_tickets.Category
event_sold_out_session: models_tickets.EventSession
global_event_optionnal_question_id: uuid.UUID
global_event_disabled_question_id: uuid.UUID


sold_out_event: models_tickets.TicketEvent
session_sold_out_event: models_tickets.EventSession
category_sold_out_event: models_tickets.Category
ticket_sold_out_event: models_tickets.Checkout

ticket_for_user_with_answer: models_tickets.Checkout

event_linked_to_feed: models_tickets.TicketEvent


@pytest_asyncio.fixture(scope="module", autouse=True)
async def init_objects() -> None:
    global user, user_token
    ticket_permission_group = await create_groups_with_permissions(
        [TicketsPermissions.access_tickets],
        "ticket_permission_group",
    )
    user = await create_user_with_groups(groups=[ticket_permission_group.id])
    user_token = create_api_access_token(user)

    global \
        membership, \
        structure_manager_user, \
        structure, \
        wallet, \
        core_association, \
        store
    membership = models_memberships.CoreAssociationMembership(
        id=uuid.uuid4(),
        name="Test Membership",
        manager_group_id=GroupType.admin,
    )
    await add_object_to_db(membership)
    structure_manager_user = await create_user_with_groups(groups=[])
    structure = models_mypayment.Structure(
        id=uuid.uuid4(),
        short_id="test",
        name="Test Structure",
        siege_address_street="123 Test Street",
        siege_address_city="Test City",
        siege_address_zipcode="12345",
        siege_address_country="Test Country",
        siret=None,
        iban="FR",
        bic="",
        manager_user_id=structure_manager_user.id,
        creation=datetime.now(tz=UTC),
        association_membership_id=membership.id,
    )
    await add_object_to_db(structure)
    wallet = models_mypayment.Wallet(
        id=uuid.uuid4(),
        type=WalletType.STORE,
        balance=0,
    )
    await add_object_to_db(wallet)
    core_association = CoreAssociation(
        id=uuid.uuid4(),
        name="Test Association",
        group_id=GroupType.admin,
    )
    await add_object_to_db(core_association)
    store = models_mypayment.Store(
        id=uuid.uuid4(),
        name="Test Store",
        structure_id=structure.id,
        wallet_id=wallet.id,
        creation=datetime.now(tz=UTC),
        association_id=core_association.id,
    )
    await add_object_to_db(store)

    global seller_can_manage_event_user, seller_can_manage_event_user_token
    seller_can_manage_event_user = await create_user_with_groups(groups=[])
    seller_can_manage_event_user_token = create_api_access_token(
        seller_can_manage_event_user,
    )
    seller = models_mypayment.Seller(
        store_id=store.id,
        user_id=seller_can_manage_event_user.id,
        can_bank=False,
        can_see_history=False,
        can_cancel=False,
        can_manage_sellers=False,
        can_manage_events=True,
    )
    await add_object_to_db(seller)

    global global_event, event_session, event_category, free_event_category

    ticket_event_id = uuid.uuid4()
    event_session = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=ticket_event_id,
        name="Test Session",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=None,
        disabled=False,
    )
    event_category = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=ticket_event_id,
        name="Test Category",
        quota=None,
        disabled=False,
        price=1000,
        required_membership=None,
    )
    free_event_category = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=ticket_event_id,
        name="Test Free Category",
        quota=None,
        disabled=False,
        price=0,
        required_membership=None,
    )

    global event_disabled_category, event_disabled_session
    event_disabled_category = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=ticket_event_id,
        name="Test Disabled Category",
        quota=None,
        disabled=True,
        price=1000,
        required_membership=None,
    )
    event_disabled_session = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=ticket_event_id,
        name="Test Disabled Session",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=None,
        disabled=True,
    )

    global global_event_optionnal_question_id, global_event_disabled_question_id
    global_event_optionnal_question_id = uuid.uuid4()
    global_event_disabled_question_id = uuid.uuid4()
    global_event = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        store_id=store.id,
        name="Test global_event",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[event_session, event_disabled_session],
        categories=[event_category, event_disabled_category, free_event_category],
        questions=[
            models_tickets.Question(
                id=global_event_optionnal_question_id,
                event_id=ticket_event_id,
                question="Test Question",
                required=False,
                answer_type=AnswerType.TEXT,
                price=100,
                disabled=False,
            ),
            models_tickets.Question(
                id=global_event_disabled_question_id,
                event_id=ticket_event_id,
                question="Test Disabled Question",
                required=False,
                answer_type=AnswerType.TEXT,
                price=100,
                disabled=True,
            ),
        ],
    )
    await add_object_to_db(global_event)

    global event_sold_out_category, event_sold_out_session
    event_sold_out_category = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test global_event Sold Out Category",
        quota=1,
        disabled=False,
        price=1000,
        required_membership=None,
    )
    await add_object_to_db(event_sold_out_category)
    ticket_sold_out_category = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=event_sold_out_category.id,
        session_id=event_session.id,
        event_id=global_event.id,
        user_id=user.id,
        price=10,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket_sold_out_category)
    event_sold_out_session = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test global_event Sold Out Session",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=1,
        disabled=False,
    )
    await add_object_to_db(event_sold_out_session)
    ticket_sold_out_session = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=event_category.id,
        session_id=event_sold_out_session.id,
        event_id=global_event.id,
        user_id=user.id,
        price=10,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket_sold_out_session)

    global \
        sold_out_event, \
        session_sold_out_event, \
        category_sold_out_event, \
        ticket_sold_out_event
    ticket_sold_out_event_id = uuid.uuid4()
    session_sold_out_event = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=ticket_sold_out_event_id,
        name="Test Session Sold Out",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=1,
        disabled=False,
    )
    category_sold_out_event = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=ticket_sold_out_event_id,
        name="Test Category Sold Out",
        quota=1,
        disabled=False,
        price=1000,
        required_membership=None,
    )
    sold_out_event = models_tickets.TicketEvent(
        id=ticket_sold_out_event_id,
        store_id=store.id,
        name="Test global_event Sold Out",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=1,
        disabled=False,
        sessions=[session_sold_out_event],
        categories=[category_sold_out_event],
        questions=[],
    )
    await add_object_to_db(sold_out_event)
    user_for_sold_out_ticket = await create_user_with_groups(groups=[])
    ticket_sold_out_event = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=category_sold_out_event.id,
        session_id=session_sold_out_event.id,
        event_id=ticket_sold_out_event_id,
        user_id=user_for_sold_out_ticket.id,
        price=10,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket_sold_out_event)

    global ticket_for_user_with_answer
    ticket_for_user_with_answer_id = uuid.uuid4()
    ticket_for_user_with_answer = models_tickets.Checkout(
        id=ticket_for_user_with_answer_id,
        category_id=event_category.id,
        session_id=event_session.id,
        event_id=global_event.id,
        user_id=user.id,
        price=10,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) - timedelta(hours=1),
        answers=[
            models_tickets.Answer(
                id=uuid.uuid4(),
                checkout_id=ticket_for_user_with_answer_id,
                question_id=global_event_optionnal_question_id,
                answer="Test Answer",
            ),
        ],
    )
    await add_object_to_db(ticket_for_user_with_answer)

    global event_linked_to_feed
    event_linked_to_feed = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        store_id=store.id,
        name="Test Event Linked to Feed",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[],
        categories=[],
        questions=[],
    )
    await add_object_to_db(event_linked_to_feed)
    feed = models_feed.News(
        id=uuid.uuid4(),
        title="Test Feed News",
        module="tickets",
        module_object_id=event_linked_to_feed.id,
        start=datetime.now(tz=UTC) - timedelta(days=1),
        end=datetime.now(tz=UTC) + timedelta(days=1),
        entity="Test Entity",
        location="Test Location",
        news_related_module_root="calendar",
        news_related_module_object_id=event_linked_to_feed.id,
        action_start=datetime.now(tz=UTC) - timedelta(days=1),
        image_directory="test_directory",
        image_id=uuid.uuid4(),
        status=types_feed.NewsStatus.PUBLISHED,
    )
    await add_object_to_db(feed)


async def test_payment_callback(client: TestClient):
    async with get_TestingSessionLocal()() as db:
        await utils_tickets.mypayment_callback_callback(
            checkout_id=ticket_for_user_with_answer.id,
            db=db,
        )


def test_get_open_events(client: TestClient):
    response = client.get(
        "/tickets/events",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 200
    assert len(response.json()) > 1


def test_get_event_with_non_existing_id(client: TestClient):
    response = client.get(
        f"/tickets/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


async def test_get_event_disabled(client: TestClient):
    event = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        store_id=store.id,
        name="Test Disabled Event",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=True,
        sessions=[],
        categories=[],
        questions=[],
    )
    await add_object_to_db(event)
    response = client.get(
        f"/tickets/events/{event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Event is disabled"


def test_get_event(client: TestClient):
    response = client.get(
        f"/tickets/events/{global_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 200
    event = response.json()
    assert event["id"] == str(global_event.id)
    assert len(event["sessions"]) > 0
    assert len(event["categories"]) > 0
    assert event["sold_out"] is False


def test_get_event_without_disabled_questions(client: TestClient):
    response = client.get(
        f"/tickets/events/{global_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    question_ids = [question["id"] for question in response.json()["questions"]]
    assert question_ids == [str(global_event_optionnal_question_id)]

    # The managers of the event should be able to enable the question again
    response = client.get(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    question_ids = [question["id"] for question in response.json()["questions"]]
    assert str(global_event_disabled_question_id) in question_ids


def test_get_sold_out_event(client: TestClient):
    response = client.get(
        f"/tickets/events/{sold_out_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 200
    event = response.json()
    assert event["id"] == str(sold_out_event.id)
    assert len(event["sessions"]) > 0
    assert len(event["categories"]) > 0
    assert event["sold_out"] is True


def test_create_checkout_with_invalid_category(client: TestClient):
    response = client.post(
        f"/tickets/events/{sold_out_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(uuid.uuid4()),
            "session_id": str(session_sold_out_event.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Category not found"


def test_create_checkout_with_disabled_category(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_disabled_category.id),
            "session_id": str(event_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Category is disabled"


def test_create_checkout_with_invalid_session(client: TestClient):
    response = client.post(
        f"/tickets/events/{sold_out_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_sold_out_event.id),
            "session_id": str(uuid.uuid4()),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found"


def test_create_checkout_with_disabled_session(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_disabled_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Session is disabled"


async def test_create_checkout_with_disabled_event(client: TestClient):
    event_id = uuid.uuid4()
    category_id = uuid.uuid4()
    session_id = uuid.uuid4()
    event = models_tickets.TicketEvent(
        id=event_id,
        store_id=store.id,
        name="Test Disabled Event",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=True,
        sessions=[
            models_tickets.EventSession(
                id=session_id,
                event_id=event_id,
                name="Test Session",
                start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
                quota=None,
                disabled=False,
            ),
        ],
        categories=[
            models_tickets.Category(
                id=category_id,
                event_id=event_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=1000,
                required_membership=None,
            ),
        ],
        questions=[],
    )
    await add_object_to_db(event)
    response = client.post(
        f"/tickets/events/{event_id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_id),
            "session_id": str(session_id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Event is disabled"


async def test_create_checkout_with_not_open_event(client: TestClient):
    event_id = uuid.uuid4()
    category_id = uuid.uuid4()
    session_id = uuid.uuid4()
    event = models_tickets.TicketEvent(
        id=event_id,
        store_id=store.id,
        name="Test Disabled Event",
        open_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=2),
        quota=10,
        disabled=False,
        sessions=[
            models_tickets.EventSession(
                id=session_id,
                event_id=event_id,
                name="Test Session",
                start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
                quota=None,
                disabled=False,
            ),
        ],
        categories=[
            models_tickets.Category(
                id=category_id,
                event_id=event_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=1000,
                required_membership=None,
            ),
        ],
        questions=[],
    )
    await add_object_to_db(event)
    response = client.post(
        f"/tickets/events/{event_id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_id),
            "session_id": str(session_id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Event is not open yet"


async def test_create_checkout_with_closed_event(client: TestClient):
    event_id = uuid.uuid4()
    category_id = uuid.uuid4()
    session_id = uuid.uuid4()
    event = models_tickets.TicketEvent(
        id=event_id,
        store_id=store.id,
        name="Test Disabled Event",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=2),
        close_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[
            models_tickets.EventSession(
                id=session_id,
                event_id=event_id,
                name="Test Session",
                start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
                quota=None,
                disabled=False,
            ),
        ],
        categories=[
            models_tickets.Category(
                id=category_id,
                event_id=event_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=1000,
                required_membership=None,
            ),
        ],
        questions=[],
    )
    await add_object_to_db(event)
    response = client.post(
        f"/tickets/events/{event_id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_id),
            "session_id": str(session_id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Event is closed"


def test_create_checkout_with_category_from_another_event(client: TestClient):
    response = client.post(
        f"/tickets/events/{sold_out_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(session_sold_out_event.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Category does not belong to the event"


def test_create_checkout_with_session_from_another_event(client: TestClient):
    response = client.post(
        f"/tickets/events/{sold_out_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_sold_out_event.id),
            "session_id": str(event_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Session does not belong to the event"


def test_create_checkout_with_sold_out_event(client: TestClient):
    response = client.post(
        f"/tickets/events/{sold_out_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(category_sold_out_event.id),
            "session_id": str(session_sold_out_event.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Event is sold out"


def test_create_checkout_with_sold_out_category(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_sold_out_category.id),
            "session_id": str(event_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Category is sold out"


def test_create_checkout_with_sold_out_session(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_sold_out_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Session is sold out"


async def test_create_checkout_with_missing_membership(client: TestClient):
    event_with_required_membership_session_id = uuid.uuid4()
    event_with_required_membership_category_id = uuid.uuid4()
    event_with_required_membership_id = uuid.uuid4()
    event_with_required_membership = models_tickets.TicketEvent(
        id=event_with_required_membership_id,
        store_id=store.id,
        name="Test Event with Required Membership",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[
            models_tickets.EventSession(
                id=event_with_required_membership_session_id,
                event_id=event_with_required_membership_id,
                name="Test Session",
                start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
                quota=None,
                disabled=False,
            ),
        ],
        categories=[
            models_tickets.Category(
                id=event_with_required_membership_category_id,
                event_id=event_with_required_membership_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=1000,
                required_membership=membership.id,
            ),
        ],
        questions=[],
    )
    await add_object_to_db(event_with_required_membership)
    response = client.post(
        f"/tickets/events/{event_with_required_membership_id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_with_required_membership_category_id),
            "session_id": str(event_with_required_membership_session_id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "User does not have required membership to choose this category"
    )


def test_create_checkout_with_answer_present_multiple_times(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_sold_out_session.id),
            "answers": [
                {
                    "question_id": str(global_event_optionnal_question_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer",
                    },
                },
                {
                    "question_id": str(global_event_optionnal_question_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer 2",
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == f"Question with id {global_event_optionnal_question_id} is answered multiple times"
    )


def test_create_checkout_with_invalid_question_id(client: TestClient):
    invalid_id = uuid.uuid4()

    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_sold_out_session.id),
            "answers": [
                {
                    "question_id": str(invalid_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer",
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == f"Question with id {invalid_id} not found for this event"
    )


def test_create_checkout_with_disabled_question(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_sold_out_session.id),
            "answers": [
                {
                    "question_id": str(global_event_disabled_question_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer",
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == f"Question with id {global_event_disabled_question_id} is disabled"
    )


def test_create_checkout_with_invalid_answer_type(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_sold_out_session.id),
            "answers": [
                {
                    "question_id": str(global_event_optionnal_question_id),
                    "answer": {
                        "answer_type": "number",
                        "answer": 3,
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == f"Answer type for question with id {global_event_optionnal_question_id} should be text"
    )


async def test_create_checkout_with_missing_required_question(client: TestClient):
    event_with_required_question_session_id = uuid.uuid4()
    event_with_required_question_category_id = uuid.uuid4()
    event_with_required_question_id = uuid.uuid4()
    question_id = uuid.uuid4()

    event_with_required_question = models_tickets.TicketEvent(
        id=event_with_required_question_id,
        store_id=store.id,
        name="Test Event with Required question",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[
            models_tickets.EventSession(
                id=event_with_required_question_session_id,
                event_id=event_with_required_question_id,
                name="Test Session",
                start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
                quota=None,
                disabled=False,
            ),
        ],
        categories=[
            models_tickets.Category(
                id=event_with_required_question_category_id,
                event_id=event_with_required_question_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=1000,
                required_membership=None,
            ),
        ],
        questions=[
            models_tickets.Question(
                id=question_id,
                event_id=event_with_required_question_id,
                question="Test Question",
                answer_type=AnswerType.TEXT,
                price=None,
                required=True,
                disabled=False,
            ),
        ],
    )
    await add_object_to_db(event_with_required_question)

    response = client.post(
        f"/tickets/events/{event_with_required_question_id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_with_required_question_category_id),
            "session_id": str(event_with_required_question_session_id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"] == f"Answers for questions {question_id} are required"
    )


def test_create_checkout(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(event_category.id),
            "session_id": str(event_session.id),
            "answers": [
                {
                    "question_id": str(global_event_optionnal_question_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer",
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    # TODO
    # assert response.json() == ""
    assert response.status_code == 201
    # Price of the event + price of the optionnal question
    assert response.json()["price"] == 1000 + 100


def test_create_checkout_for_free_event(client: TestClient):
    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(free_event_category.id),
            "session_id": str(event_session.id),
            "answers": [],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    # TODO
    # assert response.json() == ""
    assert response.status_code == 201
    # Price of the event + price of the optionnal question
    assert response.json()["price"] == 0


def checkout_payload(
    category_id: uuid.UUID,
    answers: list[dict[str, Any]] | None = None,
    request_method: str = "transfer_request",
) -> dict[str, Any]:
    return {
        "category_id": str(category_id),
        "session_id": str(event_session.id),
        "answers": answers or [],
        "mypayment_request_method": request_method,
        "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
    }


async def count_checkouts() -> int:
    async with get_TestingSessionLocal()() as db:
        return await cruds_tickets.count_valid_checkouts_and_tickets_by_event_id(
            event_id=global_event.id,
            db=db,
        )


async def test_create_checkout_with_unavailable_helloasso(
    client: TestClient,
    mocker: MockerFixture,
):
    mocker.patch(
        "tests.commons.MockedPaymentTool.init_checkout",
        side_effect=HelloAssoUnavailableError,
    )
    checkouts_before = await count_checkouts()

    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json=checkout_payload(event_category.id),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "HelloAsso is unavailable"}
    assert await count_checkouts() == checkouts_before


async def test_create_checkout_without_helloasso_configuration(
    client: TestClient,
    mocker: MockerFixture,
):
    mocker.patch.dict(dependencies.GLOBAL_STATE["checkout_tools"], clear=True)
    checkouts_before = await count_checkouts()

    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json=checkout_payload(event_category.id),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "HelloAsso is unavailable"}
    assert await count_checkouts() == checkouts_before


async def add_event(
    category_price: int = 1000,
    questions: list[tuple[AnswerType, int | None, bool, bool]] | None = None,
) -> models_tickets.TicketEvent:
    """
    Add an event with two sessions and one category

    questions: list of (answer_type, price, required, disabled)
    """
    event_id = uuid.uuid4()
    event = models_tickets.TicketEvent(
        id=event_id,
        store_id=store.id,
        name="Test Event",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=None,
        disabled=False,
        sessions=[
            models_tickets.EventSession(
                id=uuid.uuid4(),
                event_id=event_id,
                name=f"Session {i}",
                start_datetime=datetime.now(tz=UTC) + timedelta(days=1),
                quota=None,
                disabled=False,
            )
            for i in range(2)
        ],
        categories=[
            models_tickets.Category(
                id=uuid.uuid4(),
                event_id=event_id,
                name="Test Category",
                quota=None,
                disabled=False,
                price=category_price,
                required_membership=None,
            ),
        ],
        questions=[
            models_tickets.Question(
                id=uuid.uuid4(),
                event_id=event_id,
                question="Test Question",
                answer_type=answer_type,
                price=price,
                required=required,
                disabled=disabled,
            )
            for answer_type, price, required, disabled in questions or []
        ],
    )
    await add_object_to_db(event)
    return event


async def test_create_checkout_with_disabled_required_question(client: TestClient):
    event = await add_event(questions=[(AnswerType.TEXT, 100, True, True)])

    response = client.post(
        f"/tickets/events/{event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            **checkout_payload(event.categories[0].id),
            "session_id": str(event.sessions[0].id),
        },
    )

    assert response.status_code == 201
    assert response.json()["price"] == 1000


@pytest.mark.parametrize(
    ("answer_type", "answer", "expected_price"),
    [
        (AnswerType.BOOLEAN, True, 1150),
        (AnswerType.BOOLEAN, False, 1000),
        (AnswerType.NUMBER, 3, 1150),
        (AnswerType.NUMBER, 0, 1150),
        (AnswerType.TEXT, "False", 1150),
    ],
)
async def test_create_checkout_price_with_answer(
    answer_type: AnswerType,
    answer: str | int | bool,
    expected_price: int,
    client: TestClient,
):
    event = await add_event(questions=[(answer_type, 150, True, False)])

    response = client.post(
        f"/tickets/events/{event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            **checkout_payload(
                event.categories[0].id,
                answers=[
                    {
                        "question_id": str(event.questions[0].id),
                        "answer": {"answer_type": answer_type, "answer": answer},
                    },
                ],
            ),
            "session_id": str(event.sessions[0].id),
        },
    )

    assert response.status_code == 201
    assert response.json()["price"] == expected_price


async def test_create_free_checkout_when_refusing_a_paid_option(client: TestClient):
    event = await add_event(
        category_price=0,
        questions=[(AnswerType.BOOLEAN, 150, True, False)],
    )

    response = client.post(
        f"/tickets/events/{event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            **checkout_payload(
                event.categories[0].id,
                answers=[
                    {"question_id": str(event.questions[0].id), "answer": False},
                ],
            ),
            "session_id": str(event.sessions[0].id),
        },
    )

    assert response.status_code == 201
    assert response.json()["price"] == 0
    assert response.json()["payment_url"] is None

    tickets = client.get(
        "/tickets/user/me/tickets",
        headers={"Authorization": f"Bearer {user_token}"},
    ).json()
    ticket = next(t for t in tickets if t["event_id"] == str(event.id))
    assert ticket["answers"][0]["answer"]["answer"] is False


def test_create_free_checkout_without_helloasso_configuration(
    client: TestClient,
    mocker: MockerFixture,
):
    mocker.patch.dict(dependencies.GLOBAL_STATE["checkout_tools"], clear=True)

    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json=checkout_payload(free_event_category.id),
    )

    assert response.status_code == 201
    assert response.json()["price"] == 0

    tickets = client.get(
        "/tickets/user/me/tickets",
        headers={"Authorization": f"Bearer {user_token}"},
    ).json()
    assert str(free_event_category.id) in [ticket["category_id"] for ticket in tickets]


async def test_create_wallet_checkout_without_helloasso_configuration(
    client: TestClient,
    mocker: MockerFixture,
):
    user_wallet = models_mypayment.Wallet(
        id=uuid.uuid4(),
        type=WalletType.USER,
        balance=5000,
    )
    await add_object_to_db(user_wallet)
    await add_object_to_db(
        models_mypayment.UserPayment(
            user_id=user.id,
            wallet_id=user_wallet.id,
            accepted_tos_signature=datetime.now(tz=UTC),
            accepted_tos_version=1,
        ),
    )
    mocker.patch.dict(dependencies.GLOBAL_STATE["checkout_tools"], clear=True)

    response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json=checkout_payload(
            event_category.id,
            request_method="transaction_request",
        ),
    )

    assert response.status_code == 201
    assert response.json()["price"] == 1000
    assert response.json()["payment_url"] is None


def test_get_user_tickets(client: TestClient):
    response = client.get(
        "/tickets/user/me/tickets",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 200
    tickets = response.json()
    assert len(tickets) > 1
    ticket = next(
        (t for t in tickets if t["id"] == str(ticket_for_user_with_answer.id)),
        None,
    )
    assert ticket is not None
    assert len(ticket["answers"]) > 0


# ticket_request_change_over


async def test_ticket_request_change_over_for_non_existing_ticket(client: TestClient):
    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "ticket_id": str(uuid.uuid4()),
            "email": "test@test.fr",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found"


async def test_ticket_request_change_over_for_ticket_from_different_user(
    client: TestClient,
):
    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "ticket_id": str(ticket_sold_out_event.id),
            "email": "test@test.fr",
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "User is not the owner of the ticket"


async def test_ticket_request_change_over_for_ticket_for_non_existing_user_email(
    client: TestClient,
):
    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "ticket_id": str(ticket_for_user_with_answer.id),
            "email": "non-existing@test.fr",
        },
    )
    assert response.status_code == 204


async def add_ticket(scanned: bool = False) -> models_tickets.Checkout:
    ticket = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=event_category.id,
        session_id=event_session.id,
        event_id=global_event.id,
        user_id=user.id,
        price=10,
        scanned=scanned,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket)
    return ticket


async def get_invitation(
    ticket_id: uuid.UUID,
) -> models_tickets.TicketChangeOverInvitation | None:
    async with get_TestingSessionLocal()() as db:
        return await db.get(models_tickets.TicketChangeOverInvitation, ticket_id)


async def get_ticket_owner(ticket_id: uuid.UUID) -> str | None:
    async with get_TestingSessionLocal()() as db:
        ticket = await cruds_tickets.get_ticket_by_id(ticket_id=ticket_id, db=db)
        return ticket.user_id if ticket else None


@pytest.mark.parametrize("email", ["", "not-an-email", "name@"])
def test_ticket_request_change_over_with_invalid_email(email: str, client: TestClient):
    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"ticket_id": str(ticket_for_user_with_answer.id), "email": email},
    )
    assert response.status_code == 422


async def test_ticket_request_change_over_with_uppercase_email(client: TestClient):
    receiver = await create_user_with_groups(
        groups=[],
        email="firstname.name@etu.ec-lyon.fr",
    )
    ticket = await add_ticket()

    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"ticket_id": str(ticket.id), "email": " Firstname.Name@etu.ec-lyon.fr "},
    )

    assert response.status_code == 204
    invitation = await get_invitation(ticket.id)
    assert invitation is not None
    assert invitation.new_user_id == receiver.id


async def test_ticket_request_change_over_does_not_reveal_accounts(client: TestClient):
    responses = []
    for email in (
        seller_can_manage_event_user.email,
        user.email,
        "non-existing@etu.ec-lyon.fr",
    ):
        ticket = await add_ticket()
        await add_object_to_db(
            models_tickets.TicketChangeOverInvitation(
                ticket_id=ticket.id,
                new_user_id=structure_manager_user.id,
                token=f"previous_{ticket.id}",
            ),
        )

        response = client.post(
            "/tickets/user/me/tickets/change-over/request",
            headers={"Authorization": f"Bearer {user_token}"},
            json={"ticket_id": str(ticket.id), "email": email},
        )

        responses.append(
            (response.status_code, response.content, response.headers.multi_items()),
        )
        # The previous invitation is always removed
        accept_response = client.get(
            f"/tickets/user/me/tickets/change-over/accept?token=previous_{ticket.id}",
            follow_redirects=False,
        )
        assert "ticket_change_over_invalid" in accept_response.headers["location"]

    assert responses[0][0] == 204
    assert responses[0] == responses[1] == responses[2]


async def test_ticket_request_change_over(
    client: TestClient,
    mocker: MockerFixture,
):
    ticket_to_transfer = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=event_category.id,
        session_id=event_session.id,
        event_id=global_event.id,
        user_id=user.id,
        price=10,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket_to_transfer)

    generate_token_patch = mocker.patch(
        "app.core.tickets.endpoints_tickets.security.generate_token",
        return_value="token",
    )

    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "ticket_id": str(ticket_to_transfer.id),
            "email": seller_can_manage_event_user.email,
        },
    )
    assert response.status_code == 204
    generate_token_patch.assert_called()

    accept_url = "/tickets/user/me/tickets/change-over/accept?token=token"

    # Opening the link, which may be done by a mail scanner, does not accept the transfer
    for _ in range(2):
        response = client.get(accept_url, follow_redirects=False)
        assert response.status_code == 200
        assert '<form method="post">' in response.text
        assert seller_can_manage_event_user.email not in response.text
        assert response.headers["referrer-policy"] == "no-referrer"
        assert await get_ticket_owner(ticket_to_transfer.id) == user.id

    send_notification_patch = mocker.patch(
        "app.core.tickets.endpoints_tickets.NotificationTool.send_notification_to_user",
    )

    # The button may be clicked twice
    for _ in range(2):
        response = client.post(accept_url, follow_redirects=False)
        assert response.status_code == 303
        assert "message?type=ticket_change_over_success" in response.headers["location"]
        assert (
            await get_ticket_owner(ticket_to_transfer.id)
            == seller_can_manage_event_user.id
        )
    # The previous and the new owner
    assert send_notification_patch.call_count == 2
    for call in send_notification_patch.call_args_list:
        assert call.kwargs["message"].action_module == "tickets"

    response = client.get(accept_url, follow_redirects=False)
    assert response.status_code == 307
    assert "message?type=ticket_change_over_success" in response.headers["location"]


async def test_ticket_change_over_confirmation_escapes_the_event_name(
    client: TestClient,
):
    event = await add_event()
    async with get_TestingSessionLocal()() as db:
        await cruds_tickets.update_event(
            event_id=event.id,
            event_update=schemas_tickets.EventUpdate(name="<script>alert(1)</script>"),
            db=db,
        )
        await db.commit()
    ticket = models_tickets.Checkout(
        id=uuid.uuid4(),
        category_id=event.categories[0].id,
        session_id=event.sessions[0].id,
        event_id=event.id,
        user_id=user.id,
        price=0,
        scanned=False,
        paid=True,
        expiration=datetime.now(tz=UTC) + timedelta(hours=1),
        answers=[],
    )
    await add_object_to_db(ticket)
    await add_object_to_db(
        models_tickets.TicketChangeOverInvitation(
            ticket_id=ticket.id,
            new_user_id=seller_can_manage_event_user.id,
            token="escaped_token",
        ),
    )

    response = client.get(
        "/tickets/user/me/tickets/change-over/accept?token=escaped_token",
    )

    assert response.status_code == 200
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text


async def test_ticket_accept_change_over_after_a_new_request(client: TestClient):
    """The owner sends the ticket to someone else while the page is open"""
    ticket = await add_ticket()
    await add_object_to_db(
        models_tickets.TicketChangeOverInvitation(
            ticket_id=ticket.id,
            new_user_id=seller_can_manage_event_user.id,
            token="replaced_token",
        ),
    )
    accept_url = "/tickets/user/me/tickets/change-over/accept?token=replaced_token"
    assert client.get(accept_url).status_code == 200

    response = client.post(
        "/tickets/user/me/tickets/change-over/request",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"ticket_id": str(ticket.id), "email": "non-existing@etu.ec-lyon.fr"},
    )
    assert response.status_code == 204

    response = client.post(accept_url, follow_redirects=False)
    assert "message?type=ticket_change_over_invalid" in response.headers["location"]
    assert await get_ticket_owner(ticket.id) == user.id


async def accept_change_over_with_concurrent_change(
    client: TestClient,
    mocker: MockerFixture,
    ticket: models_tickets.Checkout,
    change: Callable[[AsyncSession], Awaitable[None]],
) -> MockType:
    """Accept the transfer of the ticket. `change` is committed after the endpoint read the ticket."""
    get_ticket_by_id = cruds_tickets.get_ticket_by_id

    async def get_ticket_then_change(ticket_id: uuid.UUID, db: AsyncSession):
        read_ticket = await get_ticket_by_id(ticket_id=ticket_id, db=db)
        async with get_TestingSessionLocal()() as other_db:
            await change(other_db)
            await other_db.commit()
        return read_ticket

    await add_object_to_db(
        models_tickets.TicketChangeOverInvitation(
            ticket_id=ticket.id,
            new_user_id=seller_can_manage_event_user.id,
            token=f"token_{ticket.id}",
        ),
    )
    get_ticket_patch = mocker.patch(
        "app.core.tickets.endpoints_tickets.cruds_tickets.get_ticket_by_id",
        side_effect=get_ticket_then_change,
    )
    send_notification_patch = mocker.patch(
        "app.core.tickets.endpoints_tickets.NotificationTool.send_notification_to_user",
    )

    response = client.post(
        f"/tickets/user/me/tickets/change-over/accept?token=token_{ticket.id}",
        follow_redirects=False,
    )
    get_ticket_patch.assert_called_once()
    mocker.stop(get_ticket_patch)

    assert "message?type=ticket_change_over_success" in response.headers["location"]
    assert await get_ticket_owner(ticket.id) == seller_can_manage_event_user.id
    return send_notification_patch


async def test_ticket_accept_change_over_twice_at_the_same_time(
    client: TestClient,
    mocker: MockerFixture,
):
    ticket = await add_ticket()

    async def accept(db: AsyncSession) -> None:
        await cruds_tickets.change_ticket_owner(
            ticket_id=ticket.id,
            previous_user_id=user.id,
            new_user_id=seller_can_manage_event_user.id,
            db=db,
        )

    send_notification_patch = await accept_change_over_with_concurrent_change(
        client,
        mocker,
        ticket,
        accept,
    )

    # The other request already sent them
    send_notification_patch.assert_not_called()


async def test_ticket_accept_change_over_during_a_new_request(
    client: TestClient,
    mocker: MockerFixture,
):
    """The invitation sent by the previous owner must not be usable anymore"""
    ticket = await add_ticket()

    async def request_another_change_over(db: AsyncSession) -> None:
        await cruds_tickets.delete_ticket_change_over_invitation(
            ticket_id=ticket.id,
            db=db,
        )
        await cruds_tickets.create_ticket_change_over_invitation(
            ticket_id=ticket.id,
            new_user_id=user.id,
            token="concurrent_token",
            db=db,
        )

    send_notification_patch = await accept_change_over_with_concurrent_change(
        client,
        mocker,
        ticket,
        request_another_change_over,
    )

    assert send_notification_patch.call_count == 2
    assert await get_invitation(ticket.id) is None


async def test_ticket_request_change_over_for_scanned_ticket(client: TestClient):
    ticket = await add_ticket(scanned=True)

    # The answer should not depend on the existence of an account
    for email in (seller_can_manage_event_user.email, "non-existing@etu.ec-lyon.fr"):
        response = client.post(
            "/tickets/user/me/tickets/change-over/request",
            headers={"Authorization": f"Bearer {user_token}"},
            json={"ticket_id": str(ticket.id), "email": email},
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "A scanned ticket can not be transferred"

    assert await get_invitation(ticket.id) is None


# ticket_accept_change_over


@pytest.mark.parametrize(("method", "status_code"), [("GET", 307), ("POST", 303)])
async def test_ticket_accept_change_over_for_scanned_ticket(
    method: str,
    status_code: int,
    client: TestClient,
):
    ticket = await add_ticket(scanned=True)
    await add_object_to_db(
        models_tickets.TicketChangeOverInvitation(
            ticket_id=ticket.id,
            new_user_id=seller_can_manage_event_user.id,
            token=f"scanned_ticket_token_{method}",
        ),
    )

    response = client.request(
        method,
        f"/tickets/user/me/tickets/change-over/accept?token=scanned_ticket_token_{method}",
        follow_redirects=False,
    )

    assert response.status_code == status_code
    assert "message?type=ticket_change_over_invalid" in response.headers["location"]
    assert await get_ticket_owner(ticket.id) == user.id


@pytest.mark.parametrize(("method", "status_code"), [("GET", 307), ("POST", 303)])
def test_ticket_accept_change_over_with_invalid_token(
    method: str,
    status_code: int,
    client: TestClient,
):
    response = client.request(
        method,
        "/tickets/user/me/tickets/change-over/accept?token=invalid_token",
        follow_redirects=False,
    )
    assert response.status_code == status_code
    assert "message?type=ticket_change_over_invalid" in response.headers["location"]


# get_event_admin


def test_get_event_admin_invalid_event_id(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_get_event_admin_as_non_authorised_seller(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_get_event_admin(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{sold_out_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200
    event = response.json()
    assert event["id"] == str(sold_out_event.id)
    assert len(event["sessions"]) > 0
    assert len(event["categories"]) > 0
    assert event["tickets_sold"] == 1
    assert event["tickets_in_checkout"] == 0


async def test_get_event_admin_counts_the_tickets_of_each_session(client: TestClient):
    event = await add_event()
    for session, paid in (
        (event.sessions[0], True),
        (event.sessions[0], True),
        (event.sessions[0], False),
        (event.sessions[1], True),
    ):
        await add_object_to_db(
            models_tickets.Checkout(
                id=uuid.uuid4(),
                category_id=event.categories[0].id,
                session_id=session.id,
                event_id=event.id,
                user_id=user.id,
                price=1000,
                scanned=False,
                paid=paid,
                expiration=datetime.now(tz=UTC) + timedelta(hours=1),
                answers=[],
            ),
        )

    response = client.get(
        f"/tickets/admin/events/{event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    counts = {
        session["id"]: (session["tickets_sold"], session["tickets_in_checkout"])
        for session in data["sessions"]
    }
    assert counts == {
        str(event.sessions[0].id): (2, 1),
        str(event.sessions[1].id): (1, 0),
    }
    assert (data["tickets_sold"], data["tickets_in_checkout"]) == (3, 1)


# create_event


def test_create_event_as_non_authorised_seller(client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 10,
            "sessions": [],
            "categories": [],
            "questions": [],
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_create_event_without_sessions(client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 11,
            "sessions": [],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 1000,
                    "quota": 10,
                    "required_membership": None,
                },
            ],
            "questions": [],
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Event must have at least one session and one category"
    )


def test_create_event_with_category_price_to_low(client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 11,
            "sessions": [
                {
                    "name": "Test Session",
                    "start_datetime": (
                        datetime.now(tz=UTC) + timedelta(days=1)
                    ).isoformat(),
                    "quota": 10,
                },
            ],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 10,
                    "quota": 10,
                    "required_membership": None,
                },
            ],
            "questions": [],
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"][0]["msg"]
        == "Value error, Price must be zero or greater than one euro"
    )


def test_create_event(client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 11,
            "sessions": [
                {
                    "name": "Test Session",
                    "start_datetime": (
                        datetime.now(tz=UTC) + timedelta(days=1)
                    ).isoformat(),
                    "quota": 10,
                },
            ],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 1000,
                    "quota": 10,
                    "required_membership": None,
                },
            ],
            "questions": [
                {
                    "id": str(global_event_optionnal_question_id),
                    "question": "Test Question",
                    "required": False,
                    "answer_type": "text",
                    "price": 1000,
                },
            ],
        },
    )
    assert response.status_code == 201
    event = response.json()
    assert len(event["sessions"]) == 1
    assert len(event["categories"]) == 1
    assert event["quota"] == 11
    assert event["tickets_sold"] == 0
    assert event["tickets_in_checkout"] == 0


def test_create_event_omitting_optional_nullable_fields(client: TestClient):
    """Clients that drop null keys (e.g. generated Dart API clients) must be
    able to omit the nullable fields entirely instead of sending an explicit
    null."""

    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "sessions": [
                {
                    "name": "Test Session",
                    "start_datetime": (
                        datetime.now(tz=UTC) + timedelta(days=1)
                    ).isoformat(),
                },
            ],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 1000,
                },
            ],
            "questions": [],
        },
    )
    assert response.status_code == 201
    event = response.json()
    assert event["quota"] is None
    assert event["close_datetime"] is None
    assert event["sessions"][0]["quota"] is None
    assert event["categories"][0]["quota"] is None
    assert event["categories"][0]["required_membership"] is None


# update_event


def test_update_event_non_existing_event(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Event",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_update_event_as_non_authorised_seller(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "name": "Updated Test Event",
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_update_event(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Event",
        },
    )
    assert response.status_code == 204


def test_update_event_disable(client: TestClient):
    create_response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event To Disable",
            "open_datetime": (datetime.now(tz=UTC) - timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 10,
            "sessions": [
                {
                    "name": "Test Session",
                    "start_datetime": (
                        datetime.now(tz=UTC) + timedelta(days=1)
                    ).isoformat(),
                    "quota": 10,
                },
            ],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 1000,
                    "quota": 10,
                    "required_membership": None,
                },
            ],
            "questions": [],
        },
    )
    assert create_response.status_code == 201
    event_id = create_response.json()["id"]

    response = client.patch(
        f"/tickets/admin/events/{event_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "disabled": True,
        },
    )
    assert response.status_code == 204

    admin_response = client.get(
        f"/tickets/admin/events/{event_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert admin_response.status_code == 200
    assert admin_response.json()["disabled"] is True

    public_response = client.get(
        f"/tickets/events/{event_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert public_response.status_code == 400
    assert public_response.json()["detail"] == "Event is disabled"

    open_events_response = client.get(
        "/tickets/events",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert open_events_response.status_code == 200
    assert event_id not in {event["id"] for event in open_events_response.json()}


def event_payload(**fields: Any) -> dict[str, Any]:
    return {
        "store_id": str(store.id),
        "name": "Test Event",
        "open_datetime": "2030-01-10T10:00:00Z",
        "sessions": [{"name": "Session", "start_datetime": "2030-01-20T10:00:00Z"}],
        "categories": [{"name": "Category", "price": 1000}],
        "questions": [],
        **fields,
    }


async def add_event_with_dates(
    open_datetime: datetime,
    close_datetime: datetime | None,
) -> models_tickets.TicketEvent:
    event = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        store_id=store.id,
        name="Event with dates",
        open_datetime=open_datetime,
        close_datetime=close_datetime,
        quota=10,
        disabled=False,
        sessions=[],
        categories=[],
        questions=[],
    )
    await add_object_to_db(event)
    return event


async def get_event_from_db(event_id: uuid.UUID) -> models_tickets.TicketEvent:
    async with get_TestingSessionLocal()() as db:
        event = await db.get(models_tickets.TicketEvent, event_id)
        assert event is not None
        return event


@pytest.mark.parametrize(
    "fields",
    [
        {"name": ""},
        {"name": "  "},
        {"quota": -1},
        {"close_datetime": "2030-01-10T10:00:00Z"},
        {"close_datetime": "2030-01-09T10:00:00Z"},
        # Dates without and with a timezone can not be compared
        {"close_datetime": "2030-01-11T10:00:00"},
        {"sessions": [{"name": " ", "start_datetime": "2030-01-20T10:00:00Z"}]},
        {
            "sessions": [
                {"name": "S", "start_datetime": "2030-01-20T10:00:00Z", "quota": -1},
            ],
        },
        {"categories": [{"name": "", "price": 1000}]},
        {"categories": [{"name": "C", "price": 1000, "quota": -1}]},
        {"questions": [{"question": "", "answer_type": "text", "required": False}]},
    ],
)
def test_create_event_with_invalid_fields(fields: dict[str, Any], client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=event_payload(**fields),
    )
    assert response.status_code == 422


def test_create_event_with_null_quota_and_spaces_in_name(client: TestClient):
    response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=event_payload(name=" Gala ", quota=0),
    )
    assert response.status_code == 201
    assert response.json()["name"] == "Gala"
    assert response.json()["quota"] == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"name": " "},
        {"name": None},
        {"open_datetime": None},
        {"disabled": None},
        {"quota": -1},
        {"open_datetime": "2030-01-10T10:00:00"},
    ],
)
async def test_update_event_with_invalid_fields(
    fields: dict[str, Any],
    client: TestClient,
):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=fields,
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "fields",
    [
        {"open_datetime": "2030-01-20T10:00:00Z"},
        {"close_datetime": "2030-01-10T10:00:00Z"},
        {
            "open_datetime": "2030-01-12T10:00:00Z",
            "close_datetime": "2030-01-11T10:00:00Z",
        },
    ],
)
async def test_update_event_with_reversed_dates(
    fields: dict[str, Any],
    client: TestClient,
):
    open_datetime = datetime(2030, 1, 10, 10, tzinfo=UTC)
    event = await add_event_with_dates(
        open_datetime,
        datetime(2030, 1, 20, 10, tzinfo=UTC),
    )

    response = client.patch(
        f"/tickets/admin/events/{event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=fields,
    )

    assert response.status_code == 400
    assert (
        response.json()["detail"] == "The closing date must be after the opening date"
    )
    assert (await get_event_from_db(event.id)).open_datetime == open_datetime


async def test_update_event_removes_closing_date_and_quota(client: TestClient):
    event = await add_event_with_dates(
        datetime(2030, 1, 10, 10, tzinfo=UTC),
        datetime(2030, 1, 20, 10, tzinfo=UTC),
    )

    response = client.patch(
        f"/tickets/admin/events/{event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "open_datetime": "2030-01-25T10:00:00Z",
            "close_datetime": None,
            "quota": None,
        },
    )

    assert response.status_code == 204
    updated_event = await get_event_from_db(event.id)
    assert updated_event.close_datetime is None
    assert updated_event.quota is None


async def test_update_event_which_already_has_reversed_dates(client: TestClient):
    """The application always sends the dates, even to disable an event"""
    event = await add_event_with_dates(
        datetime(2030, 1, 20, 10, tzinfo=UTC),
        datetime(2030, 1, 10, 10, tzinfo=UTC),
    )

    response = client.patch(
        f"/tickets/admin/events/{event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "open_datetime": "2030-01-20T10:00:00Z",
            "close_datetime": "2030-01-10T10:00:00Z",
            "disabled": True,
        },
    )

    assert response.status_code == 204
    assert (await get_event_from_db(event.id)).disabled


@pytest.mark.parametrize(
    "fields",
    [{"name": ""}, {"name": None}, {"quota": -1}, {"start_datetime": None}],
)
def test_update_session_with_invalid_fields(fields: dict[str, Any], client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/sessions/{event_session.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=fields,
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "fields",
    [{"name": ""}, {"name": None}, {"quota": -1}, {"price": None}],
)
def test_update_category_with_invalid_fields(
    fields: dict[str, Any],
    client: TestClient,
):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=fields,
    )
    assert response.status_code == 422


@pytest.mark.parametrize("fields", [{"question": " "}, {"question": None}])
def test_update_question_with_invalid_fields(
    fields: dict[str, Any],
    client: TestClient,
):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json=fields,
    )
    assert response.status_code == 422


# create_session


def test_create_session_with_non_existing_event(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{uuid.uuid4()}/sessions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Session",
            "start_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "quota": 10,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_create_session_as_non_authorised_seller(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/sessions/",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "name": "Test Session",
            "start_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "quota": 10,
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_create_session(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/sessions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Session",
            "start_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "quota": 10,
        },
    )
    assert response.status_code == 201
    session = response.json()
    assert session["name"] == "Test Session"
    assert session["quota"] == 10
    assert session["event_id"] == str(global_event.id)


def test_create_session_omitting_optional_nullable_fields(client: TestClient):
    """Clients that drop null keys must be able to omit `quota` entirely."""

    response = client.post(
        f"/tickets/admin/events/{global_event.id}/sessions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Session",
            "start_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 201
    session = response.json()
    assert session["quota"] is None


# update_session


def test_update_session_with_non_existing_event(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{uuid.uuid4()}/sessions/{event_session.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Session",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_update_session_as_non_authorised_seller(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/sessions/{event_session.id}",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "name": "Updated Test Session",
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_update_session_with_non_existing_session(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/sessions/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Session",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found"


async def test_update_session(client: TestClient):
    session_without_tickets = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test Session without tickets",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=None,
        disabled=True,
    )
    await add_object_to_db(session_without_tickets)
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/sessions/{session_without_tickets.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Session",
            "disabled": True,
        },
    )
    assert response.status_code == 204


# create_category


def test_create_category_with_non_existing_event(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{uuid.uuid4()}/categories/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Category",
            "price": 1000,
            "quota": 10,
            "required_membership": None,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_create_category_as_non_authorised_seller(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/categories/",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "name": "Test Category",
            "price": 1000,
            "quota": 10,
            "required_membership": None,
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_create_category_with_price_to_low(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/categories/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Category",
            "price": 10,
            "quota": 10,
            "required_membership": None,
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"][0]["msg"]
        == "Value error, Price must be zero or greater than one euro"
    )


def test_create_category(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/categories/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Category",
            "price": 1000,
            "quota": 10,
            "required_membership": None,
        },
    )
    assert response.status_code == 201
    category = response.json()
    assert category["name"] == "Test Category"
    assert category["price"] == 1000
    assert category["quota"] == 10


def test_create_category_omitting_optional_nullable_fields(client: TestClient):
    """Clients that drop null keys must be able to omit `quota` and
    `required_membership` entirely."""

    response = client.post(
        f"/tickets/admin/events/{global_event.id}/categories/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Test Category",
            "price": 1000,
        },
    )
    assert response.status_code == 201
    category = response.json()
    assert category["quota"] is None
    assert category["required_membership"] is None


# create_question


def test_create_question_with_non_existing_event(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{uuid.uuid4()}/questions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Test Question",
            "answer_type": "text",
            "price": 100,
            "required": False,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_create_question_as_non_authorised_seller(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/questions/",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "question": "Test Question",
            "answer_type": "text",
            "price": 100,
            "required": False,
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_create_question(client: TestClient):
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/questions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "New Test Question",
            "answer_type": "text",
            "price": 100,
            "required": True,
        },
    )
    assert response.status_code == 201
    question = response.json()
    assert question["question"] == "New Test Question"
    assert question["answer_type"] == "text"
    assert question["price"] == 100
    assert question["required"] is True
    assert question["disabled"] is False
    assert question["event_id"] == str(global_event.id)


def test_create_question_with_negative_price(client: TestClient):
    # A negative price would allow to move money from the store wallet to the buyer wallet
    response = client.post(
        f"/tickets/admin/events/{global_event.id}/questions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Negative price question",
            "answer_type": "text",
            "price": -10000,
            "required": False,
        },
    )
    assert response.status_code == 422


def test_create_question_omitting_optional_nullable_fields(client: TestClient):
    """Clients that drop null keys must be able to omit `price` entirely."""

    response = client.post(
        f"/tickets/admin/events/{global_event.id}/questions/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "New Test Question",
            "answer_type": "text",
            "required": True,
        },
    )
    assert response.status_code == 201
    question = response.json()
    assert question["price"] is None


# update_category


def test_update_category_with_non_existing_event(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{uuid.uuid4()}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Category",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_update_category_as_non_authorised_seller(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "name": "Updated Test Category",
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_update_category_with_non_existing_category(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Category",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Category not found"


def test_update_category_price_with_existing_tickets(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Category",
            "price": 2000,
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Cannot update category price or required_membership with checkouts or tickets"
    )


async def test_update_category_with_price_to_low(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Category",
            "price": 10,
        },
    )
    assert response.status_code == 422
    assert (
        response.json()["detail"][0]["msg"]
        == "Value error, Price must be zero or greater than one euro"
    )


async def test_update_category(client: TestClient):
    category_without_tickets = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test Category without tickets",
        quota=None,
        disabled=False,
        price=1000,
        required_membership=None,
    )
    await add_object_to_db(category_without_tickets)
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/categories/{category_without_tickets.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "name": "Updated Test Category",
            "disabled": True,
        },
    )
    assert response.status_code == 204


# update_question


def test_update_question_with_non_existing_event(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{uuid.uuid4()}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Updated Test Question",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_update_question_as_non_authorised_seller(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "question": "Updated Test Question",
        },
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_update_question_with_non_existing_question(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Updated Test Question",
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Question not found"


async def test_update_question_answer_type_with_answer(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Updated Test Question",
            "answer_type": "number",
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Cannot update answer_type or price for question with answers"
    )


async def test_update_question_price_with_answer(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Updated Test Question",
            "price": 100,
        },
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"]
        == "Cannot update answer_type or price for question with answers"
    )


def test_update_question_disable_with_answers(client: TestClient):
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "disabled": True,
            "question": "Updated Test Question",
        },
    )
    assert response.status_code == 204

    checkout_response = client.post(
        f"/tickets/events/{global_event.id}/checkout",
        headers={"Authorization": f"Bearer {user_token}"},
        json={
            "category_id": str(free_event_category.id),
            "session_id": str(event_session.id),
            "answers": [
                {
                    "question_id": str(global_event_optionnal_question_id),
                    "answer": {
                        "answer_type": "text",
                        "answer": "Test Answer",
                    },
                },
            ],
            "mypayment_request_method": "transfer_request",
            "mypayment_transfer_redirect_url": "http://localhost:3000/payment_callback",
        },
    )
    assert checkout_response.status_code == 400
    assert (
        checkout_response.json()["detail"]
        == f"Question with id {global_event_optionnal_question_id} is disabled"
    )


async def test_update_question(client: TestClient):
    question_without_tickets = models_tickets.Question(
        id=uuid.uuid4(),
        event_id=global_event.id,
        question="Test Question without tickets",
        answer_type=AnswerType.TEXT,
        price=None,
        required=False,
        disabled=False,
    )
    await add_object_to_db(question_without_tickets)
    response = client.patch(
        f"/tickets/admin/events/{global_event.id}/questions/{question_without_tickets.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "question": "Updated Test Question",
        },
    )
    assert response.status_code == 204


# delete_event


def test_delete_event_not_found(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_delete_event_as_non_authorised_seller(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_delete_event_with_checkouts_or_tickets(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete event with checkouts or tickets"


def test_delete_event_linked_to_feed(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{event_linked_to_feed.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete event linked to the feed"


async def test_delete_event_linked_to_a_declined_calendar_event(
    client: TestClient,
) -> None:
    # A declined event is not in the feed, but keeps its ticket event
    ticket_event = models_tickets.TicketEvent(
        id=uuid.uuid4(),
        store_id=store.id,
        name="Test Event Linked to Calendar",
        open_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        close_datetime=datetime.now(tz=UTC) + timedelta(days=1),
        quota=10,
        disabled=False,
        sessions=[],
        categories=[],
        questions=[],
    )
    await add_object_to_db(ticket_event)
    question = models_tickets.Question(
        id=uuid.uuid4(),
        event_id=ticket_event.id,
        question="Kept question",
        answer_type=AnswerType.TEXT,
        price=None,
        required=False,
        disabled=False,
    )
    await add_object_to_db(question)
    await add_object_to_db(
        models_calendar.Event(
            id=uuid.uuid4(),
            name="Declined event",
            association_id=core_association.id,
            applicant_id=user.id,
            start=datetime.now(tz=UTC),
            end=datetime.now(tz=UTC) + timedelta(hours=1),
            all_day=False,
            location="Skylab",
            description=None,
            decision=Decision.declined,
            recurrence_rule=None,
            ticket_url=None,
            ticket_url_opening=None,
            notification=False,
            ticket_event_id=ticket_event.id,
        ),
    )

    response = client.delete(
        f"/tickets/admin/events/{ticket_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete event linked to another object"

    async with get_TestingSessionLocal()() as db:
        assert await db.get(models_tickets.Question, question.id) is not None


def test_delete_event(client: TestClient):
    create_response = client.post(
        "/tickets/admin/events/",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
        json={
            "store_id": str(store.id),
            "name": "Test Event To Delete",
            "open_datetime": (datetime.now(tz=UTC) + timedelta(days=1)).isoformat(),
            "close_datetime": (datetime.now(tz=UTC) + timedelta(days=2)).isoformat(),
            "quota": 10,
            "sessions": [
                {
                    "name": "Test Session",
                    "start_datetime": (
                        datetime.now(tz=UTC) + timedelta(days=1)
                    ).isoformat(),
                    "quota": 10,
                },
            ],
            "categories": [
                {
                    "name": "Test Category",
                    "price": 1000,
                    "quota": 10,
                    "required_membership": None,
                },
            ],
            "questions": [],
        },
    )
    assert create_response.status_code == 201
    event_id = create_response.json()["id"]

    response = client.delete(
        f"/tickets/admin/events/{event_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 204

    admin_response = client.get(
        f"/tickets/admin/events/{event_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert admin_response.status_code == 404


# delete_session


def test_delete_session_with_checkouts_or_tickets(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/sessions/{event_session.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"] == "Cannot delete session with checkouts or tickets"
    )


async def test_delete_session(client: TestClient):
    session_without_tickets = models_tickets.EventSession(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test Session to delete",
        start_datetime=datetime.now(tz=UTC) - timedelta(days=1),
        quota=None,
        disabled=False,
    )
    await add_object_to_db(session_without_tickets)

    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/sessions/{session_without_tickets.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 204

    admin_response = client.get(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert admin_response.status_code == 200
    session_ids = {session["id"] for session in admin_response.json()["sessions"]}
    assert str(session_without_tickets.id) not in session_ids


@pytest.mark.parametrize("deleted_object", ["session", "category", "event"])
async def test_delete_with_an_expired_checkout_and_its_answers(
    deleted_object: str,
    client: TestClient,
):
    event = await add_event(questions=[(AnswerType.TEXT, None, False, False)])
    checkout_id = uuid.uuid4()
    await add_object_to_db(
        models_tickets.Checkout(
            id=checkout_id,
            category_id=event.categories[0].id,
            session_id=event.sessions[0].id,
            event_id=event.id,
            user_id=user.id,
            price=1000,
            scanned=False,
            paid=False,
            expiration=datetime.now(tz=UTC) - timedelta(hours=1),
            answers=[
                models_tickets.Answer(
                    id=uuid.uuid4(),
                    question_id=event.questions[0].id,
                    checkout_id=checkout_id,
                    answer="Test Answer",
                ),
            ],
        ),
    )
    path = {
        "session": f"/sessions/{event.sessions[0].id}",
        "category": f"/categories/{event.categories[0].id}",
        "event": "",
    }[deleted_object]

    response = client.delete(
        f"/tickets/admin/events/{event.id}{path}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )

    assert response.status_code == 204


# delete_category


def test_delete_category_with_checkouts_or_tickets(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/categories/{event_category.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert (
        response.json()["detail"] == "Cannot delete category with checkouts or tickets"
    )


async def test_delete_category(client: TestClient):
    category_without_tickets = models_tickets.Category(
        id=uuid.uuid4(),
        event_id=global_event.id,
        name="Test Category to delete",
        quota=None,
        disabled=False,
        price=1000,
        required_membership=None,
    )
    await add_object_to_db(category_without_tickets)

    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/categories/{category_without_tickets.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 204

    admin_response = client.get(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert admin_response.status_code == 200
    category_ids = {category["id"] for category in admin_response.json()["categories"]}
    assert str(category_without_tickets.id) not in category_ids


# delete_question


def test_delete_question_with_answers(client: TestClient):
    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/questions/{global_event_optionnal_question_id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Cannot delete question with answers"


async def test_delete_question(client: TestClient):
    question_without_answers = models_tickets.Question(
        id=uuid.uuid4(),
        event_id=global_event.id,
        question="Test Question to delete",
        answer_type=AnswerType.TEXT,
        price=None,
        required=False,
        disabled=False,
    )
    await add_object_to_db(question_without_answers)

    response = client.delete(
        f"/tickets/admin/events/{global_event.id}/questions/{question_without_answers.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 204

    admin_response = client.get(
        f"/tickets/admin/events/{global_event.id}",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert admin_response.status_code == 200
    question_ids = {question["id"] for question in admin_response.json()["questions"]}
    assert str(question_without_answers.id) not in question_ids


# get_event_tickets


def test_get_event_tickets_with_invalid_event_id(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{uuid.uuid4()}/tickets",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_get_event_tickets_as_non_authorised_seller(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{global_event.id}/tickets",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_get_event_tickets(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{global_event.id}/tickets",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200
    tickets = response.json()
    assert len(tickets) > 0
    assert tickets[0]["event_id"] == str(global_event.id)


# get_event_tickets_csv


def test_get_event_tickets_csv_with_invalid_event_id(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{uuid.uuid4()}/tickets/csv",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Event not found"


def test_get_event_tickets_csv_as_non_authorised_seller(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{global_event.id}/tickets/csv",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_get_event_tickets_csv(client: TestClient):
    response = client.get(
        f"/tickets/admin/events/{global_event.id}/tickets/csv",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200


async def test_get_event_tickets_csv_escapes_formulas(client: TestClient):
    event = await add_event(
        questions=[
            (AnswerType.TEXT, None, False, False),
            (AnswerType.NUMBER, 150, False, False),
        ],
    )
    buyer = await create_user_with_groups(groups=[], name="@name", firstname="+name")
    checkout_id = uuid.uuid4()
    await add_object_to_db(
        models_tickets.Checkout(
            id=checkout_id,
            category_id=event.categories[0].id,
            session_id=event.sessions[0].id,
            event_id=event.id,
            user_id=buyer.id,
            price=1000,
            scanned=False,
            paid=True,
            expiration=datetime.now(tz=UTC),
            answers=[
                models_tickets.Answer(
                    id=uuid.uuid4(),
                    question_id=question.id,
                    checkout_id=checkout_id,
                    answer="=1+1" if question.answer_type == AnswerType.TEXT else "-5",
                )
                for question in event.questions
            ],
        ),
    )

    response = client.get(
        f"/tickets/admin/events/{event.id}/tickets/csv",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )

    assert response.status_code == 200
    # The byte order mark allows Excel to read the file as UTF-8
    assert response.content.startswith(b"\xef\xbb\xbf")
    headers, row = csv.reader(
        StringIO(response.content.decode("utf-8-sig")),
        delimiter=";",
    )
    assert headers[0] == "Ticket ID"
    assert sorted(headers[-2:]) == [
        "Question: Test Question",
        "Question: Test Question (1.50€)",
    ]
    ticket = dict(zip(headers, row, strict=False))
    assert ticket["User Name"] == "'@name"
    assert ticket["User Firstname"] == "'+name"
    assert ticket["Session Name"] == "Session 0"
    # The order of the questions is not guaranteed
    assert sorted(row[-2:]) == ["'=1+1", "-5"]


# check_ticket


def test_check_ticket_with_invalid_ticket_id(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{uuid.uuid4()}/check",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found"


def test_check_ticket_as_non_authorised_seller(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{ticket_sold_out_event.id}/check",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_check_ticket(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{ticket_sold_out_event.id}/check",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200
    checked_ticket = response.json()
    assert checked_ticket["id"] == str(ticket_sold_out_event.id)
    assert checked_ticket["scanned"] is False


# scan_ticket


def test_scan_ticket_with_invalid_ticket_id(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{uuid.uuid4()}/scan",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket not found"


def test_scan_ticket_as_non_authorised_seller(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{ticket_sold_out_event.id}/scan",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_scan_ticket(client: TestClient):
    response = client.post(
        f"/tickets/admin/tickets/{ticket_sold_out_event.id}/scan",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 204

    response = client.post(
        f"/tickets/admin/tickets/{ticket_sold_out_event.id}/scan",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Ticket is already scanned"


# get_events_by_store


def test_get_events_by_store_with_invalid_store_id(client: TestClient):
    response = client.get(
        f"/tickets/admin/store/{uuid.uuid4()}/events",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Store not found"


def test_get_events_by_store(client: TestClient):
    response = client.get(
        f"/tickets/admin/store/{store.id}/events",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200
    assert len(response.json()) > 1


# get_events_by_association


async def test_get_events_by_association_with_no_store(client: TestClient):
    core_association = CoreAssociation(
        id=uuid.uuid4(),
        name="Test Association No Store",
        group_id=GroupType.admin,
    )
    await add_object_to_db(core_association)
    response = client.get(
        f"/tickets/admin/association/{core_association.id}/events",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "No store associated with this association"


def test_get_events_by_association_as_non_authorised_seller(client: TestClient):
    response = client.get(
        f"/tickets/admin/association/{core_association.id}/events",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert response.status_code == 403
    assert (
        response.json()["detail"] == "User is not authorized to manage store's events"
    )


def test_get_events_by_association(client: TestClient):
    response = client.get(
        f"/tickets/admin/association/{core_association.id}/events",
        headers={"Authorization": f"Bearer {seller_can_manage_event_user_token}"},
    )
    assert response.status_code == 200
    assert len(response.json()) > 1
