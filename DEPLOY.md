# Deploying LAIF Community on cPanel

For shared hosting with cPanel's **Setup Python App** (Namecheap, Hostinger,
Bluehost, A2 and most others). Passenger runs the app; there is no gunicorn or
nginx to configure.

Work through this in order. Step 7 is a script that proves the site is ready
before you tell anyone the address.

---

## 1. Create the database

**cPanel → MySQL® Databases**

1. Create a database, e.g. `laifuser_laifdb`.
2. Create a user with a strong password.
3. Add the user to the database with **ALL PRIVILEGES**.

Write down all three values. cPanel prefixes them with your account name, so
the real database name is longer than what you typed.

The app builds its own tables on first start — there is nothing to import.

## 2. Create the Python application

**cPanel → Setup Python App → Create Application**

| Field | Value |
|---|---|
| Python version | The newest offered (3.11+ if available; 3.9 works) |
| Application root | `laif` |
| Application URL | your domain, or a subdomain |
| Application startup file | `app.py` |
| Application entry point | `application` |

**The startup file must say `app.py`, not `passenger_wsgi.py`.** cPanel writes
its own `passenger_wsgi.py` that loads whatever name is in that box. Naming
`passenger_wsgi.py` there makes it load itself until Python raises
`RecursionError: maximum recursion depth exceeded`, and the site never starts.
The real application lives in `app.py`; the `passenger_wsgi.py` in the package is
a two-line loader that cPanel is free to overwrite.


Leave the page open — you come back to it in steps 4 and 6.

Python 3.9 is supported but reached end of life in October 2025, so it no
longer receives security fixes. If the dropdown offers 3.11 or newer, take it.


## 3. Upload the files

Upload `laif-deploy.zip` into the **Application root** from step 2 and extract
it there.

The zip is around 250 MB, almost all of it the photographs in `images/`. If
cPanel's File Manager refuses a file that size, upload it over FTP/SFTP
instead, or upload `images/` separately by FTP and the rest through the browser.

When it is extracted, `app.py` and `passenger_wsgi.py` must sit directly in the
application root — not inside a nested folder.

## 4. Set the configuration

There are two ways to do this. Pick one.

### Either: local_settings.py (simpler)

Copy `local_settings.example.py` to `local_settings.py` in the application root
and fill in the values. `config.py` imports it if it is there.

Keep that file on the server only — it holds the database and mailbox passwords,
and it is listed in `.gitignore` so it never reaches the repository. Because it is
not part of the deployment zip, uploading a new build will not overwrite it.

### Or: cPanel environment variables

### The values, either way


Set these as `LAIF_...` entries in **Setup Python App → Environment variables**,
or as lines in `local_settings.py`. An environment variable wins if both are set.

### Required

| Variable | Value |
|---|---|
| `LAIF_SECRET_KEY` | A long random string. Generate one and never reuse it: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `LAIF_DB_USER` | The database user from step 1 |
| `LAIF_DB_PASSWORD` | Its password |
| `LAIF_DB_NAME` | The full database name from step 1 |
| `LAIF_DB_HOST` | `localhost` |
| `LAIF_ADMIN_EMAIL` | The address you want to sign in to `/admin/login` with |
| `LAIF_ADMIN_PASSWORD` | A strong password for that account |
| `LAIF_OTP_SHOW_IN_UI` | `0` |

`LAIF_OTP_SHOW_IN_UI=0` matters: left on, the site prints passcodes and
password-reset links in the browser whenever email delivery fails, which would
let anyone take over a member's account.

`LAIF_ADMIN_PASSWORD` matters for the same reason. Without it the administrator
is created with the password published in this repository.

### Mail — required for passcodes and password resets

Members cannot change their profile or recover a forgotten password unless mail
works, so treat these as required too.

**Using the domain's own mailbox (recommended on cPanel):** create the address
first under **cPanel → Email Accounts**.

