"""Daily checks of the tamper-evident decision trail (US readiness: the trail is checked and anchored without anyone remembering to)."""
import logging
import os

from celery import shared_task

from services.core.tasks.scheduled_jobs import run_command

logger = logging.getLogger('erp.jobs')


def _alert_owners(problems: list[str]) -> None:
    """Email the platform owners (or AUDIT_ALERT_EMAILS) that the trail does not verify."""
    from django.contrib.auth import get_user_model

    from services.core.security import mailer

    to = [e.strip() for e in os.environ.get('AUDIT_ALERT_EMAILS', '').split(',') if e.strip()]
    if not to:
        to = list(get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(email='').values_list('email', flat=True))
    if not to:
        return
    shown = problems[:20]
    text, html = mailer.layout('The AI decision trail does not verify', [
        f'{len(problems)} problem(s) were found by the daily check of the hash-chained decision trail.',
        *shown,
        'Run `python manage.py verify_audit_chain` to see the full result, and treat this as a possible incident.',
    ])
    mailer.send('audit_chain_alert', to, '[Alert] The AI decision trail does not verify', text, html)


@shared_task(name='services.core.audit.tasks.verify_chain')
def verify_chain():
    """Recompute every school's chain. A break is logged and emailed; it is never silently ignored."""
    from services.core.audit import chain

    try:
        result = chain.verify()
    except Exception:
        logger.exception('Daily audit chain check could not run')
        return {'ok': False, 'error': 'check failed to run'}
    problems = list(result.get('problems') or [])
    if problems:
        logger.error('Audit chain does not verify: %s', '; '.join(problems[:5]))
        try:
            _alert_owners(problems)
        except Exception:
            logger.exception('Could not send the audit chain alert')
    return {'ok': not problems, 'chains': result.get('chains'), 'records': result.get('records'), 'problems': len(problems)}


@shared_task(name='services.core.audit.tasks.anchor_chain')
def anchor_chain():
    """Time-stamp each chain's newest hash with the outside authority, when one is set (TIMESTAMP_AUTHORITY_URL)."""
    from services.core.audit import anchors

    if not anchors.authority():
        return {'command': 'anchor_audit_chain', 'ok': True, 'skipped': 'no time-stamping authority set'}
    return run_command('anchor_audit_chain')
