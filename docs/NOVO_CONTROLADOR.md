# Usar o Childguard em um novo computador

O agente, as políticas e o histórico ficam no computador da criança (`satelite`).
Por isso, adicionar um segundo controlador não exige reinstalar o agente nem
copiar seu estado. O novo desktop precisa apenas do repositório, do perfil local
e de uma chave SSH própria autorizada para o mesmo usuário administrador remoto.

## Preparação no desktop

Estes comandos reproduzem a configuração atualmente usada no laptop:

```bash
git clone https://github.com/moisessalgado/childguard.git
cd childguard

./scripts/setup-controller.sh \
  --profile matias \
  --host satelite \
  --hostname 192.168.0.39 \
  --ssh-user moises \
  --child-user matias
```

O script:

- cria uma chave Ed25519 exclusiva para o desktop;
- configura o alias `satelite` em `~/.ssh/config.d/`;
- cria `~/.config/childguard/children.conf`;
- cria `~/.local/bin/childguard` apontando para o clone.

Escolha uma passphrase para a chave. Antes de usar o Childguard em uma nova
sessão, carregue-a no agente SSH:

```bash
eval "$(ssh-agent -s)"
ssh-add ~/.ssh/id_childguard_satelite
```

Certifique-se também de que `~/.local/bin` está no `PATH`. O clone não deve ser
movido depois do setup, pois o comando é um link para ele; se mover, execute o
setup novamente.

## Autorizar a chave no satélite

Se o satélite aceita login inicial por senha, execute no desktop:

```bash
ssh-copy-id -i ~/.ssh/id_childguard_satelite.pub satelite
```

Também é possível acrescentar `--install-key` ao comando de setup para executar
essa etapa automaticamente.

Se login por senha estiver desativado, não copie a chave privada do laptop.
Transfira somente o arquivo público
`~/.ssh/id_childguard_satelite.pub` do desktop para o laptop (USB, mensagem ou
outro meio confiável) e, no laptop, autorize-o usando o acesso que já funciona:

```bash
ssh-copy-id -i /caminho/para/id_childguard_satelite.pub satelite
```

Cada controlador terá então sua própria chave em
`~moises/.ssh/authorized_keys` no satélite. Isso permite revogar um computador
sem interromper o outro.

## Validar e usar

No desktop:

```bash
childguard matias doctor
childguard matias status
childguard matias report today
```

O `doctor` é somente leitura: verifica resolução da configuração SSH, conexão
por chave, Python, agente, sudo, política e timer. Não rode `install` no desktop:
o agente já está instalado no satélite e é compartilhado pelos controladores.

Depois da validação, os comandos normais ficam disponíveis, por exemplo:

```bash
childguard matias lock
childguard matias unlock
childguard matias pause 60
childguard matias report week
```

## Rede e endereço do satélite

O endereço atual é `192.168.0.39`, portanto funciona apenas quando o desktop
alcança essa rede. Configure uma reserva DHCP para o satélite, ou substitua
`--hostname` por um nome DNS estável. Para acesso fora de casa, prefira uma VPN;
não exponha diretamente a porta SSH do satélite à internet.

Se o endereço mudar, rode novamente o setup com o novo `--hostname`. O script é
idempotente e preserva os demais perfis em `children.conf`.

## Revogar o desktop

No satélite, remova de `~moises/.ssh/authorized_keys` apenas a linha cuja chave
termina com o comentário `childguard-controller@<nome-do-desktop>`. Não remova a
chave do laptop. Depois, apague a chave privada do desktop que deixou de ser
usado.

Chaves privadas, `children.conf` e arquivos de `~/.ssh` nunca devem ser
adicionados ao Git.
