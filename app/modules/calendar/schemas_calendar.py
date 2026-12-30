from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, field_validator, model_validator

from app.core.associations.schemas_associations import Association
from app.modules.calendar.types_calendar import Decision
from app.utils import validators


# Schema de base. Contiens toutes les données communes à tous les schemas
class EventBase(BaseModel):
    name: str
    start: datetime
    end: datetime
    all_day: bool
    location: str
    description: str | None = None
    recurrence_rule: str | None = None

    ticket_url_opening: datetime | None = None

    notification: bool

    association_id: UUID


class EventBaseCreation(EventBase):
    # These checks should not be added to `EventBase`, which is also used to return existing events
    name: validators.NonEmptyStr
    start: AwareDatetime
    end: AwareDatetime
    ticket_url_opening: AwareDatetime | None = None

    ticket_url: str | None = None
    ticket_event_id: UUID | None = None

    _optional_http_url = field_validator("ticket_url")(validators.optional_http_url)

    @model_validator(mode="after")
    def check_dates(self):
        if self.end < self.start:
            raise ValueError("The end date must not be before the start date")  # noqa: TRY003
        return self

    @model_validator(mode="after")
    def check_ticket(self):
        # If ticket_event_id is provided, we ignore the validations on ticket_url
        if self.ticket_event_id:
            if self.ticket_url or self.ticket_url_opening:
                raise ValueError(  # noqa: TRY003
                    "ticket_url and ticket_url_opening should not be provided when ticket_event_id is provided",
                )
            return self

        if (self.ticket_url_opening and not self.ticket_url) or (
            self.ticket_url and not self.ticket_url_opening
        ):
            raise ValueError(  # noqa: TRY003
                "ticket_url and ticket_url_opening must be provided together",
            )

        return self


class EventComplete(EventBase):
    id: UUID
    association: Association
    decision: Decision


class EventCompleteTicketUrl(EventComplete):
    ticket_url: str | None = None
    ticket_event_id: UUID | None = None


class EventTicketUrl(BaseModel):
    ticket_url: str


class EventEdit(BaseModel):
    name: validators.NonEmptyStr | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    all_day: bool | None = None
    location: str | None = None
    description: str | None = None
    recurrence_rule: str | None = None
    ticket_url_opening: AwareDatetime | None = None
    ticket_url: str | None = None
    ticket_event_id: UUID | None = None
    notification: bool | None = None

    # The endpoint checks that `ticket_url` is a link, only if it was changed
    _empty_text_to_none = field_validator("ticket_url")(validators.empty_text_to_none)
    _not_null = field_validator(
        "name",
        "start",
        "end",
        "all_day",
        "location",
        "notification",
    )(validators.not_null)


class IcalSecret(BaseModel):
    secret: str
