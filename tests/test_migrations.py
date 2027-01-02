"""Every migration round-trips, and the models match what the migrations make
(SPEC.md sections 10 and 16; KICKOFF.md K0 step 7).

- Upgrade, downgrade, upgrade, on an empty database and on one holding a row
  in every table, leaves the same catalog: columns with their types,
  nullability and defaults, indexes, constraints, types, functions,
  sequences, triggers, views and the seeded rows.
- Each revision steps down and back up on its own (the stairway).
- After the upgrade, and again after a second one, the models and the
  database agree, compared as `alembic check` compares them.
- The kernel's first revision is labelled `kernel`. Each module's first
  revision is labelled with its id and depends on the kernel.
- The catalog itself sees each kind of change a bad downgrade could leave.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import column, inspect, select, text
from sqlalchemy import table as table_
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from harness import migrations
from harness.layout import KERNEL, module_dirs
from harness.migrations import config, downgrade
from harness.models import load_all
from kernel.db import Base, async_database_url


def upgrade(url: str, target: str = "heads") -> None:
    """Every revision, a destructive one too (decision 0049): each test's
    database is thrown away after, and the stairway steps each one down and up."""
    migrations.upgrade(url, target, confirm_destructive=True)


async def _sync(url: str, work: Any) -> Any:
    engine = create_async_engine(async_database_url(url))
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(work)
    finally:
        await engine.dispose()


_CATALOG = {
    "columns": """
        SELECT table_name, column_name, data_type, udt_name, is_nullable,
               column_default, character_maximum_length, numeric_precision
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name <> 'alembic_version'""",
    "indexes": """
        SELECT tablename, indexname, indexdef FROM pg_indexes
        WHERE schemaname = 'public' AND tablename <> 'alembic_version'""",
    "constraints": """
        SELECT c.relname, con.conname, con.contype, pg_get_constraintdef(con.oid)
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname <> 'alembic_version'""",
    "types": """
        SELECT t.typname, t.typtype,
               (SELECT string_agg(e.enumlabel, ',' ORDER BY e.enumsortorder)
                FROM pg_enum e WHERE e.enumtypid = t.oid)
        FROM pg_type t
        JOIN pg_namespace n ON n.oid = t.typnamespace
        LEFT JOIN pg_class c ON c.oid = t.typrelid
        WHERE n.nspname = 'public'
          AND (t.typtype IN ('e', 'd', 'r', 'm') OR (t.typtype = 'c' AND c.relkind = 'c'))""",
    "functions": """
        SELECT p.proname, pg_get_function_identity_arguments(p.oid), md5(p.prosrc)
        FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'""",
    "sequences": """
        SELECT sequencename, data_type, start_value, increment_by FROM pg_sequences
        WHERE schemaname = 'public'""",
    "triggers": """
        SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid)
        FROM pg_trigger t
        JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND NOT t.tgisinternal""",
    "views": "SELECT viewname, definition FROM pg_views WHERE schemaname = 'public'",
    "extensions": "SELECT extname FROM pg_extension WHERE extname <> 'plpgsql'",
}
#: Column types left out of the rows: they differ on every upgrade.
_MOMENTS = {"timestamp with time zone", "timestamp without time zone", "date"}


def _catalog(connection: Connection) -> dict[str, Any]:
    """Everything a migration makes, and the rows in every table."""
    found: dict[str, Any] = {
        name: sorted(tuple(map(str, row)) for row in connection.execute(text(query)))
        for name, query in _CATALOG.items()
    }
    rows: dict[str, list[tuple[str, ...]]] = {}
    for table in sorted(inspect(connection).get_table_names()):
        if table == "alembic_version":
            continue
        columns = [
            column["name"]
            for column in inspect(connection).get_columns(table)
            if str(column["type"]).lower() not in _MOMENTS
            and not str(column["type"]).upper().startswith("TIMESTAMP")
        ]
        query = select(*(column(name) for name in columns)).select_from(table_(table))
        rows[table] = sorted(tuple(map(str, row)) for row in connection.execute(query))
    found["rows"] = rows
    return found


def _empty(connection: Connection) -> bool:
    found = _catalog(connection)
    return not found.pop("rows") and not any(found.values())


def _drift(connection: Connection) -> list[Any]:
    """`alembic check`, with the options the environment uses (env.py)."""
    load_all()
    context = MigrationContext.configure(
        connection, opts={"compare_type": True, "compare_server_default": True}
    )
    return list(compare_metadata(context, Base.metadata))


