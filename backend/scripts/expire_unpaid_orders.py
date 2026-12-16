"""
Expire unpaid Safepay orders that ran out of time (finding S-4), once.

The application already sweeps every ORDER_EXPIRY_SWEEP_S seconds. Use this
instead when that is turned off (ORDER_EXPIRY_SWEEP_S=0), or as a second
safety net, from cron or Windows Task Scheduler, e.g. every 5 minutes:

    cd backend && python -m scripts.expire_unpaid_orders

Safe to run at any time and alongside the application: an order is expired,
and its stock released, exactly once. COD orders are never touched.
"""

import logging

from app.services.order_expiry import sweep_once

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(sweep_once())
