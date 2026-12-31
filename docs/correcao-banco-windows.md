# Correção: banco de dados travado ao abrir no Windows

Data: 31/12/2026 · Versão do app: 0.15.2 · Commit: `174ffef fix(desktop): banco travado ao abrir no Windows`

## Resumo

No Windows, o app desktop ficava parado na splash em **"Iniciando o banco de dados…"** e nunca abria o dashboard,
embora o Postgres embutido já estivesse pronto para aceitar conexões. A causa estava na forma como o app esperava o
`pg_ctl start` terminar. A correção é pequena e fica toda em `desktop/src/postgres.js`. Ela vem com um teste de
regressão, foi conferida com os binários reais do Postgres e testada no instalador: **o app abriu normalmente**.

Durante o trabalho também apareceram dois problemas no ambiente desta máquina (fora do projeto): o cache do npm
apontava para uma pasta sem permissão, e o PATH do usuário estava corrompido. O segundo foi corrigido. O primeiro
ainda está pendente.

---

## 1. O problema

### Sintomas

- A splash ficava presa em "Iniciando o banco de dados…" e o dashboard não abria.
- Ao fechar o app, o `postgres.exe` **continuava rodando** sozinho.
- Toda abertura registrava no `postgres.log`:
  `database system was not properly shut down; automatic recovery in progress`.
- Às vezes "funcionava na segunda vez".

### O que os logs mostraram

Logs em `%APPDATA%\Investiment Guide\logs`:

| Horário | Arquivo | Evento |
|---|---|---|
| 00:29:34.875 | `app.log` | `Iniciando o banco de dados…` (última linha, nada depois) |
| 00:29:35.785 | `postgres.log` | `starting PostgreSQL 16.16` |
| 00:29:39.764 | `postgres.log` | `database system is ready to accept connections` |

Ou seja, o banco ficou pronto em cerca de 5 segundos, mas o app nunca ficou sabendo disso. Depois que o app foi
fechado, o processo `postgres.exe` da última abertura continuava de pé e respondendo na porta 25441.

### Causa raiz

Em `desktop/src/postgres.js`, a função `exec()` roda os comandos do Postgres com stdout e stderr ligados a **pipes** e
só resolve a promessa no evento **`close`** do processo filho.

- O `pg_ctl start` sobe o servidor (`postgres.exe`) e sai.
- No Windows, o servidor **herda os handles** de stdout/stderr que o Node abriu para o `pg_ctl`.
- O evento `close` só dispara quando **todos** os donos do pipe fecham. Como o servidor continua vivo segurando o
  pipe, `close` nunca chega e `LocalPostgres.start()` nunca resolve.
- O `timeout` do `spawn` não resolve o problema: ele mata só o `pg_ctl`, e o pipe continua aberto pelo servidor.
- No macOS e no Linux o `pg_ctl` se separa dos descritores ao subir o servidor, por isso o problema só acontece no
  Windows.

### Efeitos em cadeia

1. A splash fica presa e a API (analyzer) nunca sobe.
2. Em `desktop/src/main.js`, `databaseStarted` só vira `true` depois que `start()` resolve. Como isso nunca acontecia,
   o `shutdown()` não chamava `postgres.stop()` ao sair, e o banco ficava órfão ou era morto à força. Daí a recuperação
   automática a cada abertura.
3. Na abertura seguinte, `runningPort()` encontrava o servidor órfão e o reaproveitava, sem passar pelo `pg_ctl start`.
   Por isso às vezes "funcionava na segunda vez".

### Reprodução

Um script de teste chamou `LocalPostgres.init()` e `start()` com os binários do app instalado
(`resources\postgres\bin`), num cluster temporário:

| | init | servidor pronto | `start()` resolveu |
|---|---|---|---|
| **Antes** | 12,7 s | logo depois do init | **não resolveu em 20 s**; só resolveu quando o servidor foi parado |
| **Depois** | 8,4 s | logo depois do init | **0,3 s** depois do init; `stop()` funcionou |

O fato de `start()` ter resolvido no instante em que o servidor foi parado confirmou que ele esperava o pipe fechar.

---

## 2. Problema secundário encontrado nos testes

O teste que já existia, "comando que sai na hora, sem ler stdin, não dispara write EPIPE", **falhava no Windows antes da
correção** (três de três rodadas) com:

```
Error: write EOF  (code: 'EOF', errno: -4095)
```

