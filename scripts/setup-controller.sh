#!/usr/bin/env bash
# Prepara um PC Linux/WSL como controlador Childguard.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="matias"
SSH_HOST="satelite"
HOSTNAME=""
SSH_USER=""
CHILD_USER="matias"
IDENTITY="${HOME}/.ssh/id_childguard_satelite"
INSTALL_KEY=0

usage(){
  cat <<'EOF'
Uso: scripts/setup-controller.sh [opções]

  --profile NOME       perfil no Childguard (padrão: matias)
  --host ALIAS         alias no SSH (padrão: satelite)
  --hostname ENDEREÇO  IP ou nome DNS do computador da criança
  --ssh-user USUÁRIO   usuário administrador usado para conectar por SSH
  --child-user USUÁRIO conta da criança monitorada (padrão: matias)
  --identity CAMINHO   chave dedicada (padrão: ~/.ssh/id_childguard_satelite)
  --install-key        executar ssh-copy-id após configurar
  -h, --help           mostrar esta ajuda

O script nunca copia nem grava uma chave privada no repositório.
EOF
}

die(){ printf 'erro: %s\n' "$*" >&2; exit 1; }
valid_name(){ [[ "$1" =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*$ ]]; }
safe_value(){ [[ -n "$1" && "$1" != -* && "$1" != *[$'\n\r\t ']* ]]; }

while [ $# -gt 0 ]; do
  case "$1" in
    --profile)    [ $# -ge 2 ] || die "falta valor para $1"; PROFILE="$2"; shift 2;;
    --host)       [ $# -ge 2 ] || die "falta valor para $1"; SSH_HOST="$2"; shift 2;;
    --hostname)   [ $# -ge 2 ] || die "falta valor para $1"; HOSTNAME="$2"; shift 2;;
    --ssh-user)   [ $# -ge 2 ] || die "falta valor para $1"; SSH_USER="$2"; shift 2;;
    --child-user) [ $# -ge 2 ] || die "falta valor para $1"; CHILD_USER="$2"; shift 2;;
    --identity)   [ $# -ge 2 ] || die "falta valor para $1"; IDENTITY="$2"; shift 2;;
    --install-key) INSTALL_KEY=1; shift;;
    -h|--help) usage; exit 0;;
    *) die "opção desconhecida: $1";;
  esac
done

valid_name "$PROFILE" || die "perfil inválido: $PROFILE"
valid_name "$SSH_HOST" || die "alias SSH inválido: $SSH_HOST"
valid_name "$CHILD_USER" || die "usuário da criança inválido: $CHILD_USER"
safe_value "$HOSTNAME" || die "informe --hostname com um IP ou nome DNS válido"
safe_value "$SSH_USER" || die "informe --ssh-user com o usuário SSH"
safe_value "$IDENTITY" || die "caminho de identidade inválido"

for cmd in ssh ssh-keygen; do
  command -v "$cmd" >/dev/null || die "comando obrigatório ausente: $cmd"
done
[ "$INSTALL_KEY" -eq 0 ] || command -v ssh-copy-id >/dev/null \
  || die "--install-key requer ssh-copy-id"

mkdir -p "$HOME/.ssh/config.d" "$HOME/.config/childguard" "$HOME/.local/bin"
chmod 700 "$HOME/.ssh" "$HOME/.ssh/config.d"

if [ ! -f "$IDENTITY" ]; then
  printf 'Criando a chave dedicada %s. Escolha uma passphrase (recomendado)\n' "$IDENTITY"
  mkdir -p "$(dirname "$IDENTITY")"
  ssh-keygen -t ed25519 -f "$IDENTITY" -C "childguard-controller@$(hostname)"
fi
[ -f "$IDENTITY.pub" ] || die "chave pública ausente: $IDENTITY.pub"
chmod 600 "$IDENTITY"
chmod 644 "$IDENTITY.pub"

SSH_CONFIG="$HOME/.ssh/config"
INCLUDE='Include ~/.ssh/config.d/*.conf'
touch "$SSH_CONFIG"
chmod 600 "$SSH_CONFIG"
if ! grep -Fqx "$INCLUDE" "$SSH_CONFIG"; then
  tmp="$(mktemp "$HOME/.ssh/.config.XXXXXX")"
  { printf '%s\n\n' "$INCLUDE"; cat "$SSH_CONFIG"; } > "$tmp"
  chmod 600 "$tmp"
  mv "$tmp" "$SSH_CONFIG"
fi

HOST_FILE="$HOME/.ssh/config.d/childguard-${SSH_HOST}.conf"
cat > "$HOST_FILE" <<EOF
# Gerenciado por childguard/scripts/setup-controller.sh
Host $SSH_HOST
    HostName $HOSTNAME
    User $SSH_USER
    IdentityFile $IDENTITY
    IdentitiesOnly yes
EOF
chmod 600 "$HOST_FILE"

CHILDREN="$HOME/.config/childguard/children.conf"
tmp="$(mktemp "$HOME/.config/childguard/.children.XXXXXX")"
if [ -f "$CHILDREN" ]; then
  awk -v profile="$PROFILE" '$1 != profile { print }' "$CHILDREN" > "$tmp"
else
  printf '# <perfil> <ssh_host> <usuario_remoto> [uid]\n' > "$tmp"
fi
printf '%-12s %-16s %s\n' "$PROFILE" "$SSH_HOST" "$CHILD_USER" >> "$tmp"
chmod 600 "$tmp"
mv "$tmp" "$CHILDREN"

LINK="$HOME/.local/bin/childguard"
if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
  die "$LINK já existe e não é um link; preservei o arquivo existente"
fi
ln -sfn "$ROOT/cli/childguard" "$LINK"

if [ "$INSTALL_KEY" -eq 1 ]; then
  printf 'Autorizando a nova chave em %s (pode pedir a senha SSH)...\n' "$SSH_HOST"
  ssh-copy-id -i "$IDENTITY.pub" "$SSH_HOST"
fi

cat <<EOF

Controlador configurado.
  perfil:       $PROFILE
  destino SSH:  $SSH_USER@$HOSTNAME (alias $SSH_HOST)
  chave pública: $IDENTITY.pub

Se a chave ainda não foi autorizada, execute:
  ssh-copy-id -i "$IDENTITY.pub" "$SSH_HOST"

Depois valide sem alterar o satélite:
  "$LINK" "$PROFILE" doctor
EOF
