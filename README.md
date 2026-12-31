# The home server's setup

This repository is the server. The box it runs on is replaceable: a new box
is made into the same server by running what is here.

How the server is worked on and run, and how its data is handled, is in
[the operating model](docs/operating-model.md). Start there.

## What is where

    host/playbook.yml     the server's own settings (Ansible): firewall, key
                          login, updates, time zone, Tailscale installed,
                          Docker installed, the Compose projects, and the
                          server's side of the status page
    host/Caddyfile        the web server's settings: the way in to each view
    host/front-page.html  the front page: one line for each view
    host/status-collect.sh
                          the job that passes results to the status page
    host/drives.sh        the command that opens plugged-in drives, read-only
    compose-projects/<Compose project>/
                          a Compose project is a type of work, treated as
                          its own server: personal, work, sandbox and
                          photos. One more, infrastructure, holds what
                          several use cases need: the status page
    compose-projects/<Compose project>/<service>/compose.yml
                          one folder per service, one Compose file in it
    compose-projects/<Compose project>/compose.yml
                          joins that project's services into one. Written
                          by service.sh, never by hand
    docs/                 the operating model, what lives where, data
    apply.sh              makes the server match host/playbook.yml
    service.sh            create, start, stop and remove a service
    check.sh              proves the Compose projects are kept apart, that a
                          service can be created, used and removed cleanly,
                          that the backup works, and that the status page
                          is on its one address and shows a job's report
    bootstrap.sh          the first commands on a new box
    nas/pull.sh           a copy of the script the NAS runs each night to pull
                          this server's data to itself (see Backup)
    nas/watch.sh          a copy of the script the NAS runs to notice if this
                          server goes quiet (see The status page)

Data is not here. Each service's data is on the server at
/srv/data/<Compose project>/<service>, kept when the service is removed unless you ask
for it to go.

## Everyday use

    ./apply.sh --check          show what would change, change nothing
    ./apply.sh                  make the server match the files
    ./service.sh new sandbox thing      make compose-projects/sandbox/thing from the template
    ./service.sh up sandbox thing       start it
    ./service.sh down sandbox thing     stop it, keep its files and data
    ./service.sh remove sandbox thing   stop it and delete its folder, keep its data
    ./service.sh remove sandbox thing --data    and delete its data too
    sudo ./check.sh             run every check
    sudo drives open            open the plugged-in drives, read-only
    sudo drives close           let go of them, before pulling one
    drives list                 what is open
    sudo dedupe status          what the de-dupe catalogue holds (docs/de-dupe.md)
    sudo dedupe import          bring the earlier scans into the catalogue
    sudo dedupe read nas        read the Photos folder into the catalogue. It carries on by itself
    sudo dedupe read <drive>    read an open drive, by its name from drives list
    sudo dedupe progress        how far each read has got
    sudo dedupe compare <drive> what on that drive is already on the NAS, and what is not
    sudo dedupe recheck         read 500 of the reused fingerprints again and see that they match
    sudo dedupe stop <place>    stop a read. Reading again carries on where it left off
    sudo dedupe view            make the small pictures and write the pages shown at /de-dupe/
    sudo dedupe act             act on the presses written down by the view. A press starts this by itself
    sudo docker compose ls      the Compose projects Docker is running

The rule: nothing is set up on the server by hand. Change the files, run
apply.sh, commit.

## Adding a Compose project

A Compose project is a type of work, so a new one is a change to the
operating model as well as to the setup. Agree it with the Owner first.
For a new one called <name>:

1. host/playbook.yml: add <name> to compose_projects, before infrastructure.
2. service.sh: add <name> to the list of names it accepts (two places on
   one line).
3. check.sh: add <name> to WORK, and to the line that says which Compose
   projects Docker lists (in alphabetical order, with the count).
4. Copy compose-projects/personal to compose-projects/<name> and change
   personal to <name> in both files. That gives it the test service the
   acceptance test looks for.
5. docs/: the operating model, the glossary and What lives where each say
   how many there are and name them.
6. Prove it in the test environment, then ./apply.sh and sudo ./check.sh.

Photos was added this way on 29 Dec 2026.

## How things are kept apart

- A service runs in a container: its own software and files, sealed off
  from the server.
- Its data lives outside it, in /srv/data/<Compose project>/<service>.
- Each Compose project has its own private network (personal-net, work-net,
  sandbox-net, photos-net, infrastructure-net). Services in one Compose project can reach each other by
  name; services in different Compose projects cannot reach each other.
- A service only sees the data folders its Compose file gives it.
- Docker publishes ports on 127.0.0.1 only unless a Compose file says
  otherwise (host/playbook.yml, daemon.json). A port published by Docker
  bypasses the ufw firewall, so never publish on 0.0.0.0. To reach a
  service from your own devices, publish it on the Tailscale address.

This is strong against accidents and mess. It is not a wall like separate
machines: everything shares one operating system.

## What cannot be kept in files, and is done by hand on a new box