USER = uuid.UUID(int=1)
_SEED = [
    "INSERT INTO auth_user (id, email, email_normal, password_hash) "
    "VALUES (:user, 'Ana@Site.test', 'ana@site.test', 'x')",
    "INSERT INTO auth_role (id, name) VALUES ('writer', 'Writer')",
    "INSERT INTO auth_role_permission (role_id, permission) VALUES ('writer', 'blog.write')",
    "INSERT INTO auth_user_role (user_id, role_id, granted_by_id) VALUES (:user, 'writer', :user)",
    "INSERT INTO auth_permission_override (id, user_id, permission, resource_type, resource_id, "
    "effect) VALUES (gen_random_uuid(), :user, 'blog.edit', 'post', '1', 'deny')",
    "INSERT INTO auth_identity (id, user_id, provider, subject) "
    "VALUES (gen_random_uuid(), :user, 'github', '42')",
    "INSERT INTO auth_passkey (id, user_id, credential_id, public_key, name) "
    "VALUES (gen_random_uuid(), :user, '\\x01', '\\x02', 'Laptop')",
    "INSERT INTO auth_totp (user_id, secret_sealed) VALUES (:user, 'sealed')",
    "INSERT INTO auth_recovery_code (id, user_id, code_hash) "
    "VALUES (gen_random_uuid(), :user, 'h1')",
    "INSERT INTO auth_session (id, user_id, token_hash, epoch, role_version, started_at, "
    "last_seen_at, expires_at, authenticated_at) "
    "VALUES (gen_random_uuid(), :user, 's1', 0, 0, now(), now(), now(), now())",
    "INSERT INTO auth_token (id, purpose, token_hash, email_normal, created_at, expires_at) "
    "VALUES (gen_random_uuid(), 'sign_in_code', 't1', 'ana@site.test', now(), now())",
    "INSERT INTO auth_api_key (id, key_id, mode, user_id, name, secret_hash) "
    "VALUES (gen_random_uuid(), 'k1', 'live', :user, 'CI', 'h')",
    "INSERT INTO kernel_audit_event (actor_id, action, result, ip, target_type, target_id) "
    "VALUES (:user, 'x', 'ok', '203.0.113.9', 'blog.post', '7')",
    "INSERT INTO kernel_module_state (module_id, enabled, updated_by_id) VALUES ('blog', false, :user)",
    "INSERT INTO kernel_setting (module_id, version, updated_by_id) VALUES ('blog', 1, :user)",
    "INSERT INTO kernel_setting_version (id, module_id, number, values, changed, via, saved_by_id) "
    "VALUES (gen_random_uuid(), 'blog', 1, '{}', '[]', 'form', :user)",
    "INSERT INTO kernel_job (id, name, module, key, run_at) "
    "VALUES (gen_random_uuid(), 'blog.send_digest', 'blog', 'week-47', now())",
    "INSERT INTO kernel_job_schedule (name, last_slot) VALUES ('blog.publish_scheduled', now())",
    "INSERT INTO kernel_notification (id, user_id, key, title, link) "
    "VALUES (gen_random_uuid(), :user, 'blog.reply', 'Ben replied', '/blog/1')",
    "INSERT INTO kernel_notification_preference (user_id, key, in_site, email) "
    "VALUES (:user, 'blog.reply', true, false)",
    "INSERT INTO kernel_moderation_case (id, target_type, target_id, source, author_id, excerpt, "
    "opened_at, last_report_at) VALUES ('00000000-0000-0000-0000-000000000002', "
    "'comments.comment', '9', 'report', :user, 'Buy now', now(), now())",
    "INSERT INTO kernel_moderation_report (case_id, reporter_id, reason, at) "
    "VALUES ('00000000-0000-0000-0000-000000000002', :user, 'spam', now())",
    "INSERT INTO kernel_vocabulary (id, key, label, hierarchical) "
    "VALUES ('00000000-0000-0000-0000-000000000003', 'topics', 'Topics', true)",
    "INSERT INTO kernel_term (id, vocabulary_id, parent_id, slug, label) VALUES "
    "('00000000-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000003', NULL, "
    "'music', 'Music'), ('00000000-0000-0000-0000-000000000005', "
    "'00000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000004', 'jazz', 'Jazz')",
    "INSERT INTO kernel_term_link (term_id, content_type, content_id) "
    "VALUES ('00000000-0000-0000-0000-000000000005', 'blog.post', gen_random_uuid())",
    "INSERT INTO kernel_search_document (content_type, content_id, title, body, path, language, "
    "updated_at) VALUES ('blog.post', gen_random_uuid(), 'Jazz', 'Mixing jazz', '/blog/jazz', "
    "'english', now())",
    "INSERT INTO kernel_export (id, user_id, status, storage_key, created_at, expires_at) "
    "VALUES (gen_random_uuid(), :user, 'ready', 'kernel/exports/x.zip', now(), "
    "now() + interval '7 days')",
    "INSERT INTO kernel_writing_style (id, version, name, description, voice_rules, avoid, samples, "
    "created_by_id, updated_by_id, created_at, updated_at) VALUES (gen_random_uuid(), 1, 'Warm', "
    "'Friendly and plain', '- Short sentences', 'delve', ARRAY['We make music.'], :user, :user, "
    "now(), now())",
    "INSERT INTO kernel_upload (id, module, key, content_type, size, public, uploaded_by, "
    "created_at, expires_at) VALUES (gen_random_uuid(), 'media', 'media/videos/x.mp4', "
    "'video/mp4', 524288000, true, :user, now(), now() + interval '1 day')",
    "INSERT INTO kernel_revision (id, type, thing_id, number, title, fields, live, owner_id, by_id, "
    "began_at, at) VALUES (gen_random_uuid(), 'blog.post', "
    "'00000000-0000-0000-0000-0000000000a1', 1, 'A post', "
    '\'{"title": "A post", "body": "Words"}\', true, :user, :user, now(), now())',
    "INSERT INTO kernel_trash (id, type, thing_id, title, fields, aside, holds, live, owner_id, "
    "by_id, at, until) VALUES (gen_random_uuid(), 'blog.post', "
    "'00000000-0000-0000-0000-0000000000a2', 'A post', '{\"title\": \"A post\"}', '{}', "
    "ARRAY['blog.post:00000000-0000-0000-0000-0000000000a2'], false, :user, :user, now(), "
    "now() + interval '30 days')",
    "INSERT INTO media_image (id, version, file_version, content_type, sha256, width, height, "
    "bytes, filename, "
    "alt, uploaded_by, created_at, updated_at) VALUES ('00000000-0000-0000-0000-000000000006', 1, 1, "
    "'image/png', repeat('a', 64), 640, 480, 1000, 'photo.png', 'A photo', :user, now(), now())",
    "INSERT INTO media_use (id, image_id, owner, label, link, created_at) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-000000000006', 'blog.post:1', 'A post', "
    "'/admin/blog/1', now())",
    "INSERT INTO media_video (id, version, key, content_type, bytes, duration_ms, width, height, "
    "filename, title, poster_image_id, frame_version, captions_key, youtube_url, youtube_id, "
    "uploaded_by, created_at, updated_at) VALUES ('00000000-0000-0000-0000-0000000000e1', 1, "
    "'media/videos/00000000-0000-0000-0000-0000000000e1/a.mp4', 'video/mp4', 524288000, 192000, "
    "1920, 1080, 'Live.mp4', 'Live at the Paradise', '00000000-0000-0000-0000-000000000006', 1, "
    "'media/videos/00000000-0000-0000-0000-0000000000e1/b.vtt', "
    "'https://www.youtube.com/watch?v=dQw4w9WgXcQ', 'dQw4w9WgXcQ', :user, now(), now())",
    "INSERT INTO pages_page (id, version, title, address, body, updated_by, created_at, updated_at, "
    "status, published_at) VALUES ('00000000-0000-0000-0000-000000000007', 2, 'About', '/about', "
    "'## Who we are', :user, now(), now(), 'published', now())",
    "INSERT INTO pages_move (address, page_id, created_at) VALUES "
    "('/about-us', '00000000-0000-0000-0000-000000000007', now())",
    "INSERT INTO blog_post (id, version, title, slug, summary, body, cover_id, author_id, "
    "created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-000000000008', 1, 'Ten years', 'ten-years', 'A decade', "
    "'## Then', '00000000-0000-0000-0000-000000000006', :user, now(), now(), 'published', now()), "
    "('00000000-0000-0000-0000-000000000009', 1, 'Salt', 'salt', '', 'A poem', NULL, NULL, "
    "now(), now(), 'published', now())",
    "INSERT INTO blog_slug_move (slug, post_id, created_at) VALUES "
    "('ten-years-on', '00000000-0000-0000-0000-000000000008', now())",
    "INSERT INTO blog_post_related (post_id, related_id, position) VALUES "
    "('00000000-0000-0000-0000-000000000008', '00000000-0000-0000-0000-000000000009', 0)",
    "INSERT INTO portfolio_piece (id, version, title, slug, artist_id, year, about, image_id, "
    "video_url, video_id, created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-000000000010', 1, 'Harbour at dusk', 'harbour-at-dusk', :user, "
    "2025, 'Oil on canvas', '00000000-0000-0000-0000-000000000006', "
    "'https://www.youtube.com/watch?v=dQw4w9WgXcQ', 'dQw4w9WgXcQ', now(), now(), 'published', "
    "now())",
    "INSERT INTO episodes_episode (id, version, title, slug, video_id, date, summary, about_type, "
    "about_id, image_id, created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-000000000011', 1, 'Banana bread', 'banana-bread', 'dQw4w9WgXcQ', "
    "'2026-12-14', 'One bowl', 'blog.post', '00000000-0000-0000-0000-000000000008', "
    "'00000000-0000-0000-0000-000000000006', now(), now(), 'published', now())",
    "INSERT INTO galleries_album (id, version, title, slug, date, place, credit, about, cover_id, "
    "created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-000000000031', 1, 'Open day', 'open-day', '2026-07-04', "
    "'The north field', 'Sam', 'Four hundred people', '00000000-0000-0000-0000-000000000032', "
    "now(), now(), 'published', now())",
    "INSERT INTO galleries_photo (id, album_id, image_id, caption, position, created_at) VALUES "
    "('00000000-0000-0000-0000-000000000032', '00000000-0000-0000-0000-000000000031', "
    "'00000000-0000-0000-0000-000000000006', 'The gate', 1, now())",
    "INSERT INTO nutrition_facts_panel (id, version, about_type, about_id, serving, sources, "
    "amounts, created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-000000000012', 1, 'blog.post', "
    "'00000000-0000-0000-0000-000000000008', '1 slice (55 g)', "
    '\'[{"kind": "lab", "name": "A lab", "url": null, "date": null}]\', '
    '\'{"calories": {"amount": 230, "estimated": true}}\', now(), now(), \'published\', now())',
    "INSERT INTO review_requests_request (id, name, email, email_normal, about, done_on, state, "
    "due_on, asked_at, remind_on, message_id, source, key, created_by, created_at, updated_at) "
    "VALUES ('00000000-0000-0000-0000-000000000033', 'Dana', 'Dana@example.com', "
    "'dana@example.com', 'Kitchen repaint', '2026-12-14', 'asked', '2026-12-17', now(), "
    "'2026-12-24', '<one@site.test>', 'booking', '7', :user, now(), now())",
    "INSERT INTO review_requests_stopped (id, email_normal, why, since) VALUES "
    "('00000000-0000-0000-0000-000000000034', 'sam@example.com', 'asked', now())",
    "INSERT INTO swap_picker_picker (id, place, version, title, lead, created_at, updated_at, "
    "status, published_at) VALUES ('00000000-0000-0000-0000-000000000022', 'base', 1, "
    "'Pick your base', '', now(), now(), 'published', now())",
    "INSERT INTO swap_picker_choice (id, picker_id, position, name, image_id, notes, "
    "allergens_heading, allergens) VALUES (gen_random_uuid(), "
    "'00000000-0000-0000-0000-000000000022', 0, 'Oat base', "
    "'00000000-0000-0000-0000-000000000006', "
    '\'[{"heading": "", "text": "Chewier."}]\', \'Allergens\', \'Contains oats.\')',
    "INSERT INTO docs_page (id, address, digest, changed_at) VALUES "
    "(gen_random_uuid(), '/docs/install', 'a1', now())",
    "INSERT INTO contact_message (id, received_at, name, email, email_normal, topic, topic_label, "
    "message, wants_news, status, held_reason, status_at, notified_at, user_id) VALUES "
    "(gen_random_uuid(), now(), 'Rae', 'Rae@example.com', 'rae@example.com', 'work', "
    "'Working together', 'Can you play?', true, 'spam', 'links', now(), NULL, :user)",
    "INSERT INTO campaigns_subscriber (id, email, email_normal, name, source, status, token_hash, "
    "token_sealed, confirm_sent_at, confirmed_at, unsubscribed_at, created_at, user_id) VALUES "
    "('00000000-0000-0000-0000-00000000000a', 'Rae@example.com', 'rae@example.com', 'Rae', "
    "'form', 'subscribed', repeat('a', 64), 'sealed', now(), now(), NULL, now(), :user)",
    "INSERT INTO campaigns_set_aside (email_normal, why, detail, since) VALUES "
    "('gone@example.com', 'bounced', 'address: 5.1.1', now())",
    "INSERT INTO campaigns_email (id, version, kind, subject, preview, body, status, send_at, "
    "started_at, sent_at, sent_to, post_id, created_by, created_at, updated_at) VALUES "
    "('00000000-0000-0000-0000-00000000000b', 1, 'newsletter', 'News', '', 'Words', 'sent', "
    "now(), now(), now(), 1, NULL, :user, now(), now())",
    "INSERT INTO campaigns_delivery (id, email_id, subscriber_id, email_normal, queued_at) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-00000000000b', "
    "'00000000-0000-0000-0000-00000000000a', 'rae@example.com', now())",
    "INSERT INTO campaigns_webhook_seen (id, seen_at) VALUES ('resend:msg_1', now())",
    "INSERT INTO campaigns_hold (id, copied_at, since) VALUES (1, now(), now())",
    "INSERT INTO discography_release (id, version, kind, title, slug, year, artist_line, "
    "cover_id, created_at, updated_at, status, published_at) VALUES "
    "('00000000-0000-0000-0000-00000000000c', 1, 'album', 'Catalyst', 'catalyst', 2026, "
    "'petro and J Tone', '00000000-0000-0000-0000-000000000006', now(), now(), 'published', now())",
    "INSERT INTO discography_track (id, version, release_id, position, title, slug, "
    "soundcloud_url, soundcloud_kind, duration_ms, peaks, audio_state, created_at, updated_at) "
    "VALUES ('00000000-0000-0000-0000-00000000000d', 1, '00000000-0000-0000-0000-00000000000c', "
    "0, 'Catalyst (full album)', 'catalyst-full-album', "
    "'https://soundcloud.com/petrodestroys/sets/catalyst', 'set', 2400000, '[0, 255]', 'none', "
    "now(), now())",
    "INSERT INTO discography_person (id, version, name, profile, created_at, updated_at) VALUES "
    "('00000000-0000-0000-0000-00000000000e', 1, 'Rob Beaton', 'not_member', now(), now())",
    "INSERT INTO discography_credit (id, person_id, role_id, release_id, track_id, position) "
    "SELECT gen_random_uuid(), '00000000-0000-0000-0000-00000000000e', id, "
    "'00000000-0000-0000-0000-00000000000c', NULL, 0 FROM discography_role "
    "WHERE name = 'Mastered by'",
    "INSERT INTO discography_link (id, release_id, platform, url, position) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-00000000000c', 'soundcloud', "
    "'https://soundcloud.com/petrodestroys/sets/catalyst', 0), "
    "(gen_random_uuid(), NULL, 'spotify', 'https://open.spotify.com/artist/1', 0)",
    "INSERT INTO discography_move (old_path, release_id, track_id, created_at) VALUES "
    "('catalyst-ep', '00000000-0000-0000-0000-00000000000c', NULL, now())",
    "INSERT INTO audio_player_salt (day, salt) VALUES ('2026-11-24', decode(repeat('ab', 32), 'hex'))",
    "INSERT INTO audio_player_play (day, source, item_id, listener) VALUES "
    "('2026-11-24', 'discography.track', '00000000-0000-0000-0000-00000000000d', repeat('f', 64))",
    "INSERT INTO audio_player_play_daily (source, item_id, day, plays) VALUES "
    "('discography.track', '00000000-0000-0000-0000-00000000000d', '2026-11-24', 1)",
    "INSERT INTO social_channel (id, name, service, descriptor, position, listed_at) VALUES "
    "('ch-x', '@site', 'twitter', 'Profile', 0, now())",
    "INSERT INTO social_share (id, content_type, content_id, admin_path, channel_id, "
    "channel_name, service, text, link, mode, state, buffer_post_id, sent_by_id, sent_by_name, "
    "created_at, updated_at) VALUES (gen_random_uuid(), 'blog.post', "
    "'00000000-0000-0000-0000-00000000000f', '/admin/blog/x', 'ch-x', '@site (Profile)', "
    "'twitter', 'Words', 'https://site.test/blog/x', 'queue', 'queued', 'post-1', :user, 'Rae', "
    "now(), now())",
    "INSERT INTO featured_slot (key, label, accepts, kinds, on_dashboard, position, version, "
    "created_at, updated_at) VALUES ('spotlight', 'Spotlight', "
    '\'["discography.track", "youtube"]\', \'[{"key": "music-video", "label": "Music video"}]\', '
    "true, 0, 1, now(), now())",
    "INSERT INTO featured_placement (id, slot_key, position, ref_type, ref_id, url, video_id, "
    "title, kind, starts_at, ends_at, created_at, updated_at) VALUES "
    "(gen_random_uuid(), 'spotlight', 0, 'discography.track', "
    "'00000000-0000-0000-0000-00000000000d', NULL, NULL, NULL, 'music-video', now(), NULL, now(), "
    "now()), "
    "(gen_random_uuid(), 'spotlight', 1, NULL, NULL, 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', "
    "'dQw4w9WgXcQ', 'Hook It Up', 'music-video', NULL, NULL, now(), now())",
    "INSERT INTO reactions_reaction (id, target_type, target_id, user_id, key) VALUES "
    "(gen_random_uuid(), 'blog.post', '00000000-0000-0000-0000-00000000000f', :user, 'fire')",
    "INSERT INTO comments_guest (id, email, email_normal) VALUES "
    "('00000000-0000-0000-0000-0000000000c1', 'ama@example.test', 'ama@example.test')",
    "INSERT INTO comments_comment (id, target_type, target_id, parent_id, author_id, guest_id, "
    "guest_name, body, html, status, reason) VALUES "
    "(gen_random_uuid(), 'blog.post', '00000000-0000-0000-0000-00000000000f', NULL, NULL, "
    "'00000000-0000-0000-0000-0000000000c1', 'Ama', 'Loved it.', '<p>Loved it.</p>', 'waiting', 'guest')",
    "INSERT INTO roster_profile (id, version, name, slug, line, bio, badge, photo_id, links, "
    "user_id, shown, on_ring, position, created_at, updated_at) VALUES "
    "('00000000-0000-0000-0000-0000000000d1', 1, 'J Tone', 'j-tone', 'MC and producer', "
    "'In my own words.', 'Solo work', '00000000-0000-0000-0000-000000000006', "
    "'[\"https://soundcloud.com/j-tone\"]', :user, true, true, 0, now(), now())",
    "INSERT INTO roster_work (profile_id, position, ref_type, ref_id) VALUES "
    "('00000000-0000-0000-0000-0000000000d1', 0, 'discography.release', "
    "'00000000-0000-0000-0000-00000000000c')",
    "INSERT INTO roster_slug_move (slug, profile_id, created_at) VALUES "
    "('jtone', '00000000-0000-0000-0000-0000000000d1', now())",
    "INSERT INTO dishes_dish (id, version, name, slug, tagline, summary, allergens, image_id, "
    "blink_image_id, color, home, position, signed_off_by, signed_off_at, created_at, updated_at, "
    "status, published_at) VALUES ('00000000-0000-0000-0000-0000000000d5', 1, 'Tomato tart', "
    "'tomato-tart', 'Late summer, on a plate.', 'A crisp open tart.', 'Contains wheat and milk.', "
    "'00000000-0000-0000-0000-000000000006', '00000000-0000-0000-0000-000000000006', 'mint', "
    "'wide', 0, :user, now(), now(), now(), 'published', now())",
    "INSERT INTO dishes_part (dish_id, position, name, job, render) VALUES "
    "('00000000-0000-0000-0000-0000000000d5', 0, 'Rye crust', 'Stays crisp', 'crust')",
    "INSERT INTO dishes_version (id, dish_id, position, name, change) VALUES "
    "('00000000-0000-0000-0000-0000000000d6', '00000000-0000-0000-0000-0000000000d5', 0, "
    "'Dairy-free', 'Almond cheese instead')",
    "INSERT INTO community_channel (id, slug, topic, position, read, post, read_roles, "
    "post_roles, slow_seconds, announces) VALUES ('00000000-0000-0000-0000-0000000000e1', "
    "'general', 'Talk about anything', 0, 'roles', 'roles', '{artist}', '{artist}', 30, "
    "'{blog.post}')",
    "INSERT INTO community_message (id, channel_id, author_id, body, reply_to_id, thread_id, "
    "ref_type, ref_id, status, reason, created_at, edited_at) VALUES "
    "('00000000-0000-0000-0000-0000000000e2', '00000000-0000-0000-0000-0000000000e1', :user, "
    "'Hi <@00000000-0000-0000-0000-000000000001>', NULL, NULL, NULL, NULL, 'held', 'repeat', "
    "now(), now()), "
    "(gen_random_uuid(), '00000000-0000-0000-0000-0000000000e1', NULL, NULL, NULL, NULL, "
    "'blog.post', '00000000-0000-0000-0000-00000000000f', 'shown', NULL, now(), NULL), "
    "(gen_random_uuid(), '00000000-0000-0000-0000-0000000000e1', :user, 'In the thread', "
    "'00000000-0000-0000-0000-0000000000e2', '00000000-0000-0000-0000-0000000000e2', NULL, NULL, "
    "'shown', NULL, now(), NULL)",
    "INSERT INTO community_last_post (channel_id, user_id, posted_at) VALUES "
    "('00000000-0000-0000-0000-0000000000e1', :user, now())",
    "INSERT INTO community_presence (user_id, seen_at) VALUES (:user, now())",
    "INSERT INTO community_channel_read (channel_id, user_id, read_at) VALUES "
    "('00000000-0000-0000-0000-0000000000e1', :user, now())",
    "INSERT INTO auth_user (id, email, email_normal, password_hash) VALUES "
    "('00000000-0000-0000-0000-0000000000e9', 'Bo@Site.test', 'bo@site.test', 'x')",
    "INSERT INTO community_conversation (id, a_id, b_id, a_read_at, b_read_at, last_at, "
    "created_at) VALUES ('00000000-0000-0000-0000-0000000000ea', :user, "
    "'00000000-0000-0000-0000-0000000000e9', now(), NULL, now(), now())",
    "INSERT INTO community_dm (id, conversation_id, author_id, body, reply_to_id, status, "
    "reason, created_at, edited_at) VALUES ('00000000-0000-0000-0000-0000000000eb', "
    "'00000000-0000-0000-0000-0000000000ea', :user, 'Hello', NULL, 'held', 'repeat', now(), "
    "now()), (gen_random_uuid(), '00000000-0000-0000-0000-0000000000ea', "
    "'00000000-0000-0000-0000-0000000000e9', 'Hi', '00000000-0000-0000-0000-0000000000eb', "
    "'shown', NULL, now(), NULL)",
    "INSERT INTO community_block (blocker_id, blocked_id, created_at) VALUES "
    "(:user, '00000000-0000-0000-0000-0000000000e9', now())",
    "INSERT INTO payments_checkout (id, provider_id, purpose, live, status, currency, subtotal, "
    "shipping, tax, total, payment_ref, user_id, created_at, expires_at, paid_at) VALUES "
    "('00000000-0000-0000-0000-0000000000e1', 'cs_test_1', 'shop.order:1', false, 'paid', 'usd', "
    "1500, 500, 0, 2000, 'pi_test_1', :user, now(), now(), now())",
    "INSERT INTO payments_refund (id, checkout_id, provider_id, amount, status, by, created_at, "
    "settled_at) VALUES (gen_random_uuid(), '00000000-0000-0000-0000-0000000000e1', 're_test_1', "
    "2000, 'succeeded', :user, now(), now())",
    "INSERT INTO payments_dispute (id, checkout_id, provider_id, amount, currency, reason, status, "
    "state, opened_at, heard_at) SELECT gen_random_uuid(), id, 'du_1', 1000, 'usd', 'fraudulent', "
    "'needs_response', 'open', now(), now() FROM payments_checkout",
    "INSERT INTO payments_event (provider_id, type, live, received_at) VALUES "
    "('evt_test_1', 'checkout.session.completed', false, now())",
    "INSERT INTO shop_product (id, version, slug, title, created_at, updated_at, status, "
    "published_at) VALUES ('00000000-0000-0000-0000-0000000000f1', 1, 'night-drive', "
    "'Night Drive', now(), now(), 'published', now())",
    "INSERT INTO shop_variant (id, product_id, label, price, stock, held, delivers, position) "
    "VALUES ('00000000-0000-0000-0000-0000000000f2', '00000000-0000-0000-0000-0000000000f1', "
    "'CD', 1500, 10, 1, '[]', 0)",
    "INSERT INTO shop_product_image (product_id, image_id, position) VALUES "
    "('00000000-0000-0000-0000-0000000000f1', gen_random_uuid(), 0)",
    "INSERT INTO shop_rate (id, label, amount, countries, min_days, max_days, position) VALUES "
    "(gen_random_uuid(), 'Standard', 500, ARRAY['US'], 3, 7, 0)",
    "INSERT INTO shop_order (id, view_hash, status, fulfilment, checkout_id, user_id, email, "
    "live, currency, total, created_at, paid_at) VALUES ('00000000-0000-0000-0000-0000000000f3', "
    "repeat('a', 64), 'paid', 'to_ship', '00000000-0000-0000-0000-0000000000e1', :user, "
    "'ana@site.test', false, 'usd', 2000, now(), now())",
    "INSERT INTO shop_order_key (key_hash, order_id, created_at) VALUES (repeat('b', 64), "
    "'00000000-0000-0000-0000-0000000000f3', now())",
    "INSERT INTO shop_order_line (id, order_id, variant_id, product_title, variant_label, "
    "unit_price, quantity, ships, position) VALUES (gen_random_uuid(), "
    "'00000000-0000-0000-0000-0000000000f3', '00000000-0000-0000-0000-0000000000f2', "
    "'Night Drive', 'CD', 1500, 1, true, 0)",
    "INSERT INTO downloads_file (id, key, title, filename, content_type, bytes, version, "
    "created_by, created_at, updated_at) VALUES ('00000000-0000-0000-0000-0000000000d1', "
    "'downloads/00000000-0000-0000-0000-0000000000d1/0123456789abcdef0123456789abcdef', "
    "'Night Drive (video)', 'night-drive.mp4', 'video/mp4', 1024, 1, :user, now(), now())",
    "INSERT INTO downloads_grant (id, file_id, source, order_number, user_id, email, name, "
    "uses_left, uses, key_hash, created_at) VALUES (gen_random_uuid(), "
    "'00000000-0000-0000-0000-0000000000d1', 'shop.order:00000000-0000-0000-0000-0000000000f3', "
    "1001, :user, 'ana@site.test', 'Ana', 5, 0, repeat('b', 64), now())",
    "INSERT INTO downloads_hold (source, held, as_of) VALUES ('shop.order:1', true, now())",
    "INSERT INTO downloads_refund (source, refunded_at) VALUES "
    "('shop.order:00000000-0000-0000-0000-0000000000f4', now())",
    "INSERT INTO downloads_forgotten (id, user_id, digest, erased_at) VALUES "
    "('00000000-0000-0000-0000-0000000000d5', :user, repeat('c', 64), now())",
    "INSERT INTO download_codes_batch (id, name, note, files, shared, uses, version, created_by, "
    "created_at, updated_at) VALUES ('00000000-0000-0000-0000-0000000000dc', 'Tour CD', '', '[]', "
    "false, 5, 1, :user, now(), now())",
    "INSERT INTO download_codes_code (id, batch_id, number, digest, sealed, places, taken) VALUES "
    "('00000000-0000-0000-0000-0000000000dd', '00000000-0000-0000-0000-0000000000dc', 1, 'x', "
    "'sealed', 1, 1)",
    "INSERT INTO download_codes_claim (id, code_id, user_id, opened_at) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-0000000000dd', :user, now())",
    "INSERT INTO licensing_work (id, version, slug, title, bpm, key, owner_id, created_at, "
    "updated_at, status) VALUES ('00000000-0000-0000-0000-0000000000c1', 1, "
    "'night-drive', 'Night Drive', 92, 'A minor', :user, now(), now(), 'draft')",
    "INSERT INTO licensing_file (id, work_id, format, storage_key, filename, content_type, bytes, "
    "created_at) VALUES (gen_random_uuid(), '00000000-0000-0000-0000-0000000000c1', 'wav', "
    "'licensing/night-drive/wav', 'night-drive.wav', 'audio/wav', 1024, now())",
    "INSERT INTO licensing_price (work_id, tier_key, amount) VALUES "
    "('00000000-0000-0000-0000-0000000000c1', 'exclusive', 60000)",
    "INSERT INTO licensing_split (work_id, position, name, share) VALUES "
    "('00000000-0000-0000-0000-0000000000c1', 0, 'Ada Keys', 100)",
    "INSERT INTO licensing_sale (id, status, checkout_id, back_hash, work_id, tier_id, "
    "template_id, user_id, email, legal_name, artist_name, amount, currency, live, body, "
    "body_hash, terms, accepted_at) SELECT '00000000-0000-0000-0000-0000000000c2', 'issued', "
    "gen_random_uuid(), repeat('d', 64), '00000000-0000-0000-0000-0000000000c1', tier.id, "
    "template.id, :user, 'ana@site.test', 'Ana', 'Ana', 4999, 'usd', false, 'Words', "
    "repeat('e', 64), '{}', now() FROM licensing_tier tier, licensing_template template "
    "WHERE tier.key = 'basic' AND template.key = 'lease'",
    "INSERT INTO licensing_license (id, public_id, sale_id, work_id, work_title, user_id, email, "
    "terms, files, exclusive, body, body_hash, key_hash, status, issued_at) VALUES "
    "(gen_random_uuid(), 'LIC-AAAA-BBBB-CCCC-DDDD', '00000000-0000-0000-0000-0000000000c2', "
    "'00000000-0000-0000-0000-0000000000c1', 'Night Drive', :user, 'ana@site.test', '{}', "
    "ARRAY['wav'], false, 'Words', repeat('e', 64), repeat('f', 64), 'active', now())",
    "INSERT INTO licensing_request (id, work_id, work_title, name, email, use, created_at, "
    "updated_at) VALUES (gen_random_uuid(), '00000000-0000-0000-0000-0000000000c1', "
    "'Night Drive', 'Ana', 'ana@site.test', 'film', now(), now())",
    "INSERT INTO backups_copy (id, name, started_at, state) VALUES (gen_random_uuid(), "
    "'20291229T081500000000Z-0a1b2c3d', now(), 'done')",
    "INSERT INTO backups_file (bucket, key, etag, size, copied_at, stored_as, sha256) VALUES "
    "('private', 'media/ana.png', 'e1', 1024, now(), 'files/private/0a1b/x', repeat('a', 64))",
    "INSERT INTO backups_erased (user_id, erased_at) VALUES (gen_random_uuid(), now())",
    "INSERT INTO backups_health (id, failing_since) VALUES (1, NULL)",
    "INSERT INTO mail_log_mail (id, kind, address, address_normal, state, tries, message_id, "
    "asked_at, ended_at) VALUES (gen_random_uuid(), 'shop.receipt', 'ana@site.test', "
    "'ana@site.test', 'sent', 1, '<1@site.test>', now(), now())",
    "INSERT INTO mail_log_day (day, kind, state, count) VALUES ('2026-11-30', 'shop.receipt', "
    "'sent', 12)",
    "INSERT INTO seo_page (path, owner, owner_name, kind, status, title, says, faults, weight, "
    "looked_at) VALUES ('/about', 'site', 'site', 'page', 200, 'About', 'About', "
    "ARRAY['description'], 40, now())",
    "INSERT INTO seo_picture (id, path, storage_key, says, colours, by_rule, made_at, seen_at) "
    "VALUES (gen_random_uuid(), '/about', 'seo/a.png', 'About', '{}', false, now(), now())",
    "INSERT INTO seo_look (id, looked_at) VALUES (gen_random_uuid(), now())",
    "INSERT INTO link_check_link (id, address, inside, state, why, since) VALUES "
    "('00000000-0000-0000-0000-0000000000d1', 'https://mill.example/', false, 'broken', 'gone', "
    "now())",
    "INSERT INTO link_check_use (link_id, path, kind, says, page_title, owner_name) VALUES "
    "('00000000-0000-0000-0000-0000000000d1', '/about', 'link', 'the mill', 'About', 'site')",
    "INSERT INTO link_check_look (id, looked_at) VALUES (gen_random_uuid(), now())",
    "INSERT INTO chargebacks_case (dispute_id, words) VALUES (gen_random_uuid(), 'It arrived')",
    "INSERT INTO chargebacks_state (id, asked_at) VALUES (gen_random_uuid(), now())",
    'INSERT INTO redirects_redirect (id, old, key, "to") VALUES '
    "(gen_random_uuid(), '/About-us', '/about-us', '/about')",
    "INSERT INTO redirects_missed (path, people, first_at, last_at, week_from) VALUES "
    "('/old-menu', 1, now(), now(), now())",
    "INSERT INTO snag_list_snag (id, state, words, path, thing, width, height, made_at, moved_at) "
    "VALUES (gen_random_uuid(), 'fix', 'Cut off.', '/music', 'picture', 390, 844, now(), now())",
    "INSERT INTO hours_day (id, first_on, last_on, kind, name) VALUES "
    "(gen_random_uuid(), '2026-12-25', '2026-12-25', 'closed', 'Christmas Day')",
    "INSERT INTO site_watch_site (id, address, name, created_at) VALUES "
    "('00000000-0000-0000-0000-0000000000d2', 'https://shop.example', 'Shop', now())",
    "INSERT INTO site_watch_check (id, site_id, kind, key, state, worked) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-0000000000d2', 'page', '/', 'good', true)",
    "INSERT INTO site_watch_trouble (id, site_id, kind, key, says, why, began_at) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-0000000000d2', 'page', '/a', 'It broke.', "
    "'down', now())",
    "INSERT INTO error_desk_error (id, mark, saw, name, message, build, first_at, last_at) VALUES "
    "(gen_random_uuid(), 'a mark', 'nothing', 'TypeError', 'It broke.', 'index.js', now(), now())",
    "INSERT INTO kernel_copy_mark (id, of, made_at, buckets) "
    "VALUES (gen_random_uuid(), 'site.test', now(), ARRAY['0f'])",
]


