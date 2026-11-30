# Deploying to AWS

One EC2 instance serves the agent's API and the web page over HTTPS.

| Script | What it does |
|---|---|
| `deploy/aws/deploy.sh` | Launches the instance (or prints the address of the running one) |
| `deploy/aws/update.sh` | Pulls the latest pushed code onto the instance and restarts the server |
| `deploy/aws/teardown.sh` | Deletes the instance, its disk, the firewall group and the key pair |

Settings are environment variables: `DOMAIN` (default `agentx.kairx.dev`, empty for none), `REGION` (default `ap-southeast-2`), `BRANCH` (the current git
branch, which must be pushed), `INSTANCE_TYPE` (default `t4g.small`).

## What runs on the instance

- **OS:** Ubuntu 24.04 on ARM (`t4g.small`, 2 vCPU, 2 GB), with a 12 GB encrypted disk.
- **The server:** `python -m server --host 127.0.0.1` runs as the `agentx` user, a systemd service that restarts on failure.
- **Caddy** is the only public entry point. It serves `https://<ip-with-dashes>.sslip.io` with a Let's Encrypt certificate and proxies it, WebSockets included, to the server. The page needs HTTPS: browsers only allow the microphone on secure pages.
- **Firewall:**
  - ports 80 and 443 are open to everyone;
  - port 22 is open only to the deployer's current address, which `update.sh` refreshes.
- **Setup log:** `/var/log/agentx-setup.log`. Server log: `journalctl -u agentx`.

## Notes

- **The API needs no key.** The server listens only on the instance itself, and Caddy exposes it, so judges can open the page directly. To require a key, add `--api-key` to the service and enter the key in the page's "API key" box.
- **Speech:** the page uses the browser's own speech recognition (Chrome, Edge). Server-side Vosk isn't installed on the instance.
- **Fixed address:** the instance has an Elastic IP, so its address survives stop and start. `teardown.sh` releases it.
- **Domain:** `agentx.kairx.dev` has an `A` record pointing at the Elastic IP, at the registrar (Spaceship). The sslip.io name keeps working too.
