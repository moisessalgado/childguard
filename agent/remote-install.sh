#!/usr/bin/env bash
# childguard — instalador remoto (roda como root NO host da criança).
# Chamado pelo controlador via:  sudo bash remote-install.sh <child_user> [admin_user]
# Idempotente. Para remover:      sudo bash remote-install.sh --uninstall
set -euo pipefail

STAGE="$(cd "$(dirname "$0")" && pwd)"
ADMIN="${SUDO_USER:-root}"

ETC=/etc/childguard
PROFILES="$ETC/profiles"
LIB=/var/lib/childguard
LOG=/var/log/childguard
SBIN=/usr/local/sbin/childguard-agent
UNITDIR=/etc/systemd/system
SUDOERS=/etc/sudoers.d/childguard

say(){ printf '  • %s\n' "$*"; }

uninstall(){
  echo "childguard: removendo..."
  systemctl disable --now childguard.timer 2>/dev/null || true
  if [ -x "$SBIN" ]; then
    echo "  • liberando locks e restaurando filtro..."
    env -u SUDO_USER "$SBIN" prepare-uninstall || {
      echo "ERRO: não foi possível preparar o host; agente e sudoers foram preservados."
      echo "Atualize o agente e tente novamente, ou faça a recuperação manual."
      exit 1
    }
  fi
  rm -f "$UNITDIR/childguard.timer" "$UNITDIR/childguard.service"
  systemctl daemon-reload || true
  rm -f "$SBIN" "$SUDOERS"
  echo "  (mantidos $ETC e $LIB — apague à mão se quiser: rm -rf $ETC $LIB)"
  echo "childguard: removido."
  exit 0
}

[ "${1:-}" = "--uninstall" ] && uninstall

CHILD="${1:?uso: remote-install.sh <child_user> [admin_user]}"
ADMIN="${2:-$ADMIN}"

valid_user(){ [[ "$1" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; }
valid_user "$CHILD" || { echo "ERRO: nome de usuário inválido: '$CHILD'"; exit 1; }
valid_user "$ADMIN" || { echo "ERRO: nome de administrador inválido: '$ADMIN'"; exit 1; }

echo "childguard: instalando (criança=$CHILD, admin=$ADMIN)"

# pré-requisitos
command -v python3   >/dev/null || { echo "ERRO: python3 ausente no host"; exit 1; }
id "$CHILD"          >/dev/null 2>&1 || { echo "ERRO: usuário '$CHILD' não existe"; exit 1; }
id "$ADMIN"          >/dev/null 2>&1 || { echo "ERRO: administrador '$ADMIN' não existe"; exit 1; }
command -v loginctl  >/dev/null || { echo "ERRO: systemd-logind ausente"; exit 1; }

# 1) binário do agente
install -o root -g root -m 0755 "$STAGE/childguard-agent" "$SBIN"
say "agente -> $SBIN"

# 2) diretórios de estado
install -d -m 0755 "$ETC" "$PROFILES" "$LOG"
install -d -m 0700 "$LIB"
say "diretórios -> $ETC, $LIB, $LOG"

# 3) política da criança (não sobrescreve se já existe)
if [ ! -f "$PROFILES/$CHILD.json" ]; then
  install -o root -g root -m 0644 "$STAGE/profile.default.json" "$PROFILES/$CHILD.json"
  say "política inicial -> $PROFILES/$CHILD.json"
else
  say "política já existe -> $PROFILES/$CHILD.json (mantida)"
fi

# 4) units do systemd
install -o root -g root -m 0644 "$STAGE/systemd/childguard.service" "$UNITDIR/"
install -o root -g root -m 0644 "$STAGE/systemd/childguard.timer"   "$UNITDIR/"
systemctl daemon-reload
systemctl enable --now childguard.timer
say "timer ativo -> $(systemctl is-active childguard.timer)"

# 5) sudoers: admin pode rodar o agente sem senha (superfície mínima)
TMP_SUDO="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: %s\n' "$ADMIN" "$SBIN" > "$TMP_SUDO"
if visudo -cf "$TMP_SUDO" >/dev/null 2>&1; then
  install -o root -g root -m 0440 "$TMP_SUDO" "$SUDOERS"
  say "sudoers -> $SUDOERS ($ADMIN NOPASSWD: $SBIN)"
else
  echo "ERRO: sudoers inválido, não instalado"; rm -f "$TMP_SUDO"; exit 1
fi
rm -f "$TMP_SUDO"

echo "childguard: instalado. Teste:  childguard $CHILD status"
