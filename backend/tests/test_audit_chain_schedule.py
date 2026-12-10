"""The decision trail is checked and time-stamped every day, and a break is reported (US readiness)."""
from unittest import mock

import pytest

from services.core.audit import tasks
from services.core.audit.models import AuditLog
from tests.test_audit_chain import _write, school  # noqa: F401  (Alder Academy fixture)


def test_both_jobs_are_on_the_schedule_and_registered_with_celery():
    from erp_core.celery import app
    app.loader.import_default_modules()
    for key, task in (('audit-chain-verify-daily', 'services.core.audit.tasks.verify_chain'),
                      ('audit-chain-anchor-daily', 'services.core.audit.tasks.anchor_chain')):
        assert app.conf.beat_schedule[key]['task'] == task and task in app.tasks


@pytest.mark.django_db
def test_a_sound_trail_passes_and_sends_nothing(school):
    s, admin = school
    _write(s, admin)
    with mock.patch.object(tasks, '_alert_owners') as alert:
        result = tasks.verify_chain()
    assert result['ok'] and result['records'] == 3 and result['problems'] == 0
    alert.assert_not_called()


@pytest.mark.django_db
def test_a_changed_record_is_reported_to_the_owners(school):
    s, admin = school
    rows = _write(s, admin)
    AuditLog._base_manager.filter(pk=rows[1].pk).update(new_data={'status': 'rejected', 'actor': 'head@alder.test'})
    with mock.patch.object(tasks, '_alert_owners') as alert:
        result = tasks.verify_chain()
    assert not result['ok'] and result['problems'] >= 1
    alert.assert_called_once()


@pytest.mark.django_db
def test_anchoring_is_skipped_when_no_authority_is_set(settings, monkeypatch):
    monkeypatch.delenv('TIMESTAMP_AUTHORITY_URL', raising=False)
    settings.TIMESTAMP_AUTHORITY_URL = ''
    with mock.patch('services.core.audit.anchors.authority', return_value=''):
        assert tasks.anchor_chain()['skipped']