No Windows, escrever no stdin de um processo que já saiu gera o erro `EOF`, e não `EPIPE`. O handler de erro do stdin
ignorava só `EPIPE` e `ECONNRESET`, então rejeitava a promessa. No app, isso pode fazer a criação do banco
(`postgres --single`, usado em `init()` para o `CREATE DATABASE`) falhar sem motivo real.

---

## 3. Soluções aplicadas no código

### Arquivos alterados

| Arquivo | Mudança |
|---|---|
| `desktop/src/postgres.js` | `exec()` ganhou a opção `daemon`. `start()` passou a usá-la. O stdin agora também ignora `EOF`. |
| `desktop/test/postgres.test.js` | Novo teste de regressão para comando que deixa um processo rodando. |
| `docs/correcao-banco-windows.md` | Este documento. |

### `desktop/src/postgres.js`

**a) Opção `daemon` em `exec()`**, para comandos que deixam um processo rodando (como o `pg_ctl start`):

- Com `daemon: true`, o comando roda com `stdio: "ignore"`, sem pipes, e não há nada para o servidor herdar. A saída do
  servidor já vai para o arquivo passado em `-l` (`postgres.log`).
- A promessa resolve no evento **`exit`** (o processo saiu) em vez de `close` (todos os pipes fecharam).
- `child.stdout` e `child.stderr` passam a ser acessados com `?.`, porque não existem quando `stdio` é `"ignore"`.

```js
function exec(cmd, args, { input, env, timeout = 120000, daemon = false } = {}) {
  ...
  stdio: daemon ? "ignore" : [input != null ? "pipe" : "ignore", "pipe", "pipe"],
  ...
  child.stdout?.on("data", ...);
  child.stderr?.on("data", ...);
  child.on(daemon ? "exit" : "close", (code) => resolve({ code, out: out.trim() }));
```

**b) `LocalPostgres.start()`** passa `{ daemon: true }` ao chamar `pg_ctl start`. Se o banco não subir, a mensagem de
erro continua vindo do fim do `postgres.log`, como antes.

```js
const r = await exec(this.exe("pg_ctl"), ["start", "-D", this.dataDir, "-w", "-t", "90", "-l", this.logFile,
  "-o", `-p ${port} -c listen_addresses=127.0.0.1`], { daemon: true });
```

**c) Erros do stdin**: `EOF` foi adicionado à lista de erros ignorados.

```js
if (!["EPIPE", "ECONNRESET", "EOF"].includes(error.code)) reject(error);
```

Os outros comandos (`initdb`, `postgres --single`, `pg_ctl status`, `pg_ctl stop`) continuam com pipes e `close`,
porque precisam da saída e não deixam processos rodando.

### `desktop/test/postgres.test.js`

Novo teste: **"comando que deixa um processo rodando (como pg_ctl start) termina sem esperar por ele"**.

- Um processo filho sobe um "neto" separado (`detached`) que herda stdout/stderr e fica vivo por 30 s, e então sai.
  É o que o `pg_ctl` faz com o `postgres` no Windows.
- O teste exige que `exec(..., { daemon: true })` termine em menos de 10 s com código 0.
- No final, o neto é encerrado pelo PID gravado num arquivo temporário.

**Sem a correção, o teste falha** (`demorou 30151 ms: esperou o processo que ficou rodando`). Com a correção, passa.

### Resultado dos testes

```
npm test  (em desktop/)
tests 21 · pass 17 · fail 0   (3 rodadas; 4 testes são pulados de propósito por serem de outras plataformas)
```

---

## 4. Instalador de teste

- Gerado com `SKIP_VERSION_BUMP=1 node scripts/run.mjs build win`, para **não** subir a versão nem criar commit e tag
  enquanto a correção ainda não estava commitada.
- Arquivo: `desktop/release.noindex/investiment-guide-desktop-0.15.2-win-x64.exe` (cerca de 151 MB, sem assinatura de
  código).
- Conferido: o `app.asar` gerado contém a correção (`daemon: true` e o tratamento de `EOF`), e
  `resources/postgres/bin` traz os binários do Postgres.
- **Teste no instalador: o app abriu normalmente**, sem ficar preso na splash.

Antes de testar, é preciso parar o Postgres que tinha ficado rodando sozinho. Senão o app só o reaproveita e o código
novo não roda:

```powershell
& "$env:LOCALAPPDATA\Programs\Investiment Guide\resources\postgres\bin\pg_ctl.exe" stop -D "$env:APPDATA\Investiment Guide\pgdata" -m fast
```

