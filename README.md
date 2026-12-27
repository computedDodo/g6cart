# Grocery platform · first development build

Local prototype for a centrally operated student grocery service. Use fictional data.
The interface is a wireframe. Brand, consent wording and production hosting await approval.
Do not expose this development server to the internet.

## Termux installation

Download grocery-termux-v0.1.zip to Android Download. If storage is unavailable run
`termux-setup-storage` and allow access. Install any missing prerequisites
with `pkg install python python-pip mariadb unzip clang make git`.
Use the Termux home directory for code. Shared storage cannot host a normal virtual environment.

    cd ~
    unzip -n ~/storage/downloads/grocery-termux-v0.1.zip
    cd ~/grocery
    mariadb-admin -u root ping

Use a fresh directory. If ~/grocery exists, extract into a new parent with unzip -d.
If MariaDB is stopped, run `mariadbd-safe &` and wait for a successful ping.
The setup expects your existing local socket with passwordless root access.

    bash setup-termux.sh
    bash start.sh

Setup creates .venv, a random secret, a new grocery_dev database and a local
grocery_local user scoped to it. It refuses an existing database or .env.
It does not change GRPMS data or stop the shared MariaDB daemon. Keep .env private.
If a step fails after .env creation, inspect the error and confirm the database
name locally. Do not delete data or paste secrets into chat. Resume after fixing the error with

    source .venv/bin/activate
    python -m flask --app wsgi db upgrade
    python -m flask --app wsgi db check
    python -m pytest -q
    bash start.sh

## Walkthrough

1. Open http://127.0.0.1:5002/register on the phone. Enter fictional student details.
   Leave WhatsApp unchecked. Sign in by email. Confirm updates show Off.
2. Visit /admin/ as that student. Expect 403. Sign out.
3. Stop Flask with Ctrl+C. MariaDB stays running. Create a separate operator account.

       .venv/bin/python -m flask --app wsgi create-admin operator@example.org
       bash start.sh

4. Sign in as the operator and check the customer count. Test again on a narrow screen.
   To restart later, start MariaDB if needed and run `cd ~/grocery && bash start.sh`.

## Version control and hosting

Initialize locally with git init -b main, review git status, then commit the foundation.
Branch develop from main and use feature branches into develop. Reserve main for
reviewed releases. No remote or deployment is configured. GitHub Actions runs
lint, MySQL migration checks and SQLite workflow tests when pushed.

wsgi:application is the WSGI target. For PythonAnywhere import application from
wsgi after adding the project directory to sys.path. For Render use
`gunicorn --bind 0.0.0.0:$PORT wsgi:application`. Supply APP_ENV, SECRET_KEY and
DATABASE_URL independently for each environment. Use a separate MySQL database
per environment and URL-encode credentials. Staging and production currently
expose only /health (process liveness). Never deploy in development mode.
Read docs/kickoff.md for remaining work.
