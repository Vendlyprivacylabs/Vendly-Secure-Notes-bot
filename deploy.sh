#!/usr/bin/env bash
# deploy.sh — Deploy Secure Notes to your server
#
# Usage:
#   export DEPLOY_SERVER=user@your-server-ip
#   export SSH_KEY=~/.ssh/your_key        # optional, defaults to ~/.ssh/id_ed25519
#
#   bash deploy.sh --setup    # first deploy
#   bash deploy.sh            # update

set -euo pipefail

SERVER="${DEPLOY_SERVER:?Please set DEPLOY_SERVER=user@your-server-ip}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SETUP="${1:-}"

export RSYNC_RSH="ssh -i $SSH_KEY"

echo "==> Syncing files to $SERVER..."
rsync -avz -e "ssh -i $SSH_KEY" \
  api.py bot.py note.html requirements.txt \
  secure-notes.service secure-notes-bot.service \
  "$SERVER:/tmp/secure-notes-deploy/"

if [[ "$SETUP" == "--setup" ]]; then
  ssh -i "$SSH_KEY" "$SERVER" bash << 'REMOTE'
    set -euo pipefail

    mkdir -p /opt/secure-notes /tmp/secure-notes-deploy
    cp /tmp/secure-notes-deploy/api.py           /opt/secure-notes/
    cp /tmp/secure-notes-deploy/bot.py           /opt/secure-notes/
    cp /tmp/secure-notes-deploy/note.html        /opt/secure-notes/
    cp /tmp/secure-notes-deploy/requirements.txt /opt/secure-notes/

    python3 -m venv /opt/secure-notes/venv
    /opt/secure-notes/venv/bin/pip install -q --upgrade pip
    /opt/secure-notes/venv/bin/pip install -q -r /opt/secure-notes/requirements.txt

    chown -R www-data:www-data /opt/secure-notes

    cp /tmp/secure-notes-deploy/secure-notes.service     /etc/systemd/system/
    cp /tmp/secure-notes-deploy/secure-notes-bot.service /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable secure-notes secure-notes-bot

    echo ""
    echo "==> Setup done. Next steps:"
    echo "  1. Copy .env.example to /opt/secure-notes/.env and fill in values"
    echo "     chown www-data:www-data /opt/secure-notes/.env && chmod 640 /opt/secure-notes/.env"
    echo "  2. Add nginx.conf blocks to your domain server block"
    echo "  3. nginx -t && systemctl reload nginx"
    echo "  4. systemctl start secure-notes secure-notes-bot"
    echo "  5. In @BotFather: set Mini App URL to your WEBAPP_URL"
REMOTE

else
  ssh -i "$SSH_KEY" "$SERVER" bash << 'REMOTE'
    set -euo pipefail
    cp /tmp/secure-notes-deploy/api.py    /opt/secure-notes/
    cp /tmp/secure-notes-deploy/bot.py    /opt/secure-notes/
    cp /tmp/secure-notes-deploy/note.html /opt/secure-notes/
    chown www-data:www-data \
      /opt/secure-notes/api.py \
      /opt/secure-notes/bot.py \
      /opt/secure-notes/note.html
    systemctl restart secure-notes secure-notes-bot
    sleep 2
    systemctl is-active secure-notes && echo "✅ API running" || echo "❌ API failed"
    systemctl is-active secure-notes-bot && echo "✅ Bot running" || echo "❌ Bot failed"
REMOTE
fi

echo "==> Done."
