# Dripnest

Django storefront and private staff dashboard for DripNestIndia.

## Run locally

Use Python 3.12 or newer from the repository directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8774
```

Open the storefront at http://127.0.0.1:8774/ and the staff dashboard at
http://127.0.0.1:8774/admin/dashboard/. Add products and images in the dashboard.
Each install starts with an empty database. Local database and uploaded media are
kept outside Git.

For a stable local session across process restarts, set `DJANGO_SECRET_KEY`
in the environment. For deployment set `DJANGO_DEBUG=0`, a stable secret,
and `DJANGO_ALLOWED_HOSTS` for your domains.

## Optional integrations

- Use `start_razorpay_test.py` to run the local Test Mode storefront on port 8775.
  For hosted checkout use `DRIPNEST_RAZORPAY_KEY_ID`,
  `DRIPNEST_RAZORPAY_KEY_SECRET` and `DRIPNEST_RAZORPAY_WEBHOOK_SECRET`.
  The webhook route is `/payments/razorpay/webhook/`.
- For confirmation emails, configure `DRIPNEST_SMTP_HOST`,
  `DRIPNEST_SMTP_PORT`, `DRIPNEST_SMTP_USER`, `DRIPNEST_SMTP_PASSWORD`,
  `DRIPNEST_FROM_EMAIL` and `DRIPNEST_PUBLIC_URL`.

Run checks with `python manage.py test`.
