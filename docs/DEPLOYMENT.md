# Deployment

MedPlain is made for **one person on one computer**. For that, follow [INSTALLATION.md](INSTALLATION.md). This page is for people who want to run it in Docker, or who are thinking about a shared server.

## Do not put it on a network as it is

MedPlain has **no user accounts and no sign-in**. Anyone who can reach its address can read every stored report. By default it listens only on `127.0.0.1`, so only your own computer can connect. Do not change `MEDPLAIN_HOST` or the port line in `docker-compose.yml` to open it to others.

A shared or public service would need, at least: sign-in and separate data for each user, HTTPS, access records, managed keys and backups, a legal and privacy review for health information, and a security test. None of this exists in this version.

## Docker (optional)

You need Docker Desktop, or Docker Engine with the Compose plugin.

### 1. Make an encryption key

A container has no Windows Credential Manager, so you must provide the key. In PowerShell, in the MedPlain folder:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$b = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
Add-Content .env ("`nMEDPLAIN_ENCRYPTION_KEY=" + [Convert]::ToBase64String($b).Replace('+','-').Replace('/','_'))
```

Run this once only. Keep a copy of the key in a password manager. Without it, stored reports cannot be opened. Anyone who has both the key and the data can read the reports.

The normal Windows version reads the same `.env` file. If you use both on one computer, the Windows version will also use this key, and reports that it stored earlier with its own key will not open.

### 2. Start

```powershell
docker compose up -d --build
```

Open <http://127.0.0.1:8000>. To use another port, set `MEDPLAIN_PORT` in `.env`.

### 3. Stop, update, delete

```powershell
docker compose down                  # stop, keep reports
docker compose up -d --build         # after an update
docker compose down -v               # stop and DELETE all stored reports
```

### How the container is set up

- The port is published on `127.0.0.1` only.
- The program runs as a user without administrator rights. The file system is read-only, except for the data volume and `/tmp`.
- It stops with an error if no encryption key is set.
- `.env`, reports and test data are not copied into the image.
- `ORT_DISABLE_TELEMETRY=1` is set. The Linux version of ONNX Runtime, which the OCR engine uses, otherwise sends usage data to Microsoft.
- Memory is limited to 2 GB.

### Differences from the Windows version

- AI keys cannot be saved on the settings page. Put `MEDPLAIN_ANTHROPIC_API_KEY`, `MEDPLAIN_OPENAI_API_KEY` or `MEDPLAIN_GEMINI_API_KEY` in `.env`.
- An AI model on the same computer, such as Ollama, cannot be reached as `localhost` from the container. Use the Windows version for local models.

### What was tested

On 25 December 2026, on Windows 11 with Docker Engine 29.9.2 (Linux containers):

- The image was built (1.65 GB) and started. The home page and the status page answered.
- One digital PDF report was read, confirmed, explained in Nepali and exported as a PDF. It was still there after a restart.
- With the telemetry setting on, loading the OCR library made no outside connection. Without it, a connection to an outside address on port 443 was seen.

Not tested in the container: reading a photo or scan (only loading the OCR library was checked), the online sources, AI models, other processors such as ARM, and long use.

## Backups

Stop MedPlain and copy the `data` folder. For Docker, copy the `medplain-data` volume. A backup is useful only together with its key:

- **Windows:** the key is in Windows Credential Manager and is found through the file `store-id` in the data folder. A backup opens only under the same Windows account.
- **Docker, or `MEDPLAIN_KEY_SOURCE=env`:** the key is in `.env`. Store it apart from the backup.

Reports that you delete in MedPlain remain in older backups. Delete those too.

## Package versions

`backend/constraints.txt` holds the exact Python package versions that were tested, and both the setup script and the image use it. The page packages are fixed by `frontend/package-lock.json`.
