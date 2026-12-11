"""Sample data for demo accounts. Everything here is invented: names, rates and containers."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.iso6346 import with_check_digit
from app.models import Container, FreeTimeRule, RateTier, Shipment, User

# There is deliberately no default rule: a third carrier without a rule is how the dashboard
# shows "Needs rule", and the demo should show every status.
RULES = [
    # carrier, free days, counted from, currency, tiers as (from day, to day, daily rate)
    ("SAMPLE OCEAN LINE", 5, "next_day", "USD", [(1, 5, "60.00"), (6, None, "120.00")]),
    (
        "FICTIONAL PACIFIC SHIPPING",
        7,
        "discharge_day",
        "EUR",
        [(1, 3, "40.00"), (4, None, "80.00")],
    ),
]

# Offsets are days from today to the discharge date (None: not discharged yet), chosen so each
# status holds in every time zone, which can move "today" by a day.
#   SAMPLE OCEAN LINE: last free day = discharge + 5 (or discharge + override)
#   FICTIONAL PACIFIC SHIPPING: last free day = discharge + 6
# Each container is (serial, discharge offset, gate-out offset, free days override).
SHIPMENTS = [
    ("SAMPLE OCEAN LINE", "SMP-1001", "SAMPLE STAR", "INNSA", [
        ("000001", -11, None, None),  # 6 days overdue
        ("000002", -3, None, None),  # 2 days left: at risk
        ("000003", -2, None, 14),  # override 14 free days: safe
        ("000004", -12, -9, None),  # left the terminal: closed
    ]),
    ("FICTIONAL PACIFIC SHIPPING", "FPS-2002", "PACIFIC DEMO", "SGSIN", [
        ("000005", -9, None, None),  # 3 days overdue
        ("000006", -4, None, None),  # 2 days left: at risk
        ("000007", -1, None, None),  # 5 days left: safe
        ("000008", None, None, None),  # not discharged: needs a discharge date
    ]),
    ("DEMO HARBOUR LINES", "DHL-3003", "HARBOUR EXAMPLE", "USLAX", [
        ("000009", -3, None, None),  # no rule for this carrier: needs a rule
        ("000010", -1, None, None),
    ]),
]  # fmt: skip


def seed_demo(db: Session, user: User, today: date) -> None:
    for carrier, free_days, count_from, currency, tiers in RULES:
        db.add(
            FreeTimeRule(
                owner_id=user.id,
                carrier=carrier,
                free_days=free_days,
                count_from=count_from,
                currency=currency,
                tiers=[RateTier(from_day=a, to_day=b, daily_rate=Decimal(c)) for a, b, c in tiers],
            )
        )

    def day(offset: int | None) -> date | None:
        return None if offset is None else today + timedelta(days=offset)

    for carrier, bl_number, vessel, pod_code, containers in SHIPMENTS:
        db.add(
            Shipment(
                owner_id=user.id,
                carrier=carrier,
                bl_number=bl_number,
                vessel=vessel,
                pod_code=pod_code,
                containers=[
                    Container(
                        number=with_check_digit(f"SMPU{serial}"),
                        iso_type="22G1",
                        discharge_date=day(discharge),
                        gate_out_date=day(gate_out),
                        free_days_override=override,
                    )
                    for serial, discharge, gate_out, override in containers
                ],
            )
        )
