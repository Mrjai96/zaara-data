# Zaara World — Company Management System

A Streamlit-based company management application with dashboard, employees, departments, attendance, leave approvals, projects, tasks, clients, payroll, finance, meetings, reports, activity logs, user management, and SQLite backup/restore tools.

## 1. Run locally (Windows)

Install Python 3.10 or newer. Open a terminal in this project folder and run:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app automatically creates `zaara_world.db` and its tables on first launch. The default first-run administrator is:

- Email: `admin@zaaraworld.com`
- Password: `ChangeMe123!`

Change this password immediately after signing in. Set `ZAARA_ADMIN_EMAIL` and `ZAARA_ADMIN_PASSWORD` before the very first database initialization to use different initial credentials. These variables do not reset an existing account.

## 2. Where the database is stored

By default, SQLite creates `zaara_world.db` beside `database.py`. To choose another path, set the environment variable `ZAARA_DB_PATH` before starting the app. For example, in PowerShell:

```powershell
$env:ZAARA_DB_PATH = "D:\ZaaraData\zaara_world.db"
streamlit run app.py
```

The parent folder is created automatically. Keep the database file private and do not upload it to GitHub.

## 3. Backup and restore

Sign in as a Super Admin or Admin, open **Settings**, and use **Download SQLite backup**. This creates a consistent database backup, including committed WAL data. Keep the downloaded `.db` file somewhere safe outside the server and outside the GitHub repository.

To restore, open Settings, choose a previously downloaded `.db` backup, tick the confirmation checkbox, and click **Restore uploaded database**. The uploaded file is checked for SQLite integrity and required Zaara World tables before it is restored. You will be signed out and must sign in using an account contained in that backup.

Back up before every code update or redeployment if you have important data.

## 4. Deploy on Streamlit Community Cloud

1. Extract the ZIP and upload the project files (not the `.db` file) to your GitHub repository.
2. In Streamlit Community Cloud, create or edit the app and select `app.py` as the main file.
3. Add these values in the app's **Settings → Secrets** before the first database initialization:

```toml
ZAARA_ADMIN_EMAIL = "your-admin-email@example.com"
ZAARA_ADMIN_PASSWORD = "use-a-long-unique-password"
```

4. Deploy and sign in with those initial credentials.
5. Open **Settings → Database backup** and download a backup regularly. Keep it on your own computer or secure storage.

**Important SQLite-on-cloud limitation:** Streamlit Community Cloud does not provide a durable persistent disk for an app's local SQLite file. The database may be lost when the app is rebuilt, moved to another instance, or its local environment is replaced. The Settings backup/restore controls help you export and recover data, but they do not make the server disk permanent. For a business-critical, always-on multi-user deployment, use a persistent disk host or migrate to managed PostgreSQL. Do not rely on a GitHub commit of the live `.db` file as a backup.

## 5. Security and production notes

- Never commit `zaara_world.db`, backup files, `.env`, or `.streamlit/secrets.toml` to GitHub.
- Change the default password and use unique, strong credentials.
- Backups contain employee and possibly salary information; encrypt and restrict access to them.
- The starter application has basic role-aware user administration, not complete per-module authorization. Review access controls before real company use.
- Review privacy, employment, tax, and data-retention requirements before storing real employee or financial data.

## 6. Project files

```text
zaara_world/
├── app.py                 # Streamlit pages and module workflows
├── auth.py                # Login and password hashing
├── database.py            # SQLite schema, connections, backup and restore
├── ui.py                  # Shared navigation and UI helpers
├── requirements.txt
├── README.md
└── .streamlit/
    └── config.toml
```

## Delete records

Each main data module includes a confirmation-protected Delete section. Select a record, tick the confirmation checkbox, and submit the delete action. This permanently deletes only the selected row. Administrators cannot delete their currently signed-in account or the last Super Admin account.
