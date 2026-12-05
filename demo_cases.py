"""Presentation-only USD adaptation of upstream synthetic cases.

The MIT-licensed upstream generator stays untouched. These copies intentionally
change currency and illustrative facts for the companion dashboard; no real
transactions, network records, or employer data are used.
"""
from __future__ import annotations

from dataclasses import replace

from dispute_agent.models import Evidence
from dispute_agent.sources.simulated import generate_cases

# Amounts are *synthetic US dollars in cents*; not converted FX or Visa cases.
USD_CENTS = {
    'fraud_strong': 49900,
    'fraud_empty': 120000,
    'pnr_delivered': 25000,
    'pnr_missing': 8900,
    'pnr_digital': 19900,
    'unacceptable_weak': 159900,
    'duplicate_explained': 50000,
    'sub_usage': 9900,
    'credit_refunded': 32000,
    'credit_no_policy': 75000,
}

OVERRIDE_EVIDENCE = {
    'pnr_delivered': {
        'shipping_documentation': 'Synthetic carrier delivery confirmation dated 2026-08-03; signed at reception',
        'shipping_tracking_number': 'DEMO-TRACK-123456789',
        'shipping_address': 'Sample delivery address, Denver, CO (fictional)',
        'shipping_date': '2026-08-02',
        'receipt': 'DEMO-INVOICE-2044 for $250.00 mechanical keyboard',
        'customer_communication': 'Synthetic customer inquiry about estimated arrival on 2026-08-02',
        'terms_and_conditions': 'Synthetic delivery estimate: 3–5 business days',
    },
    'credit_refunded': {
        'refund_confirmation': 'Synthetic refund confirmation DEMO-RFND-91: USD 320.00 issued 2026-08-10',
    },
}


def generate_usd_cases():
    for case in generate_cases():
        slug = case.id.removeprefix('disp_42_')
        cents = USD_CENTS[slug]
        overrides = OVERRIDE_EVIDENCE.get(slug, {})
        evidence = [replace(e, content=overrides.get(e.kind, e.content.replace(' INR', ' USD')))
                    for e in case.evidence]
        txn = replace(case.transaction, amount=cents, currency='USD',
                      customer_name='Sample Customer',
                      merchant_descriptor='DEMO*PAYMENTS')
        yield replace(case, amount=cents, currency='USD',
                      network='mastercard' if case.network_reason_code.startswith('48') else 'visa',
                      gateway='synthetic',
                      transaction=txn, evidence=evidence)
