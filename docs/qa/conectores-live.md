# Homologação dos conectores sociais do Pulse

Candidato: PR #16, código `0643a312f51fd2a187f5a15201a575b055b385e8`. O binário de
teste do Windows traz o rótulo 1.1.1-test no instalador, mas o aplicativo ainda
informa 1.1.0 internamente; registre o commit ou o artefato, não só a versão.

- [CI do candidato](https://github.com/Iquitim/pulse/actions/runs/47812766038)
- [Instalador de teste Windows e seu SHA-256](https://github.com/Iquitim/pulse/actions/runs/47813467404/artifacts/16057581227) (artefato temporário; usar só em VM/perfil de teste).
- Nenhum dos testes anteriores com API simulada conta como publicação ao vivo.

## 1. Preparar sem acessar nenhuma rede social

Use um checkout novo e **não** copie a pasta de dados, `.env` ou banco do Pulse
em uso. No Windows, se usar o instalador acima para testar o próprio pacote,
faça isso numa VM Windows descartável e sem dados pessoais, nunca por cima
da instalação de uso normal para este roteiro de conectores.

Para executar a mesma revisão por código, em Bash e com Python 3.12:

```sh
git clone --branch qa/pulse-social-live https://github.com/Iquitim/pulse.git pulse-qa
cd pulse-qa
cp docs/qa/pulse-social-test.env.example .env
chmod 600 .env
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -u -m uvicorn pulse_app:app --host 127.0.0.1 --port 18765 --no-access-log
```

Em outro terminal, `curl --fail http://127.0.0.1:18765/health` deve mostrar
`status: ok`. Abra exatamente `http://127.0.0.1:18765` no navegador. No primeiro
boot, use a senha única mostrada apenas no seu terminal para entrar com
`admin@pulse.com` e troque-a. Não compartilhe a saída do primeiro boot. Não
configure integração de IA nem ative a automação editorial. O admin tem
capacidade para as três contas (o plano gratuito só permite uma).
Em VM com o instalador, mantenha a mesma origem do Pulse aberto no navegador
e ajuste a porta do callback para a porta realmente utilizada (padrão 8765).

## 2. Testar de verdade, uma rede por vez

Somente após aprovar o perfil de teste, o texto e a publicação. Não há modo
de publicação fictícia nessas APIs: mesmo com app de desenvolvedor o post
pode aparecer na rede. Use perfis dedicados e apenas texto e imagem sintéticos.
Insira chaves, senhas e códigos diretamente no portal ou no Pulse de teste,
nunca no chat, em prints, em logs ou no Git. Não use a ação de publicação
instantânea com geração por IA; abra o composer manual e selecione só uma conta.

| Ordem | Configurar e conectar (sem publicar) | Publicar após aprovação | O que vale como evidência |
|---|---|---|---|
| 1. X | App de teste OAuth 2.0 como Web App, com leitura e escrita. Cadastre exatamente `http://127.0.0.1:18765/api/social/twitter/callback` se aceito no portal. Não alterne com `localhost`. No Pulse, confirme que o perfil conectado é o de teste. | Um texto manual, sem anexos. | Autorização volta ao Pulse, o @ correto aparece, há um único post com texto idêntico e o histórico coincide. |
| 2. Threads | App Meta com caso de uso Threads, perfil de teste autorizado no app e permissões `threads_basic` e `threads_content_publish`. Confirme no portal um callback HTTPS aceito na mesma origem do Pulse de QA com sufixo `/api/social/threads/callback`. Não reutilize o callback do X. | Um texto manual, sem anexos. | Autoriza a conta selecionada; o post publicado aparece no perfil com o texto correto e coincide com o histórico. |
| 3. Bluesky | Perfil de teste e senha de aplicativo, não a senha principal. Não precisa cadastrar callback para este conector. | Um texto manual com um PNG sintético pequeno (sugestão: 320×180, menos de 100 KB, sem metadados). | O post aparece uma vez, com texto e imagem. Texto sozinho não é aprovação. |

Texto sugerido para aprovação: “Teste técnico do Pulse. Publicação de homologação
do conector [rede]. ID: [identificador único].” Se der timeout ou resultado
ambíguo, confira o perfil antes de qualquer nova tentativa. Não force erro ou
repita em produção. No X, confirme no portal se o acesso de escrita está
habilitado e tem cobertura; não compre créditos sem autorização. A renovação
de credenciais é uma checagem separada e não está coberta por apenas um post.

**Limite deste ambiente:** o QA atual escuta apenas em loopback; não existe
URL compartilhada nem callback HTTPS contratado/cadastrado. Se o portal de
uma rede recusar o endereço local, pare o OAuth dessa rede. Antes de tornar a
instância acessível, valide controle de acesso e TLS na origem de QA, revise
o fluxo do Threads e confirme que URLs completas de autorização e retorno
não sejam registradas por nenhum componente da infraestrutura.
Não publique a instância de QA na internet nem abra túnel para contornar
esses pré-requisitos.

## 3. Registrar e fechar

| Rede | Perfil de teste verificado | Login | Post conferido na rede | Histórico | Evidência sanitizada / bloqueio |
|---|---|---|---|---|---|
| X | Pendente | Pendente | Pendente | Pendente | |
| Threads | Pendente | Pendente | Pendente | Pendente | |
| Bluesky | Pendente | Pendente | Pendente | Pendente | |

Para cada resultado: grave data/hora, commit, ambiente, ID da rodada e (se
apropriado) link do post autorizado; não grave query strings, cookies, tokens
ou cabeçalhos. Em caso de bloqueio, separe erro do Pulse de restrição do portal.
Pelo mesmo motivo, desconectar no Pulse não comprova revogação na rede: revogue
a autorização/senha no provedor quando terminar. Confirme separadamente com o
dono do perfil se os posts de teste devem ser apagados. Feche o ambiente e
não copie os dados de QA para a instalação normal.

Os três resultados reais precisam estar aprovados para declarar os três
conectores homologados. A decisão de merge/release é separada.

Referências: [SDK usado pelo conector do X](https://docs.tweepy.org/en/stable/authentication.html),
[coleção oficial do Threads da Meta](https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api),
[publicação com imagem no Bluesky](https://docs.bsky.app/docs/tutorials/creating-a-post).
