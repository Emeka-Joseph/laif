# Deploying LAIF Community on the VPS

Written for the church's server: **Namecheap VPS Pulsar, AlmaLinux 9**.

| | |
|---|---|
| Domain | `laifchurchglobal.org` |
| Server IP | `104.207.67.43` |
| Operating system | AlmaLinux 9, 64-bit (already installed — nothing to reinstall) |
| Sign-in | user `root`, the password from Namecheap's **Hosting Welcome Email** (also under **Hosting List → Manage**), SSH port 22 |
| Management | *User-Responsible*: Namecheap keeps the machine on; the software, updates and backups are ours. This guide sets those up once, and then they run by themselves. |

On shared hosting cPanel did several jobs for you. On a VPS each job is a
program you install once, by typing commands. Every command here is given in
full — copy, paste (right-click in the PowerShell window), Enter.

```
visitor ──https──▶ Nginx ──▶ Gunicorn (the app) ──▶ MariaDB (the database)
                     │
                     └── serves pictures and files straight from disk
```

- **Nginx** faces the internet, handles https and hands out pictures.
- **Gunicorn** runs the app (cPanel's Passenger did this before).
- **MariaDB** is the database (the same MySQL kind as on cPanel).
- **systemd** keeps the app running and restarts it with the server.

Allow about an hour and a half, plus waiting for the domain to switch over.
**Keep the shared hosting running** until the VPS has been working on the
domain for a few days — and read the last section before ever cancelling it.

---

## 0. Before you start

You need:

1. **The root password**, from the Hosting Welcome Email.
2. **`laif-full-nov2026.zip`**, in the project folder on your computer.
3. **The old cPanel login**: step 6 brings the members, posts and uploads
   across from the live site.

You will use two PowerShell windows (Start → type *PowerShell*):

- **The server window**, signed in to the VPS. Its prompt looks like
  `[root@server1 ~]#`. Most commands go here.
- **Your computer's window**, prompt `PS C:\Users\...>`. Only used to send
  files to the server (marked *On your computer*).

## 1. Connect to the server

In the first PowerShell window:

```powershell
ssh root@104.207.67.43
```

Type `yes` the first time it asks about the fingerprint, then the root
password (nothing appears as you type it — that is normal; right-click pastes
it). You are in when the prompt ends with `#`. This is now the server window.

## 2. Update the server, install the programs, switch on the firewall

```bash
dnf -y update
reboot
```

The connection closes. Wait a minute, then `ssh root@104.207.67.43` again.

```bash
dnf -y install epel-release dnf-plugins-core
dnf config-manager --set-enabled crb
dnf -y install python3 python3-pip mariadb-server nginx certbot python3-certbot-nginx unzip nano tar firewalld policycoreutils-python-utils dnf-automatic cronie
```

The firewall — afterwards only SSH (for you) and the website get in:

```bash
systemctl enable --now firewalld
firewall-cmd --permanent --add-service=http --add-service=https
firewall-cmd --reload
firewall-cmd --list-services
```

The last line must include `ssh http https`.

Security fixes, installed by themselves every day, and the scheduler the
nightly backup uses:

```bash
sed -i 's/^upgrade_type = default/upgrade_type = security/' /etc/dnf/automatic.conf
systemctl enable --now dnf-automatic-install.timer
systemctl enable --now crond
```

## 3. Create the database

```bash
systemctl enable --now mariadb
mysql_secure_installation
```

It asks a few questions. Press **Enter** at the first (there is no password
yet), then answer **Y** to every question **except** *Change the root
password?*, where you answer **n**. (MariaDB's root then only lets in the
server's own root user, which is what the nightly backup uses.)

Then:

```bash
mysql
```

At the `MariaDB [(none)]>` prompt paste these lines — first change
`CHOOSE-A-STRONG-PASSWORD` to a real password and write it down:

```sql
CREATE DATABASE laifdb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'laif'@'localhost' IDENTIFIED BY 'CHOOSE-A-STRONG-PASSWORD';
GRANT ALL PRIVILEGES ON laifdb.* TO 'laif'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

## 4. Put the site on the server

**On your computer** (the second PowerShell window):

```powershell
cd $env:USERPROFILE\Desktop\laif
scp laif-full-nov2026.zip root@104.207.67.43:/root/
```

It asks for the root password, then shows the upload. (FileZilla works too:
Host `sftp://104.207.67.43`, user `root`, port `22`; drop the zip into `/root`.)

**In the server window:**

```bash
useradd --system --home-dir /srv/laif --shell /sbin/nologin laif
mkdir -p /srv/laif
unzip -o /root/laif-full-nov2026.zip -d /srv/laif
mkdir -p /srv/laif/laif_app/static/uploads
chown -R laif:laif /srv/laif
cd /srv/laif
sudo -u laif python3 -m venv /srv/laif/venv
sudo -u laif /srv/laif/venv/bin/pip install --upgrade pip
sudo -u laif /srv/laif/venv/bin/pip install -r /srv/laif/requirements-vps.txt
```

The site lives in `/srv/laif` and runs as its own user, `laif`, which can
touch nothing else on the server.

**SELinux.** AlmaLinux has a second lock beside file permissions, called
SELinux, which decides which program may touch which files. Type:

```bash
getenforce
```

If it says `Enforcing` or `Permissive`, run these (the last one takes about
half a minute). If it says `Disabled`, skip them.

```bash
semanage fcontext -a -t httpd_sys_content_t "/srv/laif/laif_app/static(/.*)?"
semanage fcontext -a -t httpd_sys_content_t "/srv/laif/images(/.*)?"
semanage fcontext -a -t bin_t "/srv/laif/venv/bin(/.*)?"
restorecon -R /srv/laif
setsebool -P httpd_can_network_connect 1
```

They let Nginx read the pictures and pass visitors on to the app — without
them the site shows *502 Bad Gateway* and no pictures.

## 5. The settings

```bash
cp /srv/laif/local_settings.example.py /srv/laif/local_settings.py
nano /srv/laif/local_settings.py
```

`nano` is a simple editor: move with the arrow keys, type over the values
between the quotes, then **Ctrl+O**, Enter to save and **Ctrl+X** to leave.

The mail settings and the secret key are the ones the live site uses: in the
old cPanel they are in the site's `local_settings.py` or `.env` (File Manager),
or under **Setup Python App → Environment variables**.

| Setting | Value |
|---|---|
| `LAIF_DB_USER` | `laif` |
| `LAIF_DB_PASSWORD` | the password from step 3 |
| `LAIF_DB_NAME` | `laifdb` |
| `LAIF_DB_HOST` | `localhost` |
| `LAIF_SECRET_KEY` | the live site's — so members stay signed in after the move |
| `LAIF_ADMIN_EMAIL`, `LAIF_ADMIN_PASSWORD` | the admin sign-in (only used if the database is empty) |
| `LAIF_OTP_SHOW_IN_UI` | `0` |
| `LAIF_SMTP_HOST`, `LAIF_SMTP_PORT`, `LAIF_SMTP_USER`, `LAIF_SMTP_PASSWORD`, `LAIF_MAIL_SENDER` | the live site's mail settings (for Gmail: `smtp.gmail.com`, `587`, the Gmail address, its app password, the Gmail address) |
| `LAIF_BEHIND_PROXY` | **`1`** — important on the VPS: links in emails come out as `https://` |

Only if there is no old key to reuse, make a new one with
`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.

Then lock the file so only the site can read it:

```bash
chown laif:laif /srv/laif/local_settings.py
chmod 600 /srv/laif/local_settings.py
```

## 6. Bring the live site's data across

**In the old cPanel:**

1. **phpMyAdmin** → click the site's database on the left → **Export** →
   *Quick*, *SQL* → **Export**. Rename the downloaded file to `laifdb.sql`.
2. **File Manager** → the site's folder → `laif_app` → `static` → right-click
   `uploads` → **Compress** → *Zip Archive* → then right-click `uploads.zip` →
   **Download**.

**On your computer**, where the two files were downloaded:

```powershell
cd $env:USERPROFILE\Downloads
scp laifdb.sql uploads.zip root@104.207.67.43:/root/
```

**In the server window:**

```bash
mysql laifdb < /root/laifdb.sql
unzip -o /root/uploads.zip -d /srv/laif/laif_app/static/
chown -R laif:laif /srv/laif/laif_app/static/uploads
```

When the app starts in the next step it brings this copy up to the new
release by itself — new tables, new columns, the starting content — and keeps
every member, post and photo. (Anything added on the old site after this
export is brought across again on switch-over day, step 9.)

## 7. Check, then start the app

```bash
cd /srv/laif && sudo -u laif venv/bin/python check_deploy.py
```

It tests the settings, the database and the mail login, and says plainly what
is wrong if anything is. When it passes:

```bash
cp /srv/laif/vps/laif.service /etc/systemd/system/laif.service
systemctl daemon-reload
systemctl enable --now laif
systemctl status laif --no-pager
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/
```

`active (running)` in green, and `200` on the last line, mean the app is up.

## 8. Put Nginx in front

The site file already carries the domain and the server's IP.

```bash
cp /srv/laif/vps/nginx-laif.conf /etc/nginx/conf.d/laif.conf
nginx -t
systemctl enable nginx
systemctl restart nginx
```

`nginx -t` must say *syntax is ok* and *test is successful*.

**Try it now:** open **http://104.207.67.43** in your browser. The site
appears (without the padlock yet). Sign in at `http://104.207.67.43/admin/login`
and look around — the members, the devotionals, the pictures — before the
domain is switched.

## 9. Switch-over day: point the domain at the VPS

### a. Bring the latest data across

If anything was added on the old site since step 6 (a new member, a post),
export `laifdb.sql` and `uploads.zip` again as in step 6, send them with the
same `scp` line, and then in the server window:

```bash
systemctl stop laif
mysql -e "DROP DATABASE laifdb; CREATE DATABASE laifdb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql laifdb < /root/laifdb.sql
unzip -o /root/uploads.zip -d /srv/laif/laif_app/static/
chown -R laif:laif /srv/laif/laif_app/static/uploads
systemctl start laif
```

From here on, make changes on the new site only.

### b. Find where the domain's records are kept

Namecheap → **Domain List** → **Manage** beside `laifchurchglobal.org` →
look at **NAMESERVERS**:

- **Namecheap BasicDNS** → the records are on the **Advanced DNS** tab.
- **Custom DNS** with `dns1.namecheaphosting.com` / `dns2.namecheaphosting.com`
  → the records are in the **old cPanel → Zone Editor → Manage**.

Write down the IP the `@` A record shows now (the record for the bare
domain, `laifchurchglobal.org.` in cPanel). That is the **old server's IP**;
you need it just below.

### c. Keep email where it is — check this first

Church email (any `@laifchurchglobal.org` mailboxes) must not follow the
website to the VPS, which has no mail server. Look at the **MX** record (on
Namecheap's Advanced DNS tab it sits lower down, under **MAIL SETTINGS**):

- It points to an outside service (`…privateemail.com`, `…google.com`,
  `…outlook.com`): email does not depend on this switch. Go on to **d**.
- It points to **`mail.laifchurchglobal.org`**: look at the `mail` record.
  An **A** record with the old server's IP is fine. A **CNAME** pointing to
  `laifchurchglobal.org` would follow the website — delete it and add an
  **A** record: host `mail`, value the old server's IP.
- It points to **`laifchurchglobal.org`** itself: first add an **A** record
  `mail` → the old server's IP (unless one is there), then change the MX
  value to `mail.laifchurchglobal.org`.

Do the same for `webmail` if it is a CNAME of the domain. Leave the TXT
records (SPF and the like) as they are.

### d. Point the website at the VPS

- The **A** record for `@` → `104.207.67.43`.
- `www`: an **A** record → `104.207.67.43`; a **CNAME** to
  `laifchurchglobal.org` → leave it, it follows `@`.
- Delete any **AAAA** records for `@` or `www`: they would keep sending some
  visitors to the old server.

The change spreads within minutes to a few hours. At
<https://dnschecker.org> both `laifchurchglobal.org` and
`www.laifchurchglobal.org` should show `104.207.67.43`, and the MX check
should show what it showed before. Send a test message to a church mailbox
to be sure email still arrives.

## 10. Switch on https

Once both names show the new IP:

```bash
certbot --nginx -d laifchurchglobal.org -d www.laifchurchglobal.org --redirect --agree-tos --register-unsafely-without-email
systemctl enable --now certbot-renew.timer
certbot renew --dry-run
```

The padlock is on, and plain `http://` now redirects to `https://`. The
certificate lasts three months and the timer renews it by itself; the dry run
proves that it can. (No email address is needed: Let's Encrypt no longer
sends expiry reminders, which is what the address was for.)

## 11. Nightly backups

On a User-Responsible VPS nobody backs up for you.

```bash
echo '30 2 * * * root bash /srv/laif/vps/backup.sh' > /etc/cron.d/laif-backup
bash /srv/laif/vps/backup.sh && ls -lh /srv/backups
```

Every night at 02:30 (server time) the database, the uploads and the settings
are saved to `/srv/backups`, keeping two weeks. Now and then copy them to your
own computer — a backup that lives only on the server is lost with the server.
**On your computer:**

```powershell
scp -r root@104.207.67.43:/srv/backups $env:USERPROFILE\Desktop\laif-backups
```

---

## Updating the site later

Send the update zip from your computer
(`scp laif-update-NAME.zip root@104.207.67.43:/root/`), then in the server
window:

```bash
unzip -o /root/laif-update-NAME.zip -d /srv/laif
chown -R laif:laif /srv/laif
cd /srv/laif && sudo -u laif venv/bin/pip install -r requirements-vps.txt
systemctl restart laif
```

New tables and columns are added on that restart. Uploads and settings are
never in an update zip, so nothing of the office's work is overwritten.

Once a month or so, apply all updates and restart the server (the daily
updates are security fixes only):

```bash
dnf -y update && reboot
```

## When something goes wrong

| What you see | What to do |
|---|---|
| **502 Bad Gateway** | Is the app running? `systemctl status laif --no-pager`. If not, `journalctl -u laif -n 50 --no-pager` shows why — usually a typo in `local_settings.py`; fix it, then `systemctl restart laif`. If it *is* running, SELinux is blocking Nginx: `setsebool -P httpd_can_network_connect 1`. |
| **Pictures missing (403/404)** | `restorecon -R /srv/laif`, `chown -R laif:laif /srv/laif`, then `systemctl reload nginx`. |
| **`status=203/EXEC`** in `systemctl status laif` | The SELinux commands of step 4 were skipped: run them, then `systemctl restart laif`. |
| **`bind() to 0.0.0.0:80 failed (98: Address already in use)`** from Nginx | Another web server came with the image: `systemctl disable --now httpd`, then `systemctl restart nginx`. |
| **`Unknown collation: 'utf8mb4_0900_ai_ci'`** when importing | The old host ran MySQL 8. `sed -i 's/utf8mb4_0900_ai_ci/utf8mb4_unicode_ci/g' /root/laifdb.sql` and import again. |
| **`Access denied for user 'laif'`** | The password in `local_settings.py` is not the one from step 3. |
| **certbot fails for www** | `www` does not show the new IP yet (step 9d); wait and run it again. |
| **"Request Entity Too Large"** on a big upload | The `client_max_body_size` line is missing; repeat step 8. |
| **Passcode emails do not arrive** | `cd /srv/laif && sudo -u laif venv/bin/python check_deploy.py` names the mail problem. |
| **Links in emails start with `http://`** | `LAIF_BEHIND_PROXY = "1"` is missing from `local_settings.py`; add it, then `systemctl restart laif`. |
| **An old style after an update** | Wait an hour or press Ctrl+F5: browsers keep the style sheet for up to an hour. |
| **Locked out of SSH** | Namecheap → Hosting List → Manage → **Go to VPS Panel** (SolusVM) has a console and can reset the root password. |

Useful commands:

| | |
|---|---|
| Restart the site | `systemctl restart laif` |
| The site's log, live | `journalctl -u laif -f` (Ctrl+C to stop) |
| Nginx's error log | `tail -n 50 /var/log/nginx/error.log` |
| SELinux refusals | `ausearch -m avc -ts recent` |
| Is everything running? | `systemctl status laif nginx mariadb --no-pager` |
| Free disk space | `df -h /` |

## Making SSH safer (once everything works)

Signing in with a key instead of the root password stops password guessing.
**On your computer:**

```powershell
ssh-keygen -t ed25519
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh root@104.207.67.43 "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

Press Enter at the questions (a passphrase is optional but good). From then on
`ssh root@104.207.67.43` lets you in without the password. Keep the root
password somewhere safe anyway, for the VPS Panel's console.

## Before cancelling the shared hosting

Wait until the VPS has run the site for a few days, then check two things —
cancelling the shared hosting removes everything that still lives on it:

1. **Email.** If the MX check in step 9c pointed at the old server, the church
   mailboxes live on the shared hosting. Move them first (for example to
   Namecheap Private Email), or keep the hosting for email.
2. **The domain's records.** If they are kept in the old cPanel's Zone Editor
   (step 9b), switch the domain to **Namecheap BasicDNS** first and enter the
   records again on the **Advanced DNS** tab: `@` and `www` → `104.207.67.43`,
   plus whatever the email needs.

Take one last phpMyAdmin export and a download of the old site's files before
the hosting goes.
