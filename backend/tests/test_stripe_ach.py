"""US bank payments (ACH) through Stripe Checkout: the session does not restrict payment methods (US readiness)."""
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from services.education.finance.payments import stripe_gateway


def test_checkout_leaves_payment_methods_to_the_school_dashboard_so_ach_can_be_offered():
    invoice = SimpleNamespace(invoice_number='INV-1', description='Tuition', student=SimpleNamespace(full_name='Ada'))
    tx = SimpleNamespace(invoice=invoice, gateway_reference='ref-1', currency='USD', amount=Decimal('250.00'),
                         request_payload={}, save=lambda **kw: None)
    response = mock.Mock(status_code=200, content=b'{}')
    response.json.return_value = {'id': 'cs_1', 'url': 'https://checkout.stripe.test/cs_1'}
    with mock.patch.object(stripe_gateway, 'secret_key', return_value='sk_test'), \
            mock.patch.object(stripe_gateway.requests, 'post', return_value=response) as post:
        url = stripe_gateway.create_checkout_session(None, tx, success_url='https://x/ok', cancel_url='https://x/no')
    sent = post.call_args.kwargs['data']
    assert url == 'https://checkout.stripe.test/cs_1'
    assert not any(k.startswith('payment_method_types') for k in sent)
    assert sent['line_items[0][price_data][currency]'] == 'usd' and sent['line_items[0][price_data][unit_amount]'] == 25000
