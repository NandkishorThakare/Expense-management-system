# Spendly — Personal Expense Manager

Spendly is a Django web application for tracking personal expenses and income. It provides a dashboard for reviewing spending, managing budgets, and keeping finance records organized by account.

## Features

- Personal accounts with sign-up, login, profile, and password-management pages.
- Add, edit, filter, and review expenses and income, including categories, dates, descriptions, and payment methods.
- Dashboard totals and spending breakdowns for weekly, monthly, and yearly periods, with charts to compare categories and highlight the highest-spend category.
- Monthly spending calendar with daily expense totals and links to the matching expense records.
- Plain-language notifications for budget thresholds, weekly spending above a guide, and bills due soon. The weekly guide is calculated as one quarter of the monthly budget.
- An essentials-first planner for monthly income and priority-expense reserves, with per-month coverage tracking and in-app reminders.
- Monthly budgets, recurring bills, savings goals, and PDF/Excel reports.
- Responsive interface for desktop and mobile browsers.
- Per-user expense, category, budget, bill, and savings-goal records.

## Technology

- Python 3.12+
- Django 5.2
- SQLite for local development; PostgreSQL can be configured for deployment.
- WhiteNoise for serving static assets in production.
- Gunicorn as the production WSGI server.
- ReportLab and openpyxl for PDF and Excel reports.

## Project layout

```text
.
├── expense_webapp/
│   ├── accounts/             # Authentication and account views
│   ├── assets/style.css      # Application styles
│   ├── config/               # Django settings and URL/WSGI configuration
│   ├── expenses/
│   │   ├── migrations/       # Database schema migrations
│   │   ├── templates/        # Dashboard, expense, and account templates
│   │   ├── models.py         # Expenses, categories, budgets, bills, goals
│   │   ├── views.py          # Application pages and report views
│   │   └── tests.py          # Expense application tests
│   └── manage.py             # Django management commands
├── .env.example              # Example local environment configuration
├── pytest.ini                # Pytest configuration
├── render.yaml                # Render deployment Blueprint
└── requirements.txt          # Python dependencies
```

## Run locally on Windows

Run these commands from the project root in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `DB_ENGINE=sqlite` for the default local database. The example file includes PostgreSQL settings; use those only if you have configured a local PostgreSQL server. Keep `.env` private and do not commit it.

Initialize the database and start the development server:

```powershell
python expense_webapp\manage.py migrate
python expense_webapp\manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser and create an account. To create an administrator account for Django's admin site, run:

```powershell
python expense_webapp\manage.py createsuperuser
```

The local SQLite database is stored at `expense_webapp\db.sqlite3`. It is excluded from Git. Do not commit personal financial records or secrets.

## Run tests and checks

From the project root:

```powershell
python -m pytest -q
python expense_webapp\manage.py check
python expense_webapp\manage.py makemigrations --check --dry-run
```

## Deployment

The included [Render Blueprint](render.yaml) describes a web service and PostgreSQL database for user accounts. It uses Render's smallest paid web and database plans to avoid free-instance sleep and database expiry. At current [Render prices](https://render.com/pricing), these plans are about **$13 USD/month combined** ($7 web + $6 database), before taxes, extra storage, or usage charges. Confirm the current estimate in Render before applying Blueprint changes.

1. Push this project to a Git repository connected to your Render account.
2. In Render, open the existing Blueprint for this repository and sync its configuration. Create a new Blueprint only if you have not created one already.
3. Review the services and environment settings from `render.yaml`, then deploy. Keep the existing service and database names so Render updates existing resources instead of creating replacements.
4. Open the public `onrender.com` address shown by Render after the deploy succeeds.

**Important:** Spendly is a Django application and must run as a Render **Web Service**, not a **Static Site**. If the deploy log says `Publish directory build does not exist`, Render is trying to publish static files from a `build` folder; this project does not produce that folder. Create the service from the Blueprint above so Render uses the Python web service, build command, and Gunicorn start command in `render.yaml`. The Blueprint also pins Python 3.12.10; a deploy using Python 3.14 may not be using that Blueprint configuration.

The Blueprint disables demo mode, uses PostgreSQL for persistent records, and configures Gmail SMTP for password-reset email. Before deployment, enable two-step verification on the Gmail account and create a Google App Password. In Render, set `EMAIL_HOST_USER` to the full Gmail address, `EMAIL_HOST_PASSWORD` to the App Password, and `DEFAULT_FROM_EMAIL` to that same address. Never use your regular Gmail password or put credentials in Git or chat. Production startup fails clearly if required SMTP or database settings are missing. The local SQLite database is not migrated by this setup; do not assume local records are present in Render.

## Environment variables

The main deployment settings are:

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key; required when debug mode is disabled. |
| `DJANGO_DEBUG` | Enables or disables Django debug mode. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed host names. |
| `DATABASE_URL` | Optional database connection URL; takes precedence when set. |
| `DB_ENGINE` | Selects local `sqlite` or explicitly configured `postgresql` when `DATABASE_URL` is unset. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS origins. |
| `SPENDLY_DEMO_MODE` | Displays a warning that the hosted instance is for demo use. |
| `DJANGO_EMAIL_BACKEND` | Email backend; production uses Django's SMTP backend. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS` | SMTP server configuration for account recovery emails. |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP authentication credentials; configure privately in Render. |
| `DEFAULT_FROM_EMAIL` | Verified sender address used for account emails. |

Use environment variables or a private `.env` file for secrets. Never put real secrets or personal financial data in source control.
