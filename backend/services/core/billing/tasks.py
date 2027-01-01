from celery import shared_task


@shared_task(name='services.core.billing.tasks.run_platform_billing')
def run_platform_billing():
    """Daily: issue the subscription invoices coming due and send the payment reminders."""
    from .invoicing import run

    return run()