def _seed(connection: Connection) -> None:
    for statement in _SEED:
        connection.execute(text(statement), {"user": USER})
    connection.commit()


async def test_upgrade_downgrade_upgrade(empty_database_url: str) -> None:
    await asyncio.to_thread(upgrade, empty_database_url)
    first = await _sync(empty_database_url, _catalog)
    assert first["rows"]["auth_role"], "the built-in roles are seeded"
    await asyncio.to_thread(downgrade, empty_database_url)
    assert await _sync(empty_database_url, _empty)
    await asyncio.to_thread(upgrade, empty_database_url)
    assert await _sync(empty_database_url, _catalog) == first


async def test_upgrade_downgrade_upgrade_with_a_row_in_every_table(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(upgrade, empty_database_url)
    first = await _sync(empty_database_url, _catalog)
    await _sync(empty_database_url, _seed)
    seeded = await _sync(empty_database_url, _catalog)
    unseeded = sorted(table for table, rows in seeded["rows"].items() if not rows)
    assert unseeded == [], f"_SEED gives these tables no row: {unseeded}"
    await asyncio.to_thread(downgrade, empty_database_url)
    assert await _sync(empty_database_url, _empty)
    await asyncio.to_thread(upgrade, empty_database_url)
    assert await _sync(empty_database_url, _catalog) == first


_DISCOGRAPHY_SHARED = [
    "INSERT INTO kernel_search_document (content_type, content_id, title, body, path, language, "
    "updated_at) VALUES ('discography.release', '00000000-0000-0000-0000-00000000000c', "
    "'Catalyst', 'petro and J Tone', '/music/catalyst', 'english', now())",
    "INSERT INTO media_use (id, image_id, owner, label, link, created_at) VALUES "
    "(gen_random_uuid(), '00000000-0000-0000-0000-000000000006', "
    "'discography.release:00000000-0000-0000-0000-00000000000c', 'Catalyst', "
    "'/admin/music/00000000-0000-0000-0000-00000000000c', now())",
    "INSERT INTO auth_role_permission (role_id, permission) "
    "VALUES ('writer', 'discography.release.manage')",
]


def _shared(connection: Connection) -> dict[str, Any]:
    """What the shared tables hold, and which of discography's own tables are left."""

    def column(query: str) -> list[str]:
        return sorted(str(row[0]) for row in connection.execute(text(query)))

    return {
        "searched": column("SELECT content_type FROM kernel_search_document"),
        "uses": column("SELECT owner FROM media_use"),
        "writer": column("SELECT permission FROM auth_role_permission WHERE role_id = 'writer'"),
        # Every role's grant of discography's permissions, the built-in roles' too (cubic on #163).
        "grants": column(
            "SELECT role_id || ' ' || permission FROM auth_role_permission "
            "WHERE permission LIKE 'discography.%'"
        ),
        "posts": column("SELECT slug FROM blog_post"),
        "tables": column(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name LIKE 'discography%'"
        ),
    }


async def test_discography_alone_steps_down_and_takes_its_rows_from_the_shared_tables(
    empty_database_url: str,
) -> None:
    """CodeRabbit on #145 (discography 0.1.3): the round trips go to base, which
    drops the shared tables, so they'd pass whatever discography left in them.
    Stepped down alone, its search documents, covers' uses and grants go, and
    blog's stay."""
    await asyncio.to_thread(upgrade, empty_database_url)
    await _sync(empty_database_url, _seed)

    def shared_rows(connection: Connection) -> None:
        for statement in _DISCOGRAPHY_SHARED:
            connection.execute(text(statement))
        connection.commit()

    await _sync(empty_database_url, shared_rows)
    before = await _sync(empty_database_url, _shared)
    assert before["searched"] == ["blog.post", "discography.release"]
    assert "discography.release.manage" in before["writer"]
    assert "writer discography.release.manage" in before["grants"]
    assert any(each.endswith(" discography.settings.manage") for each in before["grants"])

    await asyncio.to_thread(downgrade, empty_database_url, "discography@base")
    after = await _sync(empty_database_url, _shared)

    assert after == {
        "searched": ["blog.post"],
        "uses": ["blog.post:1"],
        "writer": ["blog.write"],
        "grants": [],
        "posts": before["posts"],
        "tables": [],
    }
    await asyncio.to_thread(upgrade, empty_database_url)  # and back up over the rest


def _revisions() -> list[Any]:
    """Every revision, each after the ones it builds on."""
    return list(reversed(list(ScriptDirectory.from_config(config()).walk_revisions())))


async def test_each_revision_steps_down_and_back_up(empty_database_url: str) -> None:
    """The stairway: up one, down one, up again, and the catalog at each step
    matches the one before it."""
    below = await _sync(empty_database_url, _catalog)
    for revision in _revisions():
        if isinstance(revision.down_revision, tuple):
            pytest.fail(f"{revision.revision} merges heads: give the stairway a merge step")
        down = revision.down_revision or (
            f"{next(iter(revision.branch_labels))}@base" if revision.branch_labels else "base"
        )
        await asyncio.to_thread(upgrade, empty_database_url, revision.revision)
        here = await _sync(empty_database_url, _catalog)
        await asyncio.to_thread(downgrade, empty_database_url, down)
        assert await _sync(empty_database_url, _catalog) == below, revision.revision
        await asyncio.to_thread(upgrade, empty_database_url, revision.revision)
        assert await _sync(empty_database_url, _catalog) == here, revision.revision
        below = here


async def test_models_match_the_migrations(empty_database_url: str) -> None:
    await asyncio.to_thread(upgrade, empty_database_url)
    assert await _sync(empty_database_url, _drift) == []
    await asyncio.to_thread(downgrade, empty_database_url)
    await asyncio.to_thread(upgrade, empty_database_url)
    assert await _sync(empty_database_url, _drift) == []  # and after a second upgrade


def test_branches_are_labelled() -> None:
    script = ScriptDirectory.from_config(config())
    kernel_dir = (KERNEL / "migrations").resolve()
    module_by_dir = {(path / "migrations").resolve(): path.name for path in module_dirs()}
    for revision in script.walk_revisions():
        if revision.down_revision is not None:
            continue
        folder = Path(revision.path).resolve().parent
        if folder == kernel_dir:
            assert revision.branch_labels == {"kernel"}, revision.path
        else:
            module_id = module_by_dir[folder]
            assert revision.branch_labels == {module_id}, revision.path
            assert revision.dependencies, f"{revision.path} must depend on the kernel"


async def test_0008_keeps_auth_s_audit_rows_both_ways(empty_database_url: str) -> None:
    """kernel_0008 renames auth's audit table to the kernel's: the rows written
    before it stay, and a downgrade puts them back, losing only the targets."""
    await asyncio.to_thread(upgrade, empty_database_url, "kernel_0007")

    def write(statement: str) -> Any:
        def work(connection: Connection) -> None:
            connection.execute(text(statement), {"user": USER})
            connection.commit()

        return work

    def read(table: str) -> Any:
        def work(connection: Connection) -> list[tuple[str, ...]]:
            query = (
                f"SELECT actor_id, action, result, host(ip) FROM {table} ORDER BY id"  # noqa: S608
            )
            return [tuple(map(str, row)) for row in connection.execute(text(query))]

        return work

    await _sync(
        empty_database_url,
        write(
            "INSERT INTO auth_audit_event (actor_id, action, result, ip) "
            "VALUES (:user, 'auth.sign_in', 'success', '203.0.113.9')"
        ),
    )
    await asyncio.to_thread(upgrade, empty_database_url, "kernel_0008")
    assert await _sync(empty_database_url, read("kernel_audit_event")) == [
        (str(USER), "auth.sign_in", "success", "203.0.113.9")
    ]
    await _sync(
        empty_database_url,
        write(
            "INSERT INTO kernel_audit_event (actor_id, action, result, target_type, target_id) "
            "VALUES (:user, 'kernel.settings_saved', 'success', 'kernel.settings', 'blog')"
        ),
    )
    await asyncio.to_thread(downgrade, empty_database_url, "kernel_0007")
    assert await _sync(empty_database_url, read("auth_audit_event")) == [
        (str(USER), "auth.sign_in", "success", "203.0.113.9"),
        (str(USER), "kernel.settings_saved", "success", "None"),
    ]


# --- the snapshot sees what a bad downgrade or seed would change (audit F18) ---

MUTANTS = {
    "an index dropped": "DROP INDEX ix_auth_session_user_id",
    "a unique constraint dropped": "ALTER TABLE auth_api_key DROP CONSTRAINT uq_auth_api_key_key_id",
    "a check constraint dropped": "ALTER TABLE auth_api_key DROP CONSTRAINT ck_auth_api_key_mode_known",
    "a server default dropped": "ALTER TABLE auth_user ALTER COLUMN status DROP DEFAULT",
    "a column made nullable": "ALTER TABLE auth_session ALTER COLUMN epoch DROP NOT NULL",
    "a column's type widened": "ALTER TABLE auth_role ALTER COLUMN name TYPE text",
    "a seeded role deleted": "DELETE FROM auth_role WHERE id = 'editor'",
    "a seeded grant deleted": "DELETE FROM auth_role_permission WHERE role_id = 'admin'",
    "a leftover type": "CREATE TYPE leftover AS ENUM ('a')",
    "a leftover sequence": "CREATE SEQUENCE leftover_seq",
    "a leftover function": "CREATE FUNCTION leftover() RETURNS int LANGUAGE sql AS 'SELECT 1'",
}


@pytest.mark.parametrize("change", MUTANTS.values(), ids=MUTANTS.keys())
async def test_the_snapshot_sees_each_change(empty_database_url: str, change: str) -> None:
    await asyncio.to_thread(upgrade, empty_database_url)
    before = await _sync(empty_database_url, _catalog)

    def mutate(connection: Connection) -> None:
        connection.execute(text(change))
        connection.commit()

    await _sync(empty_database_url, mutate)
    assert await _sync(empty_database_url, _catalog) != before
