# childguard

Controle parental de PC por SSH. Genérico e dirigido por configuração (perfis):
serve vários filhos, vários filhos na mesma máquina e outras famílias — sem nomes
fixos no código.

Três pilares:

1. **Horários e tempo** — janelas permitidas por dia + limite diário de uso ativo;
   ao estourar, **avisa e trava a tela** (você libera remoto).
2. **Filtro web** — bloqueio de conteúdo adulto + SafeSearch forçado + categorias
   (redes sociais/jogos/streaming) por horário, com anti-bypass de DoH.
3. **Monitoramento** — sessão ativa/ociosa, apps, sites e histórico → relatórios.

> **Estado do projeto:** protótipo em evolução. Consulte a
> [auditoria e o roadmap](docs/ROADMAP.md) antes de usar o Childguard como
> mecanismo de bloqueio confiável.

## Arquitetura

- **Controlador** (`cli/childguard`): roda no PC dos pais (WSL). Lê os perfis e
  conversa com cada host por SSH. É o seu painel.
- **Agente** (`agent/`): instalado no PC da criança; roda como root via *systemd
  timer* (1 min) e faz cumprir tudo **localmente** — funciona mesmo com o PC dos
  pais desligado.

```
PC dos pais (WSL)                 PC da criança (host)
  childguard <perfil> ...  --ssh-->  /usr/local/sbin/childguard-agent
  ~/.config/childguard/              /etc/childguard/profiles/<usuario>.json
    children.conf                    systemd: childguard.timer -> tick (1 min)
                                     dnsmasq + nft (filtro/anti-bypass)
```

## Configuração

`~/.config/childguard/children.conf` — uma linha por criança:

```
# <perfil>  <ssh_host>  <usuario_remoto>  [uid]
matias   satelite   matias
```

`ssh_host` é um host do seu `~/.ssh/config` (ex.: `satelite`) ou `usuario@ip`.
O acesso usa sua chave SSH já existente. Veja `examples/children.conf`.

## Uso

```
childguard list                       # perfis configurados
childguard <perfil> status            # logado? em uso/ocioso, uso/limites
childguard <perfil> install           # publica/atualiza o agente (sudo 1x)
childguard <perfil> off               # hibernar

# (Marcos 2-4)
childguard <perfil> hours set sab 09:00-21:00
childguard <perfil> limit set 120
childguard <perfil> bonus 30
childguard <perfil> lock | unlock | pause 60 | resume
childguard <perfil> block <dominio> | allow <dominio>
childguard <perfil> report today | week
childguard --all status
childguard <perfil> policy validate       # valida o schema sem aplicar mudanças
```

Para validar o repositório localmente: `make check`.

## Instalação do controlador (WSL)

```
ln -s "$PWD/cli/childguard" ~/.local/bin/childguard   # ou rode pelo caminho direto
cp examples/children.conf ~/.config/childguard/children.conf   # e edite
```

Para adicionar um segundo controlador (por exemplo, um desktop novo), use o
bootstrap que cria uma chave SSH exclusiva e a configuração local:

```bash
./scripts/setup-controller.sh --profile matias --host satelite \
  --hostname 192.168.0.39 --ssh-user moises --child-user matias
```

O procedimento completo, incluindo como autorizar a chave usando o laptop que
já possui acesso, está em [docs/NOVO_CONTROLADOR.md](docs/NOVO_CONTROLADOR.md).
Não copie nem versione a chave SSH privada do laptop.

## Estado atual

- [x] **Marco 1** — CLI, perfis, `status` (sessão ativa/ociosa, uso/limites), `off`, `ssh`.
- [x] **Marco 2** — horários, limite de tempo, avisos e **lock real** (trava a tela
      via GNOME ScreenSaver + bloqueia a conta `usermod -L`, reconciliado por tick;
      a senha da criança não desbloqueia, só os pais). Instalador + systemd timer.
      `enforce on|observe|off`, `lock/unlock`, `hours`, `limit`, `bonus`, `pause/resume`,
      tolerância antes do bloqueio e opção de hibernar ao esgotar. Horários aceitam
      aliases em português e intervalos noturnos como `23:00-01:00`.
      Atualizações do agente exigem sudo interativo no host.
- [x] **Marco 3** — filtro web: dnsmasq dedicado como resolvedor (com validação +
      rollback), blocklist adulto/apostas (~165k domínios, auto-refresh semanal),
      **SafeSearch** forçado (Google/YouTube/Bing/DDG), **categorias por horário**
      (social/games/streaming), bloqueio de **DoH**, e **anti-bypass nft** (DNS público
      hardcoded é redirecionado ao dnsmasq; DoT bloqueado) + políticas de navegador
      (Firefox/Chrome: DoH off). IPv4 e IPv6. `web`, `dns`, `block/allow`, `category`.
- [x] **Marco 4** — monitoramento e relatórios: `report today|week` (tempo de uso por
      dia, **top sites acessados** e **tentativas bloqueadas** do log do dnsmasq, apps
      abertos, logins), `logs`, `watch` (status ao vivo). Coleta de apps por `ps`.

### Trava de tela — recuperação

Se o agente falhar com a criança bloqueada, libere por SSH:
`childguard <perfil> unlock`  ou, no host, `sudo usermod -U <usuario>`.
O bloqueio é "fail-closed" (na dúvida, fica bloqueado; os pais sempre recuperam).

## Requisitos

- **Controlador**: WSL/Linux com acesso SSH por chave ao host da criança; `python3`.
- **Host da criança**: Linux com systemd, GNOME (testado em Ubuntu 24.04/Wayland),
  conta da criança **sem sudo**, e `dnsmasq`/`nftables` para o filtro (Marco 3).
  O agente precisa de uma instalação inicial com `sudo` (uma vez).

## Segurança e ética

Ferramenta **transparente**: a criança vê avisos e telas de bloqueio explicativas.
O anti-bypass aplica fricção alta + visibilidade, não é um cofre inviolável.
Use em equipamento que você administra, com o conhecimento da família.
Desinstalar: `childguard <perfil> uninstall`. O fluxo libera somente locks de
conta pertencentes ao Childguard e restaura o filtro antes de remover o agente.
Para recuperação manual: `sudo usermod -U <usuario>`.

Ao atualizar uma instalação anterior à versão 0.5.0, libere primeiro qualquer
perfil bloqueado. Locks antigos não possuem marcador de ownership e não são
desfeitos automaticamente; veja `docs/ROADMAP.md`.
