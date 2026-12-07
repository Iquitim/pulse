# Teste da interface em Chromium

Execute em uma cópia local descartável do Pulse, com banco vazio, cadastro
aberto, nenhum conector de redes sociais e sem dados de produção.

```sh
# Terminal 1: ambiente Python com requirements.txt instalado
sandbox=$(mktemp -d)
PULSE_ENV_FILE="$sandbox/pulse.env" DATABASE_URL="sqlite:///$sandbox/pulse.db" \
  python -m uvicorn pulse_app:app --host 127.0.0.1 --port 18765

# Terminal 2: a partir da raiz do repositório
npm install --prefix tests/browser --no-save --package-lock=false playwright
npm exec --prefix tests/browser -- playwright install chromium
node tests/browser/editorial.mjs
```

O teste cadastra uma conta local de teste, percorre as seis abas principais,
confere os atalhos e garante que os emojis digitados no rascunho sobrevivem à
troca de rede e ao recarregamento da página. Não faz publicação real.
