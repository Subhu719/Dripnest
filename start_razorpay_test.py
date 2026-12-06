"""Start a local DripNest server with Razorpay Test Mode keys for this run."""
import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings


def main():
    key_id = input('Razorpay Test Key ID: ').strip()
    if not re.fullmatch(r'rzp_test_[A-Za-z0-9]+', key_id):
        sys.exit('Enter a Razorpay Test Mode key ID beginning with rzp_test_.')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        key_secret = getpass.getpass('Razorpay Test Key Secret: ').strip()
    if not key_secret:
        sys.exit('A Test Key Secret is required.')
    environment = os.environ.copy()
    environment.update(
        DRIPNEST_RAZORPAY_KEY_ID=key_id,
        DRIPNEST_RAZORPAY_KEY_SECRET=key_secret,
        DRIPNEST_RAZORPAY_WEBHOOK_SECRET='',
    )
    print('Open http://127.0.0.1:8775/products/ and select Pay online with Razorpay (test mode).')
    return subprocess.call(
        [sys.executable, '-B', 'manage.py', 'runserver', '127.0.0.1:8775', '--noreload'],
        cwd=Path(__file__).resolve().parent,
        env=environment,
    )


if __name__ == '__main__':
    raise SystemExit(main())