- The board: firmware, and "power on after a power cut" in the firmware
  settings.
- Installing Ubuntu Server, the user and its password. Install with the
  network cable plugged in. If it was not, the machine has no IPv4 address
  until: `sudo netplan set ethernets.<name>.dhcp4=true` then
  `sudo netplan apply`.
- Joining Tailscale: `sudo tailscale up`, then turn key expiry off for the
  machine in the Tailscale admin page.
- Your own login key in ~/.ssh/authorized_keys (before password logins are
  turned off).
- This repository's deploy key: ~/.ssh/github_setup, added to the
  repository on GitHub under Settings, Deploy keys.
- Passwords for services: re-entered from Bitwarden into each service's
  .env file.
- On the NAS, in its admin page: a second scheduled task, run as root every
  15 minutes, holding nas/watch.sh, set to send its run details by email
  only when the script ends abnormally. The NAS's own email notification
  needs a mail account signed in on it.
- On the NAS, in its admin page (only if the NAS itself is replaced or
  reset): the shared folder ServerBackup, administrators only; NFS switched
  on, with a read-only rule on that folder for 192.168.20.5 (squash set to No mapping, so root here can read every copy;
  read-only still holds); a scheduled task run as root each night holding nas/pull.sh. Its
  first run makes the NAS's key and writes the public half to
  ServerBackup/vgt-1/nas_pull.pub, which goes in host/playbook.yml as
  nas_pull_key.
- On the NAS, in its admin page (only if the NAS itself is replaced or
  reset): for the shared folder homes, a read-only NFS rule for
  192.168.20.5, squash set to No mapping, with access to mounted subfolders
  allowed. A shared folder PhotosInbox, with a read and write NFS rule for
  192.168.20.5, squash set to Map all users to admin.
- After this server is rebuilt its own identity changes: put the new line
  from /etc/ssh/ssh_host_ed25519_key.pub into the NAS task (the line that
  starts `echo "$SERVER ssh-ed25519`) and into nas/pull.sh.

## The status page

One page that shows the state of every check: http://vgt-1/status, from
Matthew's own devices only. It is the service `status` in the infrastructure
Compose project. Gatus is the engine.

- The checks are one file: compose-projects/infrastructure/status/config.yaml.
  One entry is one check. The page sees a change within a minute; nothing
  is restarted.
- A job reports by writing a file in its own data folder,
  /srv/data/<Compose project>/<service>/report/<name>. First line: ok or
  failed. The lines after say what it ran on. The job needs no network.
- Every minute the server itself (host/status-collect.sh, run by a timer)
  passes each new report to the page. A job that has not reported for longer
  than its entry allows shows as late, within twice that time. Every ten minutes the same job runs
  the server's own checks: disk space, and the age of the newest backup copy.
  The page looks at one thing for itself: the house's internet connection.
  It connects to nothing on this server.
- No Compose project can reach the page, and the page cannot reach into
  them. The page is published on this machine only; the web server is the
  way in to it.
- The page cannot say that the server itself is down. The NAS does: every 15
  minutes it reads a time stamp this server writes each minute, through the
  login the nightly pull already uses, and emails once if the stamp has gone
  stale (nas/watch.sh).
- The page's token is in /etc/vgt-1/status.env, made by
  apply.sh. Not a password of Matthew's, and not in Bitwarden: a new one is
  made on a rebuild.

Limits: a failure is seen when the page is next looked at. Nothing reaches
Matthew if the house loses power or its internet. The page's history is on
the server only and can be remade.

## The web server

The one way in to everything Matthew looks at: http://vgt-1/ from his own
devices. Caddy, on the server itself, not in a container. Its settings are
host/Caddyfile, put in place by apply.sh.

- It listens on the server's Tailscale address only (/etc/vgt-1/web.env,
  written by apply.sh).
- A service that has a view publishes it on this machine only (127.0.0.1 and
  a port). The web server passes requests to it. So the web server joins no
  Compose project's network, and Docker publishes nothing anywhere else.
- The front page (host/front-page.html) lists the views. To add one:
  host/Caddyfile says how, at the top. Then ./apply.sh.
- Views are told apart by path: http://vgt-1/<name>/. A tool that cannot
  live under a path keeps its own port, and its path sends the browser
  there. The status page is one: http://vgt-1/status goes to port 8100.
- No padlock in the browser for now. Tailscale already encrypts everything
  between Matthew's devices and the server.

## The NAS connector

How this server reaches folders on the NAS. The rule (28 Dec 2026, changed
29 and 31 Dec 2026): each folder is named here, one at a time, and is
read-only. This server has no account on the NAS. The one exception is the
inbox: the Operator can write to it, and so can one run of one service,
the run a press on the de-dupe view starts (below).

- The folders are a list at the top of host/playbook.yml, nas_folders. One
  entry is one folder, read-only, at /mnt/nas/<name>. Then ./apply.sh.
- On the NAS, in its admin page, the shared folder also needs a rule (NFS)
  for this server's address, 192.168.20.5. That is a setting about access,
  so Matthew sets it.
