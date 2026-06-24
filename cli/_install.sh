# childguard — instalador (carregado pelo cli/childguard). Define cmd_install/cmd_uninstall.
# Envia o payload do agente ao host e roda o instalador remoto com sudo (1x, interativo).

_scp(){ scp -q -o ConnectTimeout=10 "$@"; }

cmd_install(){
  local profile="$1" action="${2:-install}"
  : "${P_HOST:?}"; : "${P_USER:?}"
  local stage="$AGENT_DIR"
  [ -f "$stage/sbin/childguard-agent" ] || die "payload do agente ausente em $stage"

  info "${C_B}childguard $action${C_RESET}  →  ${P_USER}@${P_HOST}"

  info "  1/3  verificando host (ssh + python3)..."
  cg_ssh "$P_HOST" "command -v python3 >/dev/null" \
    || die "não consegui ssh em $P_HOST, ou python3 ausente no host"

  info "  2/3  enviando arquivos do agente..."
  cg_ssh "$P_HOST" "rm -rf ~/.cache/childguard-stage && mkdir -p ~/.cache/childguard-stage/systemd"
  _scp "$stage/sbin/childguard-agent" "$stage/profile.default.json" "$stage/remote-install.sh" \
       "$P_HOST:.cache/childguard-stage/"
  _scp "$stage/systemd/childguard.service" "$stage/systemd/childguard.timer" \
       "$P_HOST:.cache/childguard-stage/systemd/"

  info "  3/3  instalando no host — ${C_YEL}vai pedir a senha de sudo do host UMA vez${C_RESET}:"
  cg_ssh_tty "$P_HOST" "sudo bash ~/.cache/childguard-stage/remote-install.sh $(printf %q "$P_USER")" \
    || die "instalação remota falhou"

  info "${C_GREEN}pronto.${C_RESET}  teste:  ${C_B}childguard $profile status${C_RESET}"
}

cmd_update(){
  local profile="$1"
  : "${P_HOST:?}"
  local bin="$AGENT_DIR/sbin/childguard-agent"
  [ -f "$bin" ] || die "binário do agente ausente em $bin"
  # tenta atualização sem senha via selfupdate (agente já instalado e capaz)
  if ssh "${SSH_OPTS[@]}" "$P_HOST" "cat > /tmp/childguard-agent.new" < "$bin" \
     && cg_ssh "$P_HOST" "sudo -n $AGENT_BIN_REMOTE selfupdate /tmp/childguard-agent.new" 2>/dev/null; then
    info "${C_GREEN}agente atualizado${C_RESET} (sem senha) em $P_HOST"
    return 0
  fi
  info "selfupdate indisponível — fazendo instalação completa (pede senha):"
  cmd_install "$profile" update
}

cmd_uninstall(){
  local profile="$1"
  : "${P_HOST:?}"
  info "removendo agente de $P_HOST (pede senha de sudo)..."
  # garante que o script remoto exista para o --uninstall
  cg_ssh "$P_HOST" "mkdir -p ~/.cache/childguard-stage"
  _scp "$AGENT_DIR/remote-install.sh" "$P_HOST:.cache/childguard-stage/"
  cg_ssh_tty "$P_HOST" "sudo bash ~/.cache/childguard-stage/remote-install.sh --uninstall"
}
