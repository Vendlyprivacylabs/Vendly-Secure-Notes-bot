# Secure Notes

Send encrypted notes that self-destruct after one view — as a Telegram Mini App.

**Zero logs. Zero data collection. We never see your content, your identity, or your IP.**

## How it works

1. You type a note in the Telegram Mini App
2. It's encrypted with AES-256-GCM **in your browser** before anything leaves your device
3. The ciphertext is sent to the server. The decryption key lives only in the URL fragment (`#...`) — it is **never sent in any HTTP request**
4. You share the link. The recipient opens it, the note decrypts locally in their browser, and is **immediately and permanently deleted** from the server
5. Anyone who tries the link again gets a 404

## What the server stores

| Field | Value |
|---|---|
| `id` | random 16-byte token — no link to any user |
| `ciphertext` | opaque encrypted blob — server cannot read it |
| `expires_at` | timestamp for auto-purge |

That's it. No IPs. No usernames. No Telegram IDs. No request paths logged.

## Architecture

```
Telegram Bot (@YourBot)
      │
      └─▶ Mini App (note.html) — served over HTTPS
               │
               │  POST /api/note  { ciphertext }   → stores blob, returns ID
               │  GET  /api/note/{id}              → returns blob + deletes it
               │
               ▼
         FastAPI (api.py) — internal, port 8200
               │
               ▼
         SQLite (notes.db) — ciphertext + expiry only
```

Nginx sits in front, proxies `/api/note` to FastAPI, and has `access_log off` on both routes so note IDs never touch disk.

## Self-hosting

### Requirements
- Linux server with Python 3.10+
- Nginx
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A domain with HTTPS

### 1. Clone and configure

```bash
git clone https://github.com/your-org/secure-notes
cd secure-notes
cp .env.example .env
# Edit .env with your values
```

### 2. Deploy

```bash
export DEPLOY_SERVER=user@your-server-ip
export SSH_KEY=~/.ssh/your_key
bash deploy.sh --setup
```

Then on the server, set up `.env`:

```bash
cp /path/to/.env /opt/secure-notes/.env
chown www-data:www-data /opt/secure-notes/.env
chmod 640 /opt/secure-notes/.env
```

### 3. Nginx

Add the blocks from `nginx.conf` into your domain's `server {}` block (replace `your-domain.com`), then:

```bash
nginx -t && systemctl reload nginx
```

### 4. Start services

```bash
systemctl start secure-notes secure-notes-bot
```

### 5. Register Mini App in BotFather

In [@BotFather](https://t.me/BotFather): `/newapp` → set URL to `https://your-domain.com/note/`

## Crypto details

- **Algorithm**: AES-256-GCM via the Web Crypto API (`crypto.subtle`)
- **Key**: 256-bit, generated fresh for every note, exported as URL-safe base64
- **IV**: 12-byte random, prepended to ciphertext
- **Key location**: URL fragment only — never in the HTTP path, never in request headers, never logged by any server
- **Burn**: `fetch_and_burn()` deletes the row **before** returning the response — the note is gone even if the client disconnects mid-response

## License

MIT
