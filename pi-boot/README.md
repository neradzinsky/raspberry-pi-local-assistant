# Pi boot-card preparation

This folder is a **first-boot helper**, not an operating system image. Use it with a freshly flashed Raspberry Pi OS Lite 64-bit microSD card.

## 1. Flash the microSD card

Use Raspberry Pi Imager and choose **Raspberry Pi OS Lite (64-bit)**.

Open the customisation settings before writing and set:

- Hostname: `pi-assistant`
- A normal Linux username and a strong password
- Your Wi-Fi network and country, or plan to use Ethernet
- Your timezone and keyboard layout
- **Enable SSH**; public-key authentication is preferred

Write the card and let Imager verify it. Raspberry Pi OS uses Imager's customisation flow for initial username, Wi-Fi, locale, and SSH setup; do not put a legacy `wpa_supplicant.conf` file in `bootfs`.

## 2. Add this helper to the card

After Imager finishes, open the partition named `bootfs`. Copy the **contents** of [`bootfs`](bootfs) into the root of that partition. This adds a harmless SSH fallback file and the Pi installer at `assistant/install-local-assistant.sh`.

## 3. First boot and installation

Insert the card into the Pi, connect power, wait two minutes, then connect over SSH:

```text
ssh <your-username>@pi-assistant.local
```

If `.local` does not resolve on your network, use the Pi's IP address from your router.

Run the installer from the boot partition:

```text
sudo bash /boot/firmware/assistant/install-local-assistant.sh
```

The script prompts for the assistant's admin password, asks GitHub for credentials to clone the private repository, downloads the Q3 and Q4 local models, starts the services, and enables the kiosk.

## What this does not store

This boot folder contains no Wi-Fi password, system password, GitHub token, or assistant admin password. The installer generates service secrets directly on the Pi and writes them with restricted permissions.
