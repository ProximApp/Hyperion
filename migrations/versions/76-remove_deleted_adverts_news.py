"""Remove the feed news of deleted adverts

Create Date: 2026-12-30 16:00:00.000000
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pytest_alembic import MigrationContext

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4c1f7a9e2b63"
down_revision: str | None = "8d31d25f0133"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Deleting an advert used to leave its news in the feed
    op.execute(
        """
        DELETE FROM feed_news
        WHERE news_related_module_root = 'advert'
        AND NOT EXISTS (
            SELECT 1 FROM advert_adverts
            WHERE advert_adverts.id = feed_news.news_related_module_object_id
        )
        """,
    )


def downgrade() -> None:
    # The removed news can not be restored
    pass


group_id = str(uuid.uuid4())
association_id = uuid.uuid4()
advert_id = uuid.uuid4()
advert_news_id = uuid.uuid4()
deleted_advert_news_id = uuid.uuid4()
event_news_id = uuid.uuid4()


def pre_test_upgrade(
    alembic_runner: "MigrationContext",
    alembic_connection: sa.Connection,
) -> None:
    alembic_runner.insert_into(
        "core_group",
        [{"id": group_id, "name": "Group of migration 76"}],
    )
    alembic_runner.insert_into(
        "associations_associations",
        [
            {
                "id": association_id,
                "name": "Association of migration 76",
                "group_id": group_id,
            },
        ],
    )
    alembic_runner.insert_into(
        "advert_adverts",
        [
            {
                "id": advert_id,
                "advertiser_id": association_id,
                "title": "Advert",
                "content": "Content",
                "date": datetime.now(UTC),
                "post_to_feed": True,
                "notification": False,
            },
        ],
    )
    alembic_runner.insert_into(
        "feed_news",
        [
            {
                "id": news_id,
                "title": "News",
                "start": datetime.now(UTC),
                "entity": "Association",
                "news_related_module_root": module,
                "news_related_module_object_id": object_id,
                "module": module,
                "module_object_id": object_id,
                "image_directory": "test",
                "image_id": object_id,
                "status": "PUBLISHED",
            }
            for news_id, module, object_id in (
                (advert_news_id, "advert", advert_id),
                (deleted_advert_news_id, "advert", uuid.uuid4()),
                (event_news_id, "event", uuid.uuid4()),
            )
        ],
    )


def test_upgrade(
    alembic_runner: "MigrationContext",
    alembic_connection: sa.Connection,
) -> None:
    news_ids = {
        str(row.id)
        for row in alembic_connection.execute(sa.text("SELECT id FROM feed_news"))
    }
    assert str(advert_news_id) in news_ids
    assert str(event_news_id) in news_ids
    assert str(deleted_advert_news_id) not in news_ids
