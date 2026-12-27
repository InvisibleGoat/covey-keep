"""alerts: the devices, what each person chose, the muted chats, and what waits to be sent

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-26

Phase CK-119 - alerts (decisions/2026-12-26-alerts.md; database-schema decision
64). EXPAND-ONLY: one enum and six tables; no table that stood before gains or
loses a column. NOTHING IS BACKFILLED: nobody has asked for an alert, nobody
has chosen anything, and what happened before this is told to no one.

alert_kind   ENUM message, photo, invitation, request, admitted

alert_devices   a device that asked for alerts, and the sign-in on it
    id PK, person_id FK people, session_id FK sessions ON DELETE CASCADE UNIQUE,
    address text UNIQUE, p256dh text, auth text, shows_words boolean DEFAULT
    false, failures smallint DEFAULT 0, retry_at timestamptz NULL, created_at,
    seen_at timestamptz DEFAULT now()
    The address and its keys are a CREDENTIAL (never logged, in no answer).

alert_settings   what a person chose, on every device; no row is every kind on
    person_id PK FK people, messages, photos, invitations, requests boolean
    DEFAULT true, quiet_from time NULL, quiet_to time NULL
    CHECK ck_alert_settings_quiet_hours_both_or_neither, ck_alert_settings_quiet_hours_differ

chat_mutes   (person_id, gathering_id) PK, both FK; created_at

alert_events   something that happened and may be told of, by one id
    id PK, kind alert_kind, post_id FK posts, media_id FK media,
    join_request_id FK group_join_requests (each ON DELETE CASCADE),
    gathering_id FK gatherings, created_at, due_at, looked smallint DEFAULT 0,
    claimed_at NULL, expires_at
    CHECK ck_alert_events_names_its_one_subject: each kind names its own
    subject and no other. NO PERSON AND NO WORD, by design.

alert_settled   (event_id, device_id) PK, both ON DELETE CASCADE
    An event done with for one device while it waits for another.

alert_holds   (device_id, gathering_id) PK; through_at, through_id, until
    After an alert from a chat, what holds the next one: ten minutes, or until
    that much has been read.

The CHECK names labels of a type CREATED here, never one added by ALTER TYPE,
so the suite's one transaction may name them (the CK-71 Gotcha).

SAFE UNDER THE RENDER PRE-DEPLOY ORDERING. The CK-118 instance serving during
the pre-deploy window names none of the six and writes no event: what happens
in those minutes alerts nobody, accepted (the kickoff). A worker started
before the migration reads no table and tries again. A rollback of the code
alone leaves the tables unread; deleting an account would then meet
alert_devices, alert_settings and chat_mutes, whose people rows are KEPT, so
nothing refuses it - but the device rows would outlast it, so a rollback past
this phase downgrades the migration too.

THE DOWNGRADE drops all of it. Every device would ask again.

DATA-HANDLING: addresses of devices, what people chose to hear, and ids of
what happened. No name, no word; nothing logged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0047'
down_revision: Union[str, Sequence[str], None] = '0046'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ALERT_KIND = postgresql.ENUM(
    'message', 'photo', 'invitation', 'request', 'admitted', name='alert_kind', create_type=False
)


def _uuid_pk() -> sa.Column:
    return sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False)


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)


def upgrade() -> None:
    """Upgrade schema."""
    ALERT_KIND.create(op.get_bind(), checkfirst=False)
    op.create_table(
        'alert_devices',
        _uuid_pk(),
        sa.Column('person_id', sa.Uuid(), nullable=False),
        sa.Column('session_id', sa.Uuid(), nullable=False),
        sa.Column('address', sa.Text(), nullable=False),
        sa.Column('p256dh', sa.Text(), nullable=False),
        sa.Column('auth', sa.Text(), nullable=False),
        sa.Column('shows_words', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('failures', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('retry_at', sa.DateTime(timezone=True), nullable=True),
        _now('created_at'),
        _now('seen_at'),
        sa.ForeignKeyConstraint(['person_id'], ['people.id'], name=op.f('fk_alert_devices_person_id')),
        sa.ForeignKeyConstraint(
            ['session_id'], ['sessions.id'], name=op.f('fk_alert_devices_session_id'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_alert_devices')),
        sa.UniqueConstraint('session_id', name=op.f('uq_alert_devices_session_id')),
        sa.UniqueConstraint('address', name=op.f('uq_alert_devices_address')),
    )
    op.create_index(op.f('ix_alert_devices_person_id'), 'alert_devices', ['person_id'])
    op.create_table(
        'alert_settings',
        sa.Column('person_id', sa.Uuid(), nullable=False),
        *(
            sa.Column(kind, sa.Boolean(), server_default=sa.text('true'), nullable=False)
            for kind in ('messages', 'photos', 'invitations', 'requests')
        ),
        sa.Column('quiet_from', sa.Time(), nullable=True),
        sa.Column('quiet_to', sa.Time(), nullable=True),
        sa.CheckConstraint(
            '(quiet_from IS NULL) = (quiet_to IS NULL)',
            name=op.f('ck_alert_settings_quiet_hours_both_or_neither'),
        ),
        sa.CheckConstraint('quiet_from <> quiet_to', name=op.f('ck_alert_settings_quiet_hours_differ')),
        sa.ForeignKeyConstraint(['person_id'], ['people.id'], name=op.f('fk_alert_settings_person_id')),
        sa.PrimaryKeyConstraint('person_id', name=op.f('pk_alert_settings')),
    )
    op.create_table(
        'chat_mutes',
        sa.Column('person_id', sa.Uuid(), nullable=False),
        sa.Column('gathering_id', sa.Uuid(), nullable=False),
        _now('created_at'),
        sa.ForeignKeyConstraint(['person_id'], ['people.id'], name=op.f('fk_chat_mutes_person_id')),
        sa.ForeignKeyConstraint(['gathering_id'], ['gatherings.id'], name=op.f('fk_chat_mutes_gathering_id')),
        sa.PrimaryKeyConstraint('person_id', 'gathering_id', name=op.f('pk_chat_mutes')),
    )
    op.create_table(
        'alert_events',
        _uuid_pk(),
        sa.Column('kind', ALERT_KIND, nullable=False),
        sa.Column('post_id', sa.Uuid(), nullable=True),
        sa.Column('media_id', sa.Uuid(), nullable=True),
        sa.Column('gathering_id', sa.Uuid(), nullable=True),
        sa.Column('join_request_id', sa.Uuid(), nullable=True),
        _now('created_at'),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('looked', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
        sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(post_id IS NOT NULL) = (kind = 'message')"
            " AND (media_id IS NOT NULL) = (kind = 'photo')"
            " AND (gathering_id IS NOT NULL) = (kind = 'invitation')"
            " AND (join_request_id IS NOT NULL) = (kind IN ('request', 'admitted'))",
            name=op.f('ck_alert_events_names_its_one_subject'),
        ),
        sa.ForeignKeyConstraint(
            ['post_id'], ['posts.id'], name=op.f('fk_alert_events_post_id'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['media_id'], ['media.id'], name=op.f('fk_alert_events_media_id'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(['gathering_id'], ['gatherings.id'], name=op.f('fk_alert_events_gathering_id')),
        sa.ForeignKeyConstraint(
            ['join_request_id'],
            ['group_join_requests.id'],
            name=op.f('fk_alert_events_join_request_id'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_alert_events')),
    )
    for column in ('post_id', 'media_id', 'join_request_id', 'due_at', 'expires_at'):
        op.create_index(op.f(f'ix_alert_events_{column}'), 'alert_events', [column])
    op.create_table(
        'alert_settled',
        sa.Column('event_id', sa.Uuid(), nullable=False),
        sa.Column('device_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ['event_id'], ['alert_events.id'], name=op.f('fk_alert_settled_event_id'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['device_id'], ['alert_devices.id'], name=op.f('fk_alert_settled_device_id'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('event_id', 'device_id', name=op.f('pk_alert_settled')),
    )
    op.create_index(op.f('ix_alert_settled_device_id'), 'alert_settled', ['device_id'])
    op.create_table(
        'alert_holds',
        sa.Column('device_id', sa.Uuid(), nullable=False),
        sa.Column('gathering_id', sa.Uuid(), nullable=False),
        sa.Column('through_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('through_id', sa.Uuid(), nullable=False),
        sa.Column('until', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['device_id'], ['alert_devices.id'], name=op.f('fk_alert_holds_device_id'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(['gathering_id'], ['gatherings.id'], name=op.f('fk_alert_holds_gathering_id')),
        sa.PrimaryKeyConstraint('device_id', 'gathering_id', name=op.f('pk_alert_holds')),
    )
    op.create_index(op.f('ix_alert_holds_until'), 'alert_holds', ['until'])


def downgrade() -> None:
    """Downgrade schema - what the upgrade made, in reverse."""
    for table in ('alert_holds', 'alert_settled', 'alert_events', 'chat_mutes', 'alert_settings', 'alert_devices'):
        op.drop_table(table)
    ALERT_KIND.drop(op.get_bind(), checkfirst=False)
