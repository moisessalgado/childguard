# Childguard — auditoria e roadmap

Este documento registra o estado técnico do projeto e o plano de evolução. O
Childguard ainda deve ser tratado como um protótipo: os fluxos precisam ser
validados em uma VM Ubuntu descartável antes do uso como mecanismo de bloqueio
confiável.

## Objetivos

- Aplicar limites de horário e tempo mesmo sem o controlador conectado.
- Permitir recuperação segura em qualquer falha ou desinstalação.
- Reduzir ao mínimo a superfície executada como `root`.
- Tornar o estado real do host visível, verificável e auditável.
- Suportar vários usuários no mesmo host sem vazamento entre políticas.

## Achados da auditoria inicial

### P0 — segurança e recuperação

- A desinstalação removia o agente antes de liberar contas e restaurar o filtro
  DNS, podendo deixar o host em um estado sem recuperação pelo Childguard.
- A regra `NOPASSWD` permitia executar todo o agente; o antigo `selfupdate`
  aceitava um arquivo arbitrário e equivalia a execução de código como `root`.
- O agente não distinguia um lock criado por ele de um lock administrativo já
  existente e podia executar `usermod -U` indevidamente.
- Muitos comandos privilegiados ignoram código de saída e `stderr`, permitindo
  mensagens de sucesso para operações que falharam.
- Política e estado não possuem lock contra concorrência entre timer e CLI.

### P1 — correção funcional

- Na auditoria inicial, `grace_min` e `on_exhaust=hibernate` existiam no schema,
  mas não eram implementados pelo motor (corrigido na versão 0.6.0).
- Horários e domínios precisam de validação completa e mensagens de erro claras.
- O filtro DNS é global. As políticas são fundidas e um `allow` de um perfil
  pode relaxar o bloqueio de outro usuário.
- Atualização do agente não possui migração/versionamento de units e políticas.

### P2 — usabilidade e privacidade

- Na auditoria inicial, `status` ocultava lock manual, pausa e bônus; esses
  campos já são exibidos, restando saúde dos serviços e compatibilidade.
- `unlock` pode ser revertido no tick seguinte; falta uma ação explícita de
  “liberar por N minutos”.
- Logs de DNS e atividade não possuem retenção ou rotação configurável.
- A documentação mistura nomes de dias em português e inglês e contém fluxos
  de instalação/recuperação incompletos.

### P3 — engenharia e distribuição

- Não há suíte de testes, CI, pacote, changelog, licença ou processo de release.
- O agente reúne enforcement, DNS, atualização e relatórios em um único processo
  privilegiado.

## Plano de entregas

### Fase 0 — baseline seguro

- [x] Registrar ownership persistente dos locks de conta.
- [x] Nunca desbloquear uma conta sem marcador de ownership do Childguard.
- [x] Preparar o host para desinstalação antes de remover agente e sudoers.
- [x] Remover o caminho `selfupdate` sem senha; update exige sudo interativo.
- [x] Substituir `run()` por execução verificada nas operações críticas.
- [ ] Restringir o sudoers a comandos e argumentos explicitamente permitidos.
- [x] Bloquear comandos internos quando o agente é alcançado via sudo.
- [x] Serializar mutações de política/estado com file locking.
- [x] Criar backup e restauração das configurações de navegador/DNS existentes.

Critério de saída: instalação, bloqueio, falha simulada e desinstalação passam em
VM; o host retorna ao baseline e não existe caminho genérico de execução root
sem senha.

Nota de migração: locks criados por versões anteriores a `0.5.0` não possuem
marcador de ownership e, por segurança, não serão liberados automaticamente.
Antes de atualizar, libere o perfil; se já atualizou, use conscientemente
`sudo usermod -U <usuario>` no host e confirme a origem do lock.

### Fase 1 — motor correto

- [x] Implementar grace period e ação `lock|hibernate`.
- [x] Validar schema, horários, limites, usuários e domínios.
- [x] Validar horários, usuários e domínios usados nas mutações atuais.
- [x] Suportar intervalos noturnos e aliases `seg..dom`/`mon..sun`.
- [x] Preservar a última política válida quando o arquivo estiver corrompido.
- [ ] Definir filtro por UID (dnsmasq/porta por perfil + nftables) ou declarar e
      aplicar formalmente uma política global mais restritiva.
- [ ] Versionar e migrar políticas, units e estado.

### Fase 2 — operação e UX

- [ ] Adicionar `init` e `install --check` (`doctor` e bootstrap do controlador concluídos).
- [x] Adicionar `policy validate`.
- [ ] Mostrar saúde e compatibilidade de versões em `status`.
- [x] Mostrar motivo do lock, tolerância, pausa e bônus em `status`.
- [ ] Adicionar `unlock --for <min>` e confirmações para ações destrutivas.
- [ ] Oferecer saída `--json` estável.
- [ ] Implementar retenção/rotação e documentar privacidade dos dados coletados.

### Fase 3 — qualidade e release

- [ ] Testes de integração em VM (testes unitários já iniciados).
- [x] CI com ShellCheck, compilação Python, validação JSON e testes unitários.
- [ ] Pacote `.deb`, versão única, changelog e releases reproduzíveis.
- [ ] Separar policy, enforcement, DNS, reporting e gateway privilegiado.

## Estratégia de testes

1. Testes unitários puros para horários, limites, ownership e merge de política.
2. Testes de subprocessos com falhas injetadas: `usermod`, `loginctl`, `nft` e
   `systemctl`.
3. Testes de integração em VM Ubuntu com usuário sem sudo e sessão GNOME.
4. Teste obrigatório de recuperação: desinstalar enquanto o usuário está
   bloqueado e o filtro DNS está ativo.
