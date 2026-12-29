# Instalar o FoFu na Samsung

[English](setup.md) · [Visão geral](../README.md)

O **servidor** fica ligado durante a reprodução. O **computador de desenvolvimento** assina e instala o app. Pode ser a mesma máquina. Use uma rede local de confiança e reserve no roteador os IPs da TV e do servidor. Os comandos abaixo funcionam em um terminal Linux ou macOS.

## 1. Preparar o servidor

Baixe o ZIP do repositório e extraia ou use o Git. Abra a pasta que contém server.py. Com Python 3.11 ou superior instalado, execute:

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp -n config.example.json config.json
chmod 600 config.json
~~~

Abra config.json em um editor de texto. Mantenha as aspas duplas e não insira comentários. Os endereços iniciais só funcionam no próprio computador.

| Campo | O que preencher |
| --- | --- |
| host e tv | IPv4 local do servidor e da TV, nessa ordem. Sem protocolo nem porta. |
| port | A porta padrão é 4332. Permita TCP para a TV e, durante o pareamento, para o IP do celular. |
| language | pt-BR para menus e catálogo em português ou en para inglês |
| audio | en para inglês ou pt-BR para português brasileiro |
| animation_audio | pt-BR para preferir dublagem brasileira em animações ou en para inglês. Usa o gênero 16 do TMDB em filmes e séries. |
| subtitles | pt-BR, en ou off para desativar |
| tmdb_read_token | Copie o API Read Access Token das [configurações do TMDB](https://www.themoviedb.org/settings/api) sem o prefixo Bearer |
| jellyfin_url | Endereço completo do Jellyfin, por exemplo http://127.0.0.1:8096 se estiver no próprio servidor |
| jellyfin_token | No painel do Jellyfin, abra Chaves de API e crie uma chave exclusiva com nome fácil de identificar e revogar |

Para começar, deixe os outros campos vazios. Escolha um filme da biblioteca com ID do TMDB e formato compatível com a TV. A chave de API pode dar acesso à biblioteca inteira. Use apenas em uma casa onde todos tenham permissão para esse acesso.

### Configuração opcional pelo celular

Para digitar as credenciais no celular, preencha host e tv, deixe os serviços em branco e siga as etapas 2 e 3. Faça o teste de catálogo depois do pareamento. O servidor precisa de permissão de escrita em config.json e na pasta que contém o arquivo.

Entre em ⚙ → Servidor → Configurar pelo celular. Leia o QR Code na mesma rede de confiança. O código vale por três minutos e aceita um único envio. Preencha o token do TMDB, o endereço e a chave do Jellyfin ou o manifesto privado do Meteor. Campos vazios preservam os valores anteriores. Use Testar conexões ao terminar. Voltar cancela o pareamento. O celular envia dados por **HTTP sem criptografia**. Prefira a configuração manual em redes que não sejam de confiança. Remova a exceção do celular no firewall depois.

## 2. Gerar o projeto e testar a conexão

~~~sh
python build.py
python server.py
~~~

Deixe o servidor rodando. Em outro terminal, na mesma pasta, execute:

~~~sh
. .venv/bin/activate
python check.py
~~~

Confira se aparece **Bridge OK**, seguido da quantidade de filmes em alta e dos itens do Jellyfin. Se a biblioteca vier vazia, verifique os IDs do TMDB. Após reiniciar o computador, ative o ambiente e execute python server.py novamente na pasta do projeto.

## 3. Preparar e instalar na TV

1. Instale o [Tizen Studio](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/installing-tv-sdk.html) com TV Extension, Samsung Certificate Extension e ferramentas de linha de comando.
2. Siga o [guia de conexão da Samsung](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/tv-device.html). Nos modelos compatíveis, abra Apps, digite 12345, ligue o Developer Mode, informe o IP do **computador de desenvolvimento** e reinicie a TV. Conecte pelo IP da TV no Remote Device Manager.
3. No Certificate Manager, crie um perfil Samsung TV com certificado de autor e certificado de distribuição que inclua o DUID da TV. Guarde o certificado de autor e a senha para atualizações. No Device Manager, use **Permit to install applications** quando disponível. Consulte o [guia de certificados](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/creating-certificates.html).
4. Se for assinar em outro computador, transfira somente dist/tv por um canal privado. Entre na pasta que contém o config.xml gerado. Com tizen e sdb disponíveis no terminal, substitua MyProfile pelo perfil de assinatura e TV_SERIAL pelo identificador exibido em sdb devices. Confira o nome do arquivo gerado antes da instalação.

~~~sh
sdb devices
tizen package -t wgt -s MyProfile -- .
tizen install -s TV_SERIAL -n FoFu.wgt
~~~

Consulte a [referência da CLI Samsung](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/command-line-interface.html). Abra FoFu em Apps. Em Meu NAS, escolha o filme e pressione OK. Teste pausa, setas e Voltar. Assista mais de cinco segundos e saia antes de 96% do vídeo para conferir a retomada ao reabrir o Início.

## Integrações opcionais

- **arvio_url** substitui o token do TMDB quando um servidor próprio oferece JSON compatível em /api/tmdb/movie/ID e rotas relacionadas, incluindo external_ids. Use a URL base. A instalação padrão do ARVIO pode não oferecer esse recurso.
- **state_file** recebe o caminho absoluto de uma cópia JSON local e confiável, somente para leitura. O adaptador usa data.profiles, data.activeProfileId, data["installed.addons"] e, se disponível, data["watchlistOutbox.v1:local-device"]. É uma integração específica. Não abre seu navegador nem sincroniza o progresso com a nuvem. Configure o Jellyfin separadamente.
- **meteor_manifest** aceita a URL HTTPS privada do seu manifesto Meteor em meteorfortheweebs.midnightignite.me para conteúdo autorizado em cache no TorBox. O valor manual tem prioridade sobre a configuração importada. Nunca compartilhe a URL. Para usar só Jellyfin, deixe esse campo e state_file vazios.

## Controle remoto

No Início, pressione ↑ ← OK. Selecione uma seção com ↑ ↓, entre com OK, ajuste com ← → e pressione Voltar duas vezes para salvar. Em Organizar fileiras, ← → move a fileira selecionada e OK oculta ou restaura. Pelo menos uma permanece visível. Restaurar este perfil exige confirmação e preserva o histórico e as conexões.

A escolha da fonte considera compatibilidade e idioma antes da resolução. O limite de tamanho exclui arquivos de tamanho desconhecido. A preferência pelo NAS desempata fontes de qualidade equivalente. Você tem seis segundos para cancelar o próximo episódio com Voltar. Pular trechos exige [marcações do Jellyfin](https://jellyfin.org/docs/general/server/metadata/media-segments/) no vídeo local. O ajuste de tempo usa [Samsung AVPlay](https://developer.samsung.com/smarttv/develop/api-references/samsung-product-api-references/avplay-api.html) e pode variar conforme a faixa e a TV.

## Atualizar e resolver problemas

Pare o servidor antes de editar o arquivo e reinicie depois. As preferências do menu são aplicadas sem reinstalar. Ao mudar host ou porta, mova a antiga pasta dist/tv para um local privado, gere o projeto, assine com o mesmo certificado e reinstale. Se a chave da TV vazar, remova private/key, gere o pacote novamente, reinicie e reinstale. Revogue separadamente as credenciais de serviços que tenham vazado.

- **Reconectando** — confira IPs, firewall e chave da instalação. Redes de convidados podem bloquear a comunicação.
- **Instalação recusada** — confira Developer Mode, DUID, validade dos certificados e permissão de instalação na [FAQ Samsung](https://developer.samsung.com/smarttv/develop/faq/tizen-studio.html).
- **Sem fontes** — confira IDs do TMDB, acesso ao Jellyfin, temporada e episódio. O catálogo inclui títulos que você pode não ter.
- **Falha no vídeo** — pressione ↓ e escolha Trocar fonte se o vídeo abriu. O servidor encaminha o arquivo sem converter áudio ou vídeo. Depois de reiniciar o servidor, reabra o título para renovar os links.

O player tenta até três fontes. A preferência de áudio depende das informações que o arquivo fornece à TV. Perfis infantis ou protegidos são recusados. Esta edição não baixa arquivos para o NAS.
