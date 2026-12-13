# Lab Asset & Maintenance Tracker

A Flask web application for registering laboratory equipment, validating records, tracking maintenance dates, and exporting database records to CSV and JSON.

## 10 equipment attributes

1. Asset ID
2. Equipment name
3. Category
4. Manufacturer
5. Serial number
6. Laboratory name
7. Purchase date
8. Purchase cost
9. Equipment condition
10. Next maintenance date

The application also stores internal database fields such as a row ID and creation timestamp. These are not counted as user-entered equipment attributes.

## Run locally in VS Code

### 1. Install Python
Install Python 3.10 or newer and verify:

```bash
python --version
```

### 2. Open this folder in VS Code

Open the `lab_asset_tracker` folder.

### 3. Create a virtual environment

Windows PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use Command Prompt:

```cmd
.venv\Scripts\activate.bat
```

### 4. Install packages

```bash
pip install -r requirements.txt
```

### 5. Set a local secret key (recommended)

PowerShell:

```powershell
$env:SECRET_KEY="replace-this-with-a-long-random-secret"
```

Command Prompt:

```cmd
set SECRET_KEY=replace-this-with-a-long-random-secret
```

### 6. Start the app

```bash
python app.py
```

Open http://127.0.0.1:5000

The local version uses SQLite automatically and creates `lab_assets.db` in this folder.

## Deploy to Render

The included `render.yaml` creates a Render web service and a PostgreSQL database.

1. Create a GitHub account if you do not already have one.
2. Create a new GitHub repository, for example `lab-asset-tracker`.
3. Upload/push all files and folders from this project to the repository. Do not upload `.venv` or the local `.db` file.
4. Sign in to Render and choose **New + → Blueprint**.
5. Connect your GitHub repository.
6. Render reads `render.yaml`. Review and deploy the web service and database.
7. Wait for the deployment to finish, then open the generated `onrender.com` URL.
8. Register a username and password and start adding equipment.

If you deploy manually instead of using the Blueprint, create a PostgreSQL database and a Python web service. Set:
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- `DATABASE_URL`: the PostgreSQL Internal Database URL from Render
- `SECRET_KEY`: a long random secret value

Use the Internal Database URL when the web service and database are in the same Render region.

## Multi-device access

After deployment, open the same Render URL on each laptop or phone. Each device connects to the same Flask server and PostgreSQL database. User accounts are required to access the application. Equipment records are shared between signed-in users so that a lab team can maintain one common inventory.

## Main routes

- `/register` – create a user account
- `/login` – sign in
- `/dashboard` – summary
- `/assets` – search and manage equipment
- `/assets/new` – add equipment
- `/maintenance` – overdue and upcoming maintenance
- `/export/csv` – download all equipment as CSV
- `/export/json` – download all equipment as JSON

## Validation included

- All 10 fields are required.
- Asset ID is unique.
- Serial number is unique.
- Category and condition must be selected from allowed values.
- Purchase date cannot be in the future.
- Purchase cost must be greater than zero.
- Next maintenance date cannot be before purchase date.
- Values are trimmed and identifiers are normalized to uppercase.
- Database uniqueness constraints provide final duplicate protection.

## Notes

- This is a lab prototype. Use non-sensitive sample equipment records.
- Anyone can create an account in this starter version. All authenticated users share the equipment inventory. For a real institutional deployment, add administrator approval and role-based permissions.
- Render free services may sleep when idle, and free database availability/retention policies can change. Check the current Render plan details before relying on it for persistent institutional records.
- The prototype uses manually entered maintenance dates. It does not connect to physical sensors.