| Variable | Value |
|---|---|
| `LAIF_SMTP_HOST` | `mail.yourdomain.org` |
| `LAIF_SMTP_PORT` | `465` |
| `LAIF_SMTP_USER` | `office@yourdomain.org` |
| `LAIF_SMTP_PASSWORD` | That mailbox's password |
| `LAIF_MAIL_SENDER` | `office@yourdomain.org` |

**Using Gmail instead:** `LAIF_SMTP_HOST=smtp.gmail.com`, `LAIF_SMTP_PORT=587`,
`LAIF_SMTP_USER=laifoffice2020@gmail.com`, and for `LAIF_SMTP_PASSWORD` a
16-character **App Password** — not the account password. App Passwords need
2-Step Verification switched on, at
<https://myaccount.google.com/apppasswords>. Some shared hosts block outbound
connections to other providers; if Gmail times out in step 7, use the domain
mailbox above.

Port 465 and port 587 speak different dialects, and the app picks the right one
from the port number, so setting `LAIF_SMTP_PORT` correctly is normally all
that is needed. Two escape hatches exist if your host is unusual:

| Variable | When to use it |
|---|---|
| `LAIF_SMTP_SSL` | `1` forces port-465 style, `0` forces STARTTLS. Only if the port default is wrong for your server. |
| `LAIF_SMTP_VERIFY_CERT` | `0` if the mail server presents a self-signed certificate and step 7 reports a certificate error. Leave it unset otherwise. |

## 5. Install the dependencies

On the **Setup Python App** page, copy the command shown at the top — it looks
like `source /home/USER/virtualenv/laif/3.11/bin/activate && cd /home/USER/laif`.

**cPanel → Terminal**, paste it, then:

```bash
pip install -r requirements.txt
```

Pillow is in the list too: it re-encodes uploaded photographs for the web as they
arrive. It ships as a ready-built wheel for Python 3.9, so nothing is compiled on
the server. **If it fails to install, do not block on it** — uploads still work,
they are simply stored at full size, and the admin dashboard says so under
"Uploaded pictures".

Only Flask, Flask-SQLAlchemy, PyMySQL and Pillow are pinned. Their own dependencies
are left to pip, so the same file works whatever Python version cPanel gave
you — on 3.9 it selects `click` 8.1.8, on 3.11+ it selects 8.5.0.

Once the install succeeds, lock the exact set for next time:

```bash
pip freeze > requirements.lock.txt
```

Keep that file on the server. A lock file only describes the machine it was
generated on, so one written on a Windows laptop will not install here.

If your host has no Terminal, put `requirements.txt` in the **Configuration
files** box on the Setup Python App page and press **Run Pip Install**.

## 6. Start it

Press **Restart** on the Setup Python App page, then open your domain.

## 7. Check it before announcing it

In Terminal, with the virtualenv still active:

```bash
python check_deploy.py
```

It reads exactly what the running site reads, and reports on the secret key,
the admin password, the passcode setting, the uploads folder, the database
connection and the mail server. Fix anything marked `FAIL` and run it again.

When it is clean, send yourself a real message:

```bash
python check_deploy.py you@example.com
```

A `PASS` on that line means the mail server accepted the message — check the
inbox, and the spam folder, to confirm it arrived. Passcodes and password-reset
links travel the same path, so if that message lands, they will too.

## 8. Sign in and change what the seed created

Go to `/admin/login` and sign in with `LAIF_ADMIN_EMAIL` and
`LAIF_ADMIN_PASSWORD`.

The first start also seeds three sample resources and one sample blog post
("There is more grace for today"). Edit or delete them from the admin panel.

Two more things to set before announcing the site:

- **Giving details.** `/admin/projects` has a form for the bank account shown beside every
  project. Until at least one field is filled in, the giving panel does not appear on the
  public page at all — so a visitor is never shown an empty account box.
- **The first project and album.** `/admin/projects/new` and `/admin/gallery/new`. An album
  stays hidden from the public gallery until it has at least one photograph.

---

## Updating a running site to the November 2026 release

For a site already set up with the steps above. `laif-update-nov2026.zip` holds
only the files that changed since the October release (bank accounts and the
donate dialog). It brings cell groups and invitation codes per cell, the daily
devotional (filled from the devotional PDF), the annual Bible reading plan with
the King James text, the Listen button that reads both aloud, branches, the
inbox for contact messages, site pictures and pastors managed from the admin,
and resources with covers and full pages.

