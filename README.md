# The home server's setup

This repository is the server. The box it runs on is replaceable: a new box
is made into the same server by running what is here.

## What is where

    host/playbook.yml     the server's own settings (Ansible): firewall, key
                          login, updates, time zone, Tailscale installed,
                          Docker installed, the three areas
    areas/<area>/<service>/compose.yml
                          one folder per service, one Compose file in it.
                          The areas are personal, work and sandbox
    apply.sh              makes the server match host/playbook.yml
    service.sh            create, start, stop and remove a service
    check.sh              proves the areas are kept apart and that a service
                          can be created, used and removed cleanly
    bootstrap.sh          the first commands on a new box

Data is not here. Each service's data is on the server at
/srv/data/<area>/<service>, kept when the service is removed unless you ask
for it to go.

## Everyday use

    ./apply.sh --check          show what would change, change nothing
    ./apply.sh                  make the server match the files
    ./service.sh new sandbox thing      make areas/sandbox/thing from the template
    ./service.sh up sandbox thing       start it
    ./service.sh down sandbox thing     stop it, keep its files and data
    ./service.sh remove sandbox thing   stop it and delete its folder, keep its data
    ./service.sh remove sandbox thing --data    and delete its data too
    sudo ./check.sh             run the separation and create-use-remove checks

The rule: nothing is set up on the server by hand. Change the files, run
apply.sh, commit.

## How things are kept apart

- A service runs in a container: its own software and files, sealed off
  from the server.
- Its data lives outside it, in /srv/data/<area>/<service>.
- Each area has its own private network (area-personal, area-work,
  area-sandbox). Services in one area can reach each other by name;
  services in different areas cannot reach each other.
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

## Rebuild proven

28 Dec 2026, on a fresh Ubuntu 26.04 virtual machine (Multipass on the Mac):
bootstrap.sh, then sudo ./check.sh, all 16 passed. Not proven there: the
hand steps above, and the Intel/AMD build (the virtual machine was ARM).

## Secrets

No passwords, keys or tokens in this repository. When a service needs one
it goes in Ansible Vault or in a file on the server that git ignores (.env).