- A service is given a folder by one line in its compose.yml, under volumes:
      - /mnt/nas/<name>:/nas/<name>:ro
  A service not given it cannot see it.
- Each link opens when it is first read, so the server starts with the NAS
  off. A service given a folder will not start while the NAS is off: it
  fails after about 20 seconds, it does not hang. It has to be started
  again once the NAS is back.
- The list holds four folders now:
  - serverbackup: the NAS's copies of this server's data (see Backup).
  - photos: the Photos folder, inside Matthew's home folder on the NAS.
  - dedupescans: the earlier de-dupe scans, also in his home folder.
  - photosinbox: the inbox (below).
- Photos and the scans sit inside the NAS's shared folder homes, and the NAS
  gives access by shared folder. So the NAS's rule covers all of homes,
  read-only, and this list is what keeps the server to the two folders
  named. Do not add another folder from homes without asking the Owner.

The inbox. An entry marked write: true is linked at /mnt/naswrite/<name>,
and /mnt/naswrite can be entered by root only. So the Operator, with sudo,
can copy files in, and no other login can reach it. A service may be given
it read-only, to check what has landed:
      - /mnt/naswrite/photosinbox:/nas/photosinbox:ro
One service is given it for writing: de-dupe-bring-in, in the photos Compose
project (31 Dec 2026). It is the de-dupe service with that one difference.
It is not left running: a press written down by the de-dupe view starts it
(dedupe-press.path, in host/playbook.yml), it adds the files to the inbox,
checks each one, and goes. It never overwrites or removes a file. The
acceptance test proves no other service has the NAS for writing.
The inbox is its own shared folder on the NAS, outside Photos, so nothing
in it is in the source of truth, or synced anywhere, until Matthew moves it
into Photos on the NAS.

## Drives

How a service reads a drive plugged into this server. Every drive is opened
read-only: the drive itself is set read-only, and so is each volume on it.
Nothing on this server can write to one.

- Plug the drive in, then: sudo drives open. It opens every USB drive at
  /mnt/drives/<name>. The same runs when the server starts.
- Before pulling a drive: sudo drives close.
- drives list shows what is open, and each volume's identity.
- A drive's name comes from the list at the top of host/playbook.yml,
  drive_names: the volume's identity and the name. Then ./apply.sh. A drive
  not on the list still opens, as unnamed-<part of its identity>, so naming
  is the only change a new drive ever needs.
- A service is given one drive by one line in its compose.yml, under volumes:
      - /mnt/drives/<name>:/drives/<name>:ro
  or every drive, including one plugged in later, by:
      - /mnt/drives:/drives:ro,rslave
  A service not given them cannot see them.
- The two-bay dock reports its own serial number for both bays, so a drive
  is known by its volume, not by the bay it is in.
- Some old drives were formatted in a case that counted in 4096-byte blocks.
  Read the usual way they show no volume. The command tries the usual way
  first, then that way. The two old photo drives (photos-1tb, photos-500gb)
  are like this.
- Opened: Mac (HFS+), Windows (NTFS, exFAT, FAT) and Linux volumes. Not
  opened: a newer Mac volume (APFS), which this server cannot read.

## Backup

The setup is this repository. The data is backed up by the NAS, which pulls:

- Each night the NAS (Synology "Photos", 192.168.20.2) logs in to this
  server as `nas-pull` and copies /srv/data into a dated folder:
  ServerBackup/vgt-1/copies/<date-time>. Files that have not changed are
  shared between dates, so a copy only costs the space of what changed.
- `nas-pull` has no password. Its one key can run one program, a read-only
  copy of /srv/data (rrsync), and nothing else.
- This server holds no NAS login and cannot write to that folder, so nothing on
  this server can change or erase the copies.
- This server reads the copies at /mnt/nas/serverbackup, a read-only link
  (NFS) the NAS allows from this server's address only. It is the first
  entry of the NAS connector. To restore, copy
  from there back into /srv/data.
- `sudo ./check.sh` proves it: a copy exists and is recent, a write and a
  delete from here both fail, and a deleted file comes back.

Limits: the copies sit on the one NAS, so they do not survive losing the
NAS. Nothing removes old copies yet. A live database must be dumped to a
file by its service before the pull; copying its live files is not safe.

Passwords: Bitwarden holds the master copy of every password. On this
server a service that needs one keeps it in a git-ignored .env file only it
can read. Ansible Vault only if host/playbook.yml itself ever needs one.

## Rebuild proven

28 Dec 2026, on a fresh Ubuntu 26.04 virtual machine (Multipass on the Mac):
bootstrap.sh, then sudo ./check.sh, every line passed. 29 Dec 2026, the same
again for the move to real Compose projects: a machine built the old way was
moved with ./apply.sh and every line passed. Not proven there: the hand
steps above, and the Intel/AMD build (the virtual machine was ARM).

## Secrets

No passwords, keys or tokens in this repository. Where they are kept is
under Backup, "Passwords".