1. **Back up first.** Export the database (cPanel → phpMyAdmin → Export) and
   download `laif_app/static/uploads/`. Nothing in this update deletes either,
   but a backup costs a minute.
2. **Upload** `laif-update-nov2026.zip` into the application root and
   **extract it there**, letting it overwrite. It never contains
   `local_settings.py`, `.env` or `laif_app/static/uploads/`, so the settings
   and everything uploaded so far stay as they are.
3. **Install the one new library**, `pypdf` (it reads the Bible plan PDF). In
   the Terminal, after the `source …/activate && cd …` line from step 5:
   ```bash
   pip install -r requirements.txt
   ```
   Pure Python, so nothing is compiled. Without a Terminal, use **Run Pip
   Install** on the Setup Python App page.
4. **Restart** on the Setup Python App page. On its first start the app adds
   the new tables and columns by itself and puts in the starting content: the
   resource categories, the home and About page pictures, the pastors and the
   LAIF Kuwait branch (with Headquarters, Ghana and USA hidden for the office
   to fill in).
5. **Check** with `python check_deploy.py` (step 7), then open the site:
   Daily Devotional, Branches and Resources are in the menu, and the admin
   menu has the new sections.

Optional settings, in `local_settings.py` or the environment as in step 4:
`LAIF_CONTACT_NOTIFY` — an address told of each new contact message;
`LAIF_UTC_OFFSET_HOURS` — when the devotional and the day's reading turn over
(default 3, Kuwait time). The contact form now confirms the sender's email
with a passcode, so the mail settings from step 4 must be working.

The Listen button uses the reader's own phone or computer to speak, so there
is nothing to install or pay for on the server.

## Afterwards

**Uploading new code.** Replace the changed files, then press **Restart** on the
Setup Python App page. Passenger keeps the old code in memory until you do.

**Anything the app writes.** `laif_app/static/uploads/` now also holds project cover
photographs and every gallery photograph, alongside members’ portfolio
photographs and profile pictures. It is not in the zip beyond an empty
placeholder and it is excluded from git, so **back it up separately** — with the
database — before any redeploy. Everything else can be rebuilt from the
repository.

**Database changes.** There is no migration tool. `laif_app/seed.py` runs
`sync_columns()` at every start, which adds columns a model gained but the table
lacks. It only ever adds; renaming or retyping a column is a manual job.

**Serving the photographs faster.** Every image currently passes through Python.
If the site feels slow, an `.htaccess` in the application root will hand
`/images` and `/static` straight to Apache:

```apache
RewriteEngine On
RewriteRule ^(images|laif_app/static)/ - [L]
```

**If the log fills with `RecursionError: maximum recursion depth exceeded`**, and
the repeated line is `imp.load_source('wsgi', 'passenger_wsgi.py')`. The
Application startup file is set to `passenger_wsgi.py`, so cPanel's stub is
loading itself. Set it to `app.py` and press Restart.

**If pip reports "Could not find a version that satisfies...".** A pinned
version does not exist for this server's Python. The version list in the error
shows what is available; the highest entry that pip did not reject is the one to
use. `ERROR: Ignored the following versions that require a different python
version` names the interpreter's limit.

**If the site shows a 500.** Read `stderr.log` in the application root — the
warnings from `passenger_wsgi.py` about unset variables appear there too.

## Known limits

- `MAX_CONTENT_LENGTH` is 128 MB, since a gallery batch is several photographs at
  once, but shared hosts often cap uploads lower. If
  large video uploads fail with a server error rather than the app's own "file
  is too large" message, the host's limit is the one being hit.
- Uploaded pictures are re-encoded on arrival, which takes a second or two per
  photograph. A large gallery batch can therefore take a while to come back; that
  is the resizing, not a hang.
- Sign-up does not enforce a minimum password length; password *reset* requires
  eight characters. Worth making consistent when you next touch that code.
