<div align="center">

<img src="app/static/icon.svg" width="76" alt="Símbolo do Utisoft CFTV Manager">

# Utisoft CFTV Manager

**Acompanhe as câmeras ao vivo e encontre gravações no DVR pelo navegador.**

[**Baixar para Linux**](https://github.com/juliovalera/utisoft-cftv-manager/releases/latest/download/Utisoft-CFTV-Manager-linux.zip) &nbsp; · &nbsp; [**Baixar para Windows 10 e 11**](https://github.com/juliovalera/utisoft-cftv-manager/releases/latest/download/Utisoft-CFTV-Manager-windows.zip)

[Instalação](#instalação) · [Primeira câmera](#primeira-câmera) · [Monitoramento](#monitoramento) · [Gravações](#gravações) · [Dúvidas](#dúvidas) · [Desenvolvimento](#desenvolvimento)

</div>

---

O **Utisoft CFTV Manager** conecta um computador a um gravador compatível por IP local ou domínio DDNS. O vídeo ao vivo chega por RTSP. Para rever uma ocorrência, o programa consulta o índice do DVR por DVRIP e prepara os arquivos escolhidos em MP4.

| O que você quer fazer? | Onde encontrar |
| --- | --- |
| Ver de 1 a 32 câmeras | **Sistema → Quantidade de câmeras** |
| Dar mais espaço à entrada da casa ou da empresa | Clique na **☆** ao lado do nome da câmera |
| Rever o que aconteceu em determinado horário | **Gravações → Buscar → Assistir** |
| Guardar vários trechos | Marque os arquivos e escolha **Baixar selecionados** |
| Resolver uma dúvida sem sair do painel | Abra **Ajuda** e procure por “senha”, “atraso” ou “fila” |

> **Compatibilidade**  
> O projeto foi testado com oito canais de um DVR Luxvision/XMEye em H.264. O painel aceita até 32 canais de um mesmo gravador. A compatibilidade depende do modelo, do firmware, do codec e das permissões da conta. A recuperação exige gravações ainda disponíveis no índice do DVR.

## Instalação

### Antes de começar

- Use [Python 3.11 ou superior](https://www.python.org/downloads/) com **venv** e **pip**, um navegador atualizado com suporte a H.264 e uma conexão com a internet para instalar as dependências.
- O instalador procura o [FFmpeg](https://ffmpeg.org/download.html) no computador. Se não o encontrar, tenta obter um executável no ambiente local por meio de **imageio-ffmpeg**. Se não houver pacote compatível, instale o FFmpeg separadamente.
- Baixe o ZIP do seu sistema nos botões acima ou na [página de versões](https://github.com/juliovalera/utisoft-cftv-manager/releases). **Extraia a pasta inteira** em um local pessoal onde possa gravar arquivos. Evite abrir o instalador dentro do ZIP.
- A instalação cria uma pasta oculta chamada `.venv` junto ao aplicativo. Dispensa permissões de administrador, serviços permanentes, Docker, WSL e Shinobi.

### Linux e BigLinux

Abra a pasta extraída no gerenciador de arquivos. Clique com o botão direito em um espaço vazio e escolha **Abrir terminal aqui**. Na primeira vez, execute o instalador e aguarde a confirmação.

```bash
bash instalar-linux.sh
```

Para iniciar manualmente na sessão atual, execute o comando abaixo na mesma pasta.

```bash
bash iniciar-linux.sh
```

### Windows 10 e 11

1. Se ainda precisar instalar o Python, habilite o comando `python` no PATH ou o inicializador `py`.
2. Abra a pasta extraída e dê dois cliques em **instalar-windows.cmd**. Aguarde a mensagem de instalação concluída.
3. Para iniciar manualmente na sessão atual, dê dois cliques em **iniciar-windows.cmd**.

### Iniciar com o computador

No fim da instalação, digite **S** e pressione Enter para iniciar o servidor em segundo plano ao entrar na sua conta. **N** desativa o início automático e **Enter** mantém a escolha atual. A alteração vale no próximo login. Para mudar de ideia, execute novamente o instalador.

No Linux, o programa usa um atalho de sessão em `~/.config/autostart/utisoft-cftv-manager.desktop` ou no diretório equivalente de `XDG_CONFIG_HOME`. No Windows, usa a entrada **Utisoft CFTV Manager** em `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. O servidor fica restrito ao computador e abre as transmissões sob demanda. Mantenha a pasta instalada no mesmo local.

### Instalar o aplicativo no navegador

1. Na primeira utilização, inicie o servidor manualmente ou encerre a sessão e entre novamente após ativar o início automático.
2. Abra **[http://127.0.0.1:8787/](http://127.0.0.1:8787/)** no Chrome ou Edge do computador. O endereço do DVR será informado dentro do formulário.
3. Quando aparecer **Instalar aplicativo**, clique e confirme no navegador. Se escolher **Agora não**, a opção continua disponível em **Sistema** enquanto o navegador oferecer a instalação. Também é possível verificar o menu do navegador.
4. Use o ícone **Utisoft CFTV Manager** no menu de aplicativos para abrir o monitor em janela própria. O navegador controla a disponibilidade do convite e a criação dos atalhos.

O aplicativo web instalável (PWA) depende do servidor Python local. Se o servidor ainda estiver iniciando, a tela de espera tenta reconectar a cada oito segundos após o registro do aplicativo. O recurso não armazena imagens, gravações ou credenciais em cache para uso offline.

Fechar o aplicativo mantém o servidor disponível. Na partida manual, mantenha o terminal aberto e use **Ctrl + C** para encerrar. Na automática, o servidor acompanha a sessão do usuário. Desinstalar o PWA pelo navegador não desativa a inicialização automática.

## Primeira câmera

1. No cabeçalho, abra **Configurar DVR**. Escolha **IP local** ou **Domínio DDNS** e informe o endereço do gravador, o usuário e a senha de acesso.
2. Confira as portas no próprio equipamento. **RTSP** é a porta da imagem ao vivo e **DVRIP** é usada na pesquisa de gravações. Os valores sugeridos são editáveis.
3. Escolha **Testar XMEye · canal 1** e clique em **Testar conexão**. Aguarde até 15 segundos pela prévia.
4. Confira a cena. Se corresponder à primeira câmera, marque **Confirmo que esta é a CAM01** e clique em **Salvar e conectar** em até três minutos.
5. Em **Sistema**, selecione o número de canais que seu gravador oferece e clique em **Salvar**. Para verificar o acesso às gravações, faça uma busca separada.

### Usar um domínio DDNS

Em **Configurar DVR → Tipo de conexão → Domínio DDNS**, digite apenas o nome já cadastrado, como `dvr.exemplo.com`. Preencha as portas RTSP e DVRIP separadamente. Use somente um domínio de confiança. Teste a CAM01 e confira a imagem antes de salvar. Uma busca em **Gravações** verifica o acesso DVRIP.

O painel mantém o nome salvo e consulta o IPv4 ao iniciar cada conexão. Ele não cadastra nem atualiza o domínio no provedor. O DDNS não abre portas, não contorna CGNAT e não adiciona criptografia. É necessário que o DVR já esteja acessível a partir do computador. O painel web permanece em `127.0.0.1:8787`.

Salvar substitui a configuração anterior. Para retornar ao IP local, selecione **IP local** e repita o teste com o endereço privado.

> **Privacidade**  
> O painel escuta somente em `127.0.0.1:8787` e não tem login próprio. Use um computador de confiança. As credenciais ficam no arquivo local `.env` e podem aparecer nos argumentos do FFmpeg. Proteja esse arquivo e nunca publique URLs completas, senhas ou imagens privadas. As preferências de visualização ficam no navegador.

<details>
<summary>Já conheço o caminho RTSP ou quero configurar o arquivo .env</summary>

No formulário, escolha o caminho manual e informe a parte após a porta, começando pela barra e sem credenciais. Fora do perfil XMEye reconhecido, a transmissão manual habilita apenas a CAM01.

O programa cria o arquivo ao salvar. Para configurar manualmente uma instalação nova, copie `.env.example` para `.env`, sem substituir um arquivo existente. Reinicie após editar.

| Variável | Uso |
| --- | --- |
| `CAM01_RTSP_URL` | URL RTSP confirmada da CAM01 entre aspas simples, com caracteres reservados das credenciais codificados |
| `DVRIP_PORT` | Porta de consulta das gravações |
| `FFMPEG_BIN` | Nome ou caminho do executável do FFmpeg |

</details>

## Monitoramento

| Câmeras | 1 | 2 | 4 | 8 | 9 | 16 | 32 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Grade inicial no computador | 1×1 | 2×1 | 2×2 | 4×2 | 3×3 | 4×4 | 8×4 |

- **Destaque** — clique na estrela ao lado do nome ou escolha uma câmera no seletor **Sem destaque**. A imagem ganha espaço e as demais continuam visíveis. Clique outra vez na estrela para desfazer.
- **Ampliação** — use o ícone no canto inferior direito e pressione **Esc** para voltar.
- **Imagem** — **Original** preserva as proporções. **Preencher** pode cortar as bordas. **Esticar** pode deformar objetos.
- **Desempenho** — experimente uma grade menor e navegue pelas setas inferiores. A última página aproveita o espaço livre. Em telas pequenas, os cartões se reorganizam e pode haver rolagem.
- **Transmissão** — **Baixa latência** usa WebSocket. **Estável (HLS)** acumula mais vídeo e pode ajudar em redes instáveis. O painel tenta HLS se o modo rápido falhar.

Em **Sistema**, você pode manter a conexão em segundo plano, evitar reconexões por pausas do navegador e voltar à imagem atual ao retornar. Essas opções começam desligadas. Manter os canais ativos consome rede e processamento. O prazo para liberar canais sem uso pode ser de 10, 20, 60 ou 120 segundos. O padrão é 20 segundos.

## Gravações

**Exemplo** — para verificar uma entrega que ocorreu perto das 14h30, escolha a câmera da entrada e a data. Informe **14:25** e **14:35**, seguindo o relógio do gravador, e clique em **Buscar**.

A busca inclui arquivos inteiros que coincidem com esse período. Um arquivo iniciado às 14h20 pode aparecer se terminar depois das 14h25. Para atravessar a meia-noite, pesquise um dia por vez.

1. Clique em **Assistir** para começar a ver o vídeo durante a transferência. Se o navegador não suportar a prévia, aguarde a conclusão.
2. Use **Baixar** na linha ou **Baixar MP4** após a transferência. Salve a cópia desejada antes de fechar a janela ou mudar os filtros.
3. Para baixar em lote, marque horários em uma ou mais páginas e clique em **Baixar selecionados**. Mantenha a janela aberta e permita vários downloads no navegador.
4. Use **Pausar após este arquivo**, **Retomar fila** ou **Cancelar fila**. Confira na lista de downloads do navegador se os arquivos foram salvos. Em caso de erro, tente novamente os itens que ficaram marcados.

O servidor trabalha em memória, sem gravação contínua no computador. Os MP4 são gerados sem áudio, um por vez, com limite de 512 MiB de entrada e 30 minutos por transferência. Uma nova busca em outra aba pode substituir o índice atual. Vídeos apagados ou sobrescritos no DVR não podem ser recuperados pelo painel.

## Dúvidas

| Sintoma | O que conferir |
| --- | --- |
| O instalador não encontra o Python | Confira a versão com `python3 --version` no Linux ou `py -3 --version` no Windows. Verifique venv e pip. |
| O painel não abre | Mantenha o terminal aberto. Confira se já existe outra instância na porta 8787. |
| A câmera ficou pendente ou offline | Confira rede, credenciais, porta RTSP e suporte a H.264. Use **Tentar novamente**. |
| A imagem ao vivo funciona, mas a busca falha | Confira a porta DVRIP, o horário do DVR e a permissão de reprodução da conta. |
| Aparece “Pausada” ao trocar de janela | Verifique as opções de segundo plano em **Sistema**. A suspensão do computador pode exigir reconexão. |
| O FFmpeg não é aceito | Verifique RTSP, HLS, MP4, libx264, MJPEG e o filtro setts. Se necessário, configure `FFMPEG_BIN`. |

### Atualizar sem perder as credenciais

Termine os downloads. Se iniciou pelo terminal, encerre o servidor. Extraia a nova versão em outra pasta e execute o instalador correspondente. Se usa o início automático, escolha **S** na nova pasta para atualizar o destino. Antes de iniciar, copie somente o arquivo `.env` da instalação anterior para a nova pasta, se quiser manter os dados de acesso. Se o servidor anterior foi iniciado automaticamente, saia da sessão do computador e entre novamente. Confirme a versão em **Sobre**. Use **Ctrl + Shift + R** para atualizar a página se necessário.

## Desenvolvimento

A partir do código-fonte, execute o instalador da plataforma. Use o Python do ambiente local para instalar os pacotes de teste e executar a suíte sem um DVR.

```bash
# Linux
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

```powershell
# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

O teste opcional `tests/queue_browser.py` usa Playwright e Google Chrome, com dados simulados. Para gerar os ZIPs e as somas SHA-256 em `dist/`, execute `python -m app.version` e depois `python tools/package.py` com o Python do ambiente. O empacotador usa uma lista explícita de arquivos.

O servidor combina FastAPI, Uvicorn, FFmpeg e hls.js Light 1.6.13. A [licença do hls.js](app/static/vendor/LICENSE) acompanha a biblioteca. O painel e a Ajuda funcionam sem CDN. Mudanças no código da aplicação, nos recursos estáticos e nas dependências principais incrementam a versão em `version.json` na próxima verificação. Atualize a Ajuda e inclua o registro de versão em cada distribuição.

---

**Júlio César Valera**  
Professor de matemática, programação e robótica  
[julio@projetos.tec.br](mailto:julio@projetos.tec.br)
