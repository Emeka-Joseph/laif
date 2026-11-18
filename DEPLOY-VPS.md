# Deploying LAIF Community on a VPS (Namecheap VPS Pulsar)

For a first VPS. On shared hosting cPanel did several jobs for you; on a VPS
you set them up once, by typing commands, and then they look after
themselves. Every command is given in full — copy, paste, Enter.

What runs on the server:

```
visitor ──https──▶ Nginx ──▶ Gunicorn (the app) ──▶ MariaDB (the database)
                     │
                     └── serves pictures and files straight from disk
```

- **Nginx** faces the internet, handles https and hands out pictures.
- **Gunicorn** runs the app (cPanel's Passenger did this before).
- **MariaDB** is the database (the same MySQL kind as on cPanel).
- **systemd** keeps the app running and restarts it with the server.

Allow about an hour, plus waiting for the domain to switch over.

---

## 0. Before you start

You need:

1. **The server's IP address and root password.** Namecheap emails them when
   the VPS is ready. They are also in your Namecheap account under
   **Hosting List → (the VPS) → Manage**.
2. **The operating system: Ubuntu 24.04 LTS.** Choose it when ordering. If
   the server came with something else, reinstall it from the VPS's Manage
   page (choose Ubuntu 24.04, 64-bit). This guide is written for Ubuntu.
   If you bought the VPS **with cPanel/WHM**, this guide is not the right
   one — say so and follow a cPanel route instead.
3. **`laif-full-nov2026.zip`** — the whole site, from the project folder.
4. **FileZilla** (free, from filezilla-project.org) to copy files to the
   server, as you may have done with FTP before.
5. **If the site is already live on shared hosting**, the old cPanel login:
   step 6 brings its members, posts and uploads across.

Keep the shared hosting running until the VPS has been working on the domain
for a few days.

## 1. Connect to the server

On Windows 10 or 11, open **PowerShell** (Start → type PowerShell) and type,
with your server's IP:

```powershell
ssh root@203.0.113.10
```

Type `yes` the first time it asks about the fingerprint, then the root
password (nothing appears as you type it — that is normal). You are in when
the prompt ends with `#`. Everything below is typed in this window.

To copy files, open FileZilla: **Host** `sftp://203.0.113.10`, **Username**
`root`, **Password** the root password, **Port** `22`, then **Quickconnect**.

## 2. Update the server and switch on the firewall

```bash
apt update && apt upgrade -y
apt install -y python3-venv python3-pip mariadb-server nginx certbot python3-certbot-nginx unzip ufw unattended-upgrades
ufw allow OpenSSH
ufw allow 'Nginx Full'
ufw --force enable
```

If a pink or blue screen asks which services to restart, press Enter.
The firewall now lets in only SSH (for you) and the website.
`unattended-upgrades` installs security fixes by itself every day.

## 3. Create the database

```bash
mysql
```

At the `MariaDB [(none)]>` prompt, paste these four lines — change
`CHOOSE-A-STRONG-PASSWORD` to a real one and write it down:

```sql
CREATE DATABASE laifdb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'laif'@'localhost' IDENTIFIED BY 'CHOOSE-A-STRONG-PASSWORD';
GRANT ALL PRIVILEGES ON laifdb.* TO 'laif'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

## 4. Put the site on the server

In FileZilla, upload `laif-full-nov2026.zip` into `/root` (the folder it opens
in). Then, in PowerShell:

```bash
adduser --system --group --home /srv/laif --no-create-home laif
mkdir -p /srv/laif
unzip -o /root/laif-full-nov2026.zip -d /srv/laif
mkdir -p /srv/laif/laif_app/static/uploads
chown -R laif:laif /srv/laif
sudo -u laif python3 -m venv /srv/laif/venv
sudo -u laif /srv/laif/venv/bin/pip install --upgrade pip
sudo -u laif /srv/laif/venv/bin/pip install -r /srv/laif/requirements-vps.txt
```

The site lives in `/srv/laif` and runs as its own user, `laif`, which can
touch nothing else on the server.

## 5. The settings

```bash
cp /srv/laif/local_settings.example.py /srv/laif/local_settings.py
nano /srv/laif/local_settings.py
```

`nano` is a simple editor: move with the arrow keys, type over the values,
then **Ctrl+O**, Enter to save and **Ctrl+X** to leave. Set:

| Setting | Value |
|---|---|
| `LAIF_DB_USER` | `laif` |
| `LAIF_DB_PASSWORD` | the password from step 3 |
| `LAIF_DB_NAME` | `laifdb` |
| `LAIF_DB_HOST` | `localhost` |
| `LAIF_SECRET_KEY` | a long random string — or the old site's, so members stay signed in |
| `LAIF_ADMIN_EMAIL`, `LAIF_ADMIN_PASSWORD` | the admin sign-in (only used when the database is empty) |
| `LAIF_OTP_SHOW_IN_UI` | `0` |
| `LAIF_SMTP_HOST`, `LAIF_SMTP_PORT`, `LAIF_SMTP_USER`, `LAIF_SMTP_PASSWORD`, `LAIF_MAIL_SENDER` | the mail settings — the same as on the old site (DEPLOY.md, step 4, explains them; Gmail works from a VPS) |
| `LAIF_BEHIND_PROXY` | `1` — **important on a VPS** |

A random secret key: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`

Then lock the file so only the site can read it:

```bash
chown laif:laif /srv/laif/local_settings.py
chmod 600 /srv/laif/local_settings.py
```

## 6. Bring the existing site across (skip for a brand-new site)

**On the old cPanel:**

1. **phpMyAdmin** → click the site's database on the left → **Export** →
   *Quick*, *SQL* → **Export**. You get a file such as `laifuser_laifdb.sql`.
2. **File Manager** → open the site's folder → `laif_app/static` →
   right-click `uploads` → **Compress** → *Zip* → download `uploads.zip`.
   If there is a `doc` folder beside it, download that too.

**Upload both to `/root` with FileZilla**, then:

```bash
mysql laifdb < /root/laifuser_laifdb.sql
unzip -o /root/uploads.zip -d /srv/laif/laif_app/static/
chown -R laif:laif /srv/laif/laif_app/static
```

(Use the real `.sql` file name.) When the app starts in the next step it
brings the old database up to this release by itself — new tables, new
columns, the starting content — and keeps every member, post and photo.

## 7. Check, then start the app

```bash
cd /srv/laif && sudo -u laif venv/bin/python check_deploy.py
```

It tests the settings, the database and the mail login, and says plainly
what is wrong if anything is. When it passes:

```bash
cp /srv/laif/vps/laif.service /etc/systemd/system/laif.service
systemctl daemon-reload
systemctl enable --now laif
systemctl status laif --no-pager
```

`active (running)` in green means the app is up. (Press `q` if the status
stays on screen.)

## 8. Put Nginx in front

Replace `example.org` with the real domain, without `www.`:

```bash
cp /srv/laif/vps/nginx-laif.conf /etc/nginx/sites-available/laif
sed -i 's/example\.org/YOURDOMAIN.org/g' /etc/nginx/sites-available/laif
ln -sf /etc/nginx/sites-available/laif /etc/nginx/sites-enabled/laif
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx
```

`nginx -t` must say *syntax is ok* and *test is successful*.

**Try it now:** open `http://203.0.113.10` (the server's IP) in your browser.
The site appears, without the padlock yet. Sign in to `/admin/login` and
look around before the domain is switched.

## 9. Point the domain at the server

In your Namecheap account: **Domain List → Manage** beside the domain.

- If **Nameservers** says *Namecheap BasicDNS*: go to **Advanced DNS**.
- If it says *Custom DNS* with Namecheap hosting servers
  (`dns1.namecheaphosting.com`…): the records live in the **old cPanel →
  Zone Editor** instead.

There, change two **A records** to the VPS's IP: the one for `@` (or the bare
domain) and the one for `www`. **Leave the MX and other mail records alone**,
so email keeps working wherever it is today.

The change spreads within minutes to a few hours. Check at
<https://dnschecker.org> — the domain should show the VPS's IP.

## 10. Switch on https

Once the domain shows the new IP:

```bash
certbot --nginx -d YOURDOMAIN.org -d www.YOURDOMAIN.org --redirect --agree-tos -m you@example.com
```

(Your email goes to Let's Encrypt, for expiry warnings only.) The padlock is
on and plain `http://` now redirects to `https://`. The certificate renews
itself; `certbot renew --dry-run` proves that it can.

## 11. Nightly backups

On a self-managed VPS nobody backs up for you.

```bash
crontab -e
```

Choose `nano` if asked, go to the bottom and add this line, then save and
leave (Ctrl+O, Enter, Ctrl+X):

```
30 2 * * * bash /srv/laif/vps/backup.sh
```

Every night at 02:30 the database, the uploads and the settings are saved to
`/srv/backups`, keeping two weeks. Now and then, download the newest ones with
FileZilla to your own computer — a backup that lives only on the server is
lost with the server. Run it once by hand to see it work:
`bash /srv/laif/vps/backup.sh && ls -lh /srv/backups`.

---

## Updating the site later

Upload the update zip to `/root` with FileZilla, then:

```bash
unzip -o /root/laif-update-NAME.zip -d /srv/laif
chown -R laif:laif /srv/laif
sudo -u laif /srv/laif/venv/bin/pip install -r /srv/laif/requirements-vps.txt
systemctl restart laif
```

New tables and columns are added on that restart. Uploads and settings are
never in an update zip, so nothing of the office's work is overwritten.

## When something goes wrong

| What you see | What to do |
|---|---|
| **502 Bad Gateway** | The app is not running. `journalctl -u laif -n 50 --no-pager` shows why — usually a typo in `local_settings.py`. Fix it, then `systemctl restart laif`. |
| **Pictures missing (403/404)** | `chown -R laif:laif /srv/laif` and `systemctl reload nginx`. |
| **"Request Entity Too Large"** on a big upload | The `client_max_body_size` line is missing from the Nginx file; repeat step 8. |
| **Passcode emails do not arrive** | `cd /srv/laif && sudo -u laif venv/bin/python check_deploy.py` reports the mail problem. |
| **An old style after an update** | Wait an hour or press Ctrl+F5: browsers keep the style sheet for up to an hour. |
| **Links in emails start with http://** | `LAIF_BEHIND_PROXY = "1"` is missing from `local_settings.py`; add it and restart. |

Useful commands:

| | |
|---|---|
| Restart the site | `systemctl restart laif` |
| The site's log, live | `journalctl -u laif -f` (Ctrl+C to stop) |
| Nginx's error log | `tail -n 50 /var/log/nginx/error.log` |
| Is everything running? | `systemctl status laif nginx mariadb --no-pager` |
| Free disk space | `df -h /` |

## Making SSH safer (recommended once all is working)

Signing in with a key instead of the root password stops password guessing.
In PowerShell on **your own computer** (not the server):

```powershell
ssh-keygen -t ed25519
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh root@203.0.113.10 "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"
```

Press Enter at the questions (a passphrase is optional but good). From then
on `ssh root@203.0.113.10` lets you in without the password. Keep the root
password somewhere safe anyway: Namecheap's VPS panel has a console that uses
it if you ever lock yourself out.