---

## 5. Problemas de ambiente desta máquina (fora do projeto)

### 5.1 Cache do npm sem permissão (pendente)

O primeiro build falhou no `npm ci` do dashboard com `EPERM`. O npmrc global (`%APPDATA%\npm\etc\npmrc`) define:

```
cache = "C:\Users\Firstname~1\AppData\Roaming\npm-cache"
```

O npm não tem permissão de escrita nessa pasta. O build passou usando o cache padrão só naquela execução, sem mudar a
configuração:

```powershell
$env:npm_config_cache = "$env:LOCALAPPDATA\npm-cache"; npm run build:win
```

**Solução definitiva (a fazer):** remover ou corrigir a linha `cache` do npmrc global, por exemplo:

```powershell
npm config delete cache --location=global
```

### 5.2 PATH do usuário corrompido (corrigido)

**Sintoma:** no PowerShell, `node` e `winget` não eram reconhecidos ("is not recognized…"), embora estivessem
instalados.

**Diagnóstico do PATH do usuário (`HKCU\Environment\Path`):**

- 18.383 caracteres e 545 entradas, quase todas repetidas. É o efeito típico de vários
  `setx PATH "%PATH%;..."`, cada um copiando o PATH inteiro de novo.
- 24 aspas soltas. O Windows trata o trecho entre aspas como uma pasta só, o que escondia dezenas de pastas reais.
- Entradas literais `%PATH` e `.`.
- Faltava `%LOCALAPPDATA%\Microsoft\WindowsApps`, onde fica o `winget.exe`.

**Solução aplicada:**

1. Backups guardados na pasta do usuário:
   - `%USERPROFILE%\path-usuario-backup-2026-12-31.txt`: o PATH antigo em texto.
   - `%USERPROFILE%\environment-backup-2026-12-31.reg`: a chave `HKCU\Environment` inteira. Dois cliques no arquivo
     restauram o estado anterior.
2. Novo PATH do usuário com **32 pastas** (1.108 caracteres): `WindowsApps` primeiro, depois as pastas que já existiam,
   sem repetição, sem aspas, sem `%PATH` e `.`, e só as que existem no disco.
3. Gravado com `[Environment]::SetEnvironmentVariable("Path", ..., "User")`.

**Verificação** (com o PATH que um terminal novo recebe, Machine + User):

| Comando | Encontrado em |
|---|---|
| node | `C:\Program Files\nodejs\node.exe` (v24.15.0) |
| npm | `C:\Program Files\nodejs\npm.ps1` |
| yarn | `C:\Program Files (x86)\Yarn\bin\yarn.cmd` |
| git | `C:\Program Files\Git\mingw64\bin\git.exe` |
| winget | `%LOCALAPPDATA%\Microsoft\WindowsApps\winget.exe` (v1.30) |
| python / uv / deno | encontrados |

Terminais que já estavam abertos continuam com o PATH antigo até serem reabertos.

**Ainda com problema:** o PATH do **sistema** (Machine) tem o mesmo tipo de defeito (aspas soltas, `%PATH`, `.`). Ele
só pode ser corrigido por um administrador e ficou fora desta correção. As pastas que importam já foram repostas no
PATH do usuário.

### 5.3 Comando de build

`yarn build:win64` não existe no projeto. Os comandos são:

```powershell
npm run build:win
```

O build normal sobe a versão e cria o commit `chore: versão X.Y.Z` e a tag `vX.Y.Z`. Para um build de teste sem isso:

```powershell
$env:SKIP_VERSION_BUMP = "1"; npm run build:win
```

---

## 6. Situação atual e pendências

| Item | Situação |
|---|---|
| Correção do start do Postgres no Windows | ✅ Commitada em `main` (`174ffef`) |
| Teste de regressão | ✅ Passa; falha sem a correção |
| Teste no instalador | ✅ O app abriu normalmente |
| PATH do usuário | ✅ Corrigido, com backup |
| Push do commit para o GitHub | ⏳ Pendente: o `git push` ficou esperando login no GitHub |
| npmrc global (`cache = C:\Users\Firstname~1\...`) | ⏳ A corrigir |
| PATH do sistema (Machine) | ⏳ A corrigir como administrador |
| Nova versão publicada (Release no GitHub) | ⏳ Não gerada; o instalador de teste saiu como 0.15.2, sem tag |
| Este documento | Criado, ainda não commitado |
