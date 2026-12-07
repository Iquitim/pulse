# Pulse

O Pulse é uma ferramenta open source para planejar, escrever e agendar posts no Bluesky, X e Threads. Você pode escrever manualmente ou usar IA como apoio. Rode no seu computador ou hospede a sua própria instância.

[Baixar o Pulse](https://github.com/Iquitim/pulse/releases/latest) · [Notas da versão 1.1.1](docs/releases/v1.1.1.md) · [Rodar a partir do código](#rodar-a-partir-do-código)

## Baixar e instalar

O programa pronto **não exige Python**. Baixe a versão para o seu sistema nas [Releases do GitHub](https://github.com/Iquitim/pulse/releases).

| Sistema | Instalar | Usar sem instalar |
| --- | --- | --- |
| Windows | Abra `Pulse-Setup-<versão>.exe`. O instalador cria um atalho no menu Iniciar. | Extraia `Pulse-<versão>-windows-portable.zip` e abra `Pulse.exe`. |
| macOS | Abra `Pulse-<versão>.dmg` e arraste `Pulse.app` para Aplicativos. | Extraia `Pulse-<versão>-mac.zip` e abra `Pulse.app`. |
| Linux x86-64 | No Ubuntu, instale `pulse_<versão>_amd64.deb`. | Extraia `Pulse-<versão>-linux-portable.zip` e execute `Pulse`. |

Na primeira execução, copie a senha temporária exibida **uma única vez no terminal ou log de inicialização**. Entre com `admin@pulse.com` e troque a senha quando o Pulse pedir. Não há senha padrão.

- **Windows:** abre em uma janela própria com o [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Se ele estiver ausente, instale-o ou abra explicitamente com `Pulse.exe --browser`. O **X** recolhe a janela para a bandeja; o mesmo atalho ou **Abrir o Pulse** restaura a janela. Para encerrar de vez, use **Sair do Pulse**.
- **macOS e Linux:** a interface abre no navegador. A interface usa um servidor local em `127.0.0.1`: por padrão, a porta é `8765` no Windows e escolhida ao iniciar no macOS e Linux. O terminal informa o endereço. Use `--port` para fixar outra porta.
- **Agendamentos:** o Pulse e o computador precisam estar ligados no horário do envio. Para agendar sem depender do seu computador, mantenha uma instância hospedada em execução.

### Atualização e dados locais

Baixe a nova versão na página de releases. O arquivo `SHA256SUMS` permite conferir a integridade dos downloads. No Windows, encerre pelo menu **Sair do Pulse** antes de atualizar. Se usa o ZIP portátil do Windows ou Linux, faça backup da pasta `data/` antes de trocar os arquivos.

| Modo | Onde ficam o banco, os uploads e as configurações |
| --- | --- |
| Windows instalado | `%APPDATA%\Pulse` |
| macOS (DMG e ZIP por padrão) | `~/Library/Application Support/Pulse` |
| Linux instalado | `$XDG_DATA_HOME/pulse` ou, por padrão, `~/.local/share/pulse` |
| ZIP portátil do Windows e Linux | Pasta `data/` ao lado do executável |

## Interface

Capturas da janela nativa do Pulse 1.1.1 no Windows, feitas com o pacote portátil e um perfil de demonstração. Clique para ampliar.

| Calendário | Editor | Configurações |
| --- | --- | --- |
| [![Calendário editorial do Pulse](docs/images/windows-v1.1.1/calendario.png)](docs/images/windows-v1.1.1/calendario.png) | [![Editor de posts e prévia do Pulse](docs/images/windows-v1.1.1/editor.png)](docs/images/windows-v1.1.1/editor.png) | [![Configurações do Pulse](docs/images/windows-v1.1.1/configuracoes.png)](docs/images/windows-v1.1.1/configuracoes.png) |

### Fluxo de trabalho

1. Em **Configurações**, conecte uma conta da rede em que quer publicar. Se quiser ajuda para escrever, configure Ollama, Gemini ou um provedor compatível com a API da OpenAI.
2. No **Editor**, escreva manualmente ou gere um rascunho. Confira a prévia e os limites da rede antes de publicar. Toda publicação usa uma conta que você conectou; configurar um modelo de IA não conecta nenhuma rede.
3. Use o **Calendário** para planejar horários e acompanhar envios. A **Biblioteca** reúne ideias e histórico; a **Visão geral** mostra o estado da operação.

Escrever e organizar rascunhos não exige um provedor de IA. A análise de qualidade e os insights do histórico só enviam conteúdo ao modelo quando solicitados. O Ollama local pode funcionar offline com o modelo já baixado; publicar e usar modelos remotos exige internet.

## Redes sociais

| Rede | O que o Pulse publica | Conexão | Validação na 1.1.1 |
| --- | --- | --- | --- |
| Bluesky | Texto e imagens | Senha de aplicativo | Login e publicação real com texto e imagem em ambiente isolado |
| X (Twitter) | Texto | OAuth 2.0 com PKCE ou credenciais OAuth 1.0a | Testes com provedor simulado; conta real ainda não validada |
| Threads | Texto | OAuth 2.0 pela API da Meta | Testes com provedor simulado; conta real ainda não validada |

No Windows, para autorizar X ou Threads por OAuth, abra o Pulse no navegador, faça login no Pulse e conecte a rede em **Configurações**. A janela e o navegador compartilham o banco, mas mantêm sessões e rascunhos locais separados. Cadastre no provedor a URI de retorno exata; se o provedor exigir HTTPS ou não aceitar um endereço local, use uma instância hospedada. A aba **Instruções** traz os caminhos de configuração.

Ao tentar de novo um agendamento, o Pulse não repete envios já confirmados. Se a rede não confirmar o resultado, confira o perfil antes de reenviar. Ele também não descarta anexos em silêncio para enviar só texto. Vídeos podem ser armazenados na galeria, mas não são publicados nesta versão.

## Rodar a partir do código

Use Python **3.12 ou superior**. Para desenvolvimento local:

```bash
git clone https://github.com/Iquitim/pulse.git
cd pulse
python3 start.py
```

No Windows, use `py -3.12 start.py` se o comando `python3` não estiver disponível. O inicializador cria o ambiente virtual, instala as dependências e gera as chaves em `.env` quando o arquivo ainda não existe. Acesse [http://localhost:8000](http://localhost:8000). Se preferir iniciar manualmente, instale `requirements.txt` no ambiente virtual, configure `.env` a partir do [.env.example](.env.example) e execute `python pulse_app.py`.

### Hospedagem e Docker

Para hospedar esta versão, use o procedimento a partir do código acima e configure HTTPS antes de expor a instância. Revise o cadastro público e faça backup do banco, dos uploads e do `.env`; sem a chave Fernet original, as credenciais já salvas não podem ser lidas.

O Docker Compose do repositório ainda precisa de ajustes antes de ser usado: o [Dockerfile](Dockerfile) aponta para `app.py`, mas o ponto de entrada é `pulse_app.py`. O exemplo também não monta um volume para os uploads.

## Desenvolvimento

O backend usa FastAPI e SQLAlchemy; a interface usa Jinja2, CSS e módulos JavaScript. O banco padrão é SQLite. Para localizar o código:

- [`app/`](app/): configuração, autenticação, agendamentos, API e conectores.
- [`templates/`](templates/) e [`static/`](static/): telas, estilos e interação.
- [`tests/`](tests/): testes unitários, de API e do aplicativo empacotado.
- [`packaging/`](packaging/): empacotamento e instaladores.

Com o servidor local em execução, a documentação interativa fica em [Swagger UI](http://127.0.0.1:8000/docs) ou [ReDoc](http://127.0.0.1:8000/redoc). Na versão empacotada, substitua a porta pela usada no lançamento.

```bash
python -m pytest
python -m pytest --cov=app tests/
```

O [GitHub Actions](https://github.com/Iquitim/pulse/actions) testa o projeto e gera os pacotes. Os testes dos conectores não pressupõem acesso a contas reais.

Para contribuir, veja [CONTRIBUTING.md](CONTRIBUTING.md). O Pulse é distribuído sob a [licença MIT](LICENSE).
