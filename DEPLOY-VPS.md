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
CREATE DATABASE IF NOT EXISTS laifdb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER USER 'laif'@'localhost' IDENTIFIED BY 'mYREALPASSWORD';
GRANT ALL PRIVILEGES ON laifdb.* TO 'laif'@'localhost';
FLUSH PRIVILEGES;
SHOW DATABASES;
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
export is brought across again just before the domain is switched, step 9.)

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
 
## 9. Point the domain at the VPS

**Do this only after `http://104.207.67.43` shows the site properly** (step 8).
From now on, make changes on the new site only. If something was added on the
old site after the export in step 6, repeat step 6 first (stop the app with
`systemctl stop laif`, drop and recreate the database as below, import again,
then `systemctl start laif`):

```bash
mysql -e "DROP DATABASE laifdb; CREATE DATABASE laifdb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

### a. Change the domain's records (in your browser, at Namecheap)

1. **Domain List** → **Manage** beside `laifchurchglobal.org`.
2. In the **NAMESERVERS** box choose **Namecheap BasicDNS** (if it says
   something else) and click the green tick.
3. Open the **Advanced DNS** tab. Under **Host Records** delete everything
   listed (the parking page, URL redirect, any CNAME or AAAA records).
4. **Add New Record** twice, saving each with the green tick:

| Type | Host | Value |
|---|---|---|
| A Record | `@` | `104.207.67.43` |
| A Record | `www` | `104.207.67.43` |

This assumes the church has no mailboxes on the domain yet. If some exist on
the old hosting, move them first (see the last section), or they stop working.

### b. Wait until both names point here

It usually takes 5 to 60 minutes, sometimes a few hours. Check in PowerShell
**on your computer**, one line at a time:

```powershell
ipconfig /flushdns
```
```powershell
nslookup laifchurchglobal.org
```
```powershell
nslookup www.laifchurchglobal.org
```

Both must show `104.207.67.43` under "Address". Otherwise wait 15 minutes and
repeat. Do not go on before they do.

## 10. Switch on https

In the server window:

```bash
certbot --nginx -d laifchurchglobal.org -d www.laifchurchglobal.org --redirect --agree-tos --register-unsafely-without-email
```

Answer **Y** if it asks about sharing your email. After "Congratulations", one
line at a time:

```bash
systemctl enable --now certbot-renew.timer
```
```bash
certbot renew --dry-run
```

The dry run must end with *all simulated renewals succeeded*. Now open
**https://laifchurchglobal.org**: the padlock shows and plain `http://`
jumps to `https://`. The certificate lasts three months and the timer renews
it by itself.

## 11. Nightly backups

On a User-Responsible VPS nobody backs up for you. In the server window, one
line at a time:

```bash
echo '30 2 * * * root bash /srv/laif/vps/backup.sh' > /etc/cron.d/laif-backup
```
```bash
bash /srv/laif/vps/backup.sh && ls -lh /srv/backups
```

The last line must list three files: the database, the uploads and the
settings. Every night at 02:30 (server time) they are saved to `/srv/backups`,
keeping two weeks. Now and then copy them to your own computer — a backup that
lives only on the server is lost with the server. **On your computer:**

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
| **certbot fails for www** | `www` does not show the new IP yet (step 9b); wait and run it again. |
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

1. **Email.** If the church has mailboxes on the shared hosting, they stop
   working when it is cancelled (and when the domain's records were replaced
   in step 9). Move them first (for example to Namecheap Private Email), or
   keep the hosting for email.
2. **Other addresses on the domain.** Anything other than the website (a
   `mail.` or `webmail.` name, say) was removed from the records in step 9
   and has to be added again on the **Advanced DNS** tab if it is still used.

Take one last phpMyAdmin export and a download of the old site's files before
the hosting goes.
