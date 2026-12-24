<p align="center">
  <img src="desktop/build/icon.png" alt="Icono de Investiment Guide" width="128">
</p>

<h1 align="center">Investiment Guide</h1>

<p align="center">
  <a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <strong>Español</strong> · <a href="README.fr.md">Français</a>
</p>

<p align="center">
  Tu cartera, el mercado, los impuestos y qué estudiar, en una app que funciona en tu propio ordenador.<br>
  Hecha principalmente para la <strong>bolsa brasileña (B3)</strong> y el <strong>plan de jubilación</strong>.<br>
  Análisis <strong>educativo</strong>: no envía órdenes y no es una recomendación de inversión.
</p>

<p align="center">
  <a href="https://github.com/natancabral/investiment-guide/releases/latest"><strong>⬇ Descargar la última versión</strong></a>
  &nbsp;·&nbsp; macOS · Windows 64 bits · Linux (.deb y .rpm)
</p>

<p align="center">
  <img src="docs/images/carteira.webp" alt="Cartera: patrimonio, asignación por clase, rendimientos, ganancias de capital y evolución del patrimonio" width="900">
</p>

## Enfoque

La app está pensada para el inversor brasileño: acciones, FII (fondos inmobiliarios) y ETF de la **B3**, renta fija brasileña (CDB, LCI, LCA, Tesouro Direto), el impuesto sobre la renta de Brasil (IRPF) y la **planificación de la jubilación**, incluido el INSS (seguridad social brasileña). La interfaz está en portugués.

## Por qué usarla

- **Local y privada.** La base de datos, los extractos y las claves se quedan en tu ordenador; las claves se cifran con el llavero del sistema. Sin inicio de sesión, sin nube.
- **La cartera sale de los extractos de la B3.** Importa los archivos del Área del Inversor (Área do Investidor) y la app calcula el precio medio, el resultado de las ventas, los rendimientos y el patrimonio a lo largo del tiempo.
- **De lo básico a los impuestos.** Plan de Acción, evaluación de acciones, nota de FII, renta fija, cripto, IRPF e impuesto de bolsa en un solo lugar.
- **La jubilación a la vista.** El Plan de Acción y la proyección muestran cómo crecen el patrimonio y las aportaciones hasta la jubilación, con el impuesto de cada clase y el INSS, en valores de hoy.
- **IA opcional.** Ollama funciona en local (por defecto); Claude, OpenAI u OpenRouter si lo prefieres.

## Pantallas

> Las capturas usan una cartera ficticia.

### Inicio

Índices del día, franja de cotizaciones, los que más subieron y bajaron (día, semana, mes, 3 meses) y un acceso a la guía para principiantes.

<p align="center"><img src="docs/images/inicio.webp" alt="Pantalla de inicio: índices del día, mayores subidas y bajadas" width="900"></p>

### Cartera

Patrimonio, asignación por clase, ganancia no realizada, resultado de las ventas, mejor y peor posición y el gráfico del patrimonio frente al valor invertido. También en tema oscuro.

<p align="center"><img src="docs/images/carteira-dark.webp" alt="Cartera en tema oscuro" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/proventos.webp" alt="Rendimientos recibidos por mes: rentas de FII, dividendos y JCP"><br><b>Rendimientos</b>: lo que se cobró cada mes, separado en rentas de FII, dividendos y JCP (intereses sobre el capital propio).</td>
    <td width="50%"><img src="docs/images/lancamentos.webp" alt="Compras y ventas registradas e importadas"><br><b>Compras y ventas</b>: el libro de movimientos, importado de la B3 o registrado a mano.</td>
  </tr>
</table>

### Planificar

El **Plan de Acción** pregunta tu perfil, tu plazo y cuánto vas a invertir, divide el dinero por clase, te dice qué comprar hoy y proyecta de 1 a 30 años con el impuesto de cada clase.

<p align="center"><img src="docs/images/plano.webp" alt="Plan de Acción: preguntas, división de la cartera y proyección" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/avaliar.webp" alt="Evaluar acciones: criterios que cumple cada acción"><br><b>Evaluar acciones</b>: escribe los códigos y mira, criterio por criterio, si vale la pena estudiar la compra.</td>
    <td width="50%"><img src="docs/images/rendafixa.webp" alt="Ofertas de renta fija de los bancos"><br><b>Renta fija</b>: CDB, LCI, LCA y Tesouro de los bancos, con el rendimiento neto y por encima de la inflación.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/projecao.webp" alt="Proyección del patrimonio hasta la jubilación"><br><b>Proyección de jubilación</b>: patrimonio, aportaciones e INSS a lo largo de los años, en valores de hoy.</td>
    <td width="50%"></td>
  </tr>
</table>

### Mercado

<table>
  <tr>
    <td width="50%"><img src="docs/images/mercado.webp" alt="Acciones, FII y ETF con media de 200 días y RSI"><br><b>Acciones, FII y ETF</b>: precio frente a la media de 200 días, RSI, caída desde el máximo y lectura del gráfico por la IA.</td>
    <td width="50%"><img src="docs/images/fiis.webp" alt="Nota de FII"><br><b>Nota de FII</b>: fondos comparados con los del mismo tipo (precio, renta, liquidez y gestión).</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/cripto.webp" alt="Indicadores de precio del Bitcoin"><br><b>Cripto</b>: Mayer Multiple, RSI semanal, Fear &amp; Greed y la calculadora de aportación periódica.</td>
    <td width="50%"><img src="docs/images/noticias.webp" alt="Noticias y vídeos con sentimiento"><br><b>Noticias y vídeos</b>: portales, canales y fuentes oficiales, resumidos y con sentimiento por la IA.</td>
  </tr>
</table>

### Impuestos

¿Declaración simplificada o completa? El cuestionario arma la declaración del impuesto sobre la renta de Brasil (IRPF) por etapas y compara las dos, con las reglas y fuentes oficiales de cada año. También calcula el impuesto de bolsa a partir del extracto de negociación de la B3.

<p align="center"><img src="docs/images/irpf.webp" alt="Impuesto sobre la renta: cuestionario y simulación" width="900"></p>

### Aprender (consejos)

Dos guías cortas, en capítulos: **Dinero en el día a día** (hábitos, fondo de emergencia, deudas, presupuesto, con calculadoras) e **Invertir** (del fondo de emergencia a la primera cartera).

<table>
  <tr>
    <td width="50%"><img src="docs/images/habitos.webp" alt="Dinero en el día a día: capítulos y calculadora de presupuesto"></td>
    <td width="50%"><img src="docs/images/aprender.webp" alt="Para principiantes: capítulos de la guía de inversión"></td>
  </tr>
</table>

## Instalar

Descarga el instalador de tu sistema en la página de [Releases](https://github.com/natancabral/investiment-guide/releases/latest):

| Sistema | Archivo | Instalación |
| --- | --- | --- |
| macOS | `-mac-arm64.dmg` (Apple Silicon) o `-mac-x64.dmg` (Intel) | arrastra la app a Aplicaciones. Sin firma: si macOS la bloquea, permítela en Ajustes › Privacidad y seguridad |
| Windows | `.exe` | ejecuta el instalador |
| Debian/Ubuntu | `.deb` | `sudo apt install ./<archivo>.deb` |
| Fedora/RHEL | `.rpm` | `sudo dnf install ./<archivo>.rpm` |

En la primera apertura la app instala sola lo que falte (uv/Python 3.13 y las bibliotecas; Deno, si es posible) y se abre, sin botones ni contraseña de administrador, en macOS, Windows y Linux. La base de datos (PostgreSQL 16) viene dentro de la app: no hace falta Docker. La IA local (Ollama y el modelo `gemma3:4b`) se instala después, en segundo plano; sin ella todo funciona, salvo los resúmenes y el análisis de noticias. Las claves de IA en la nube y el correo electrónico están en la configuración avanzada, y son opcionales. Si usabas una versión con Docker, tus datos se traen solos en la primera apertura. La app usa su propia base de datos y sus propios puertos (25441 y 28418) y no toca el entorno de desarrollo.

## Primeros pasos

1. **Cartera:** en el Área del Inversor de la B3, descarga los extractos de **Negociação** (negociación) y **Movimentação** (movimientos) e impórtalos en Carteira › Posições. Con ellos se arma el libro de movimientos (precio medio, resultado de las ventas, desdoblamientos, bonificaciones, rendimientos y patrimonio a lo largo del tiempo). La foto de la Posição (posiciones) sigue valiendo para renta fija, Tesouro y planes de pensiones.
2. **Plan de Acción:** responde las preguntas en Planejar para ver la división sugerida, qué comprar y la proyección hasta la jubilación.
3. **IA:** elige proveedor y modelo en Ajustes › IA. Ollama (`gemma3:4b`) es el predeterminado; para Claude, define `ANTHROPIC_API_KEY` o ejecuta `ant auth login`.

## Cómo está hecha

| Parte | Tecnología | Función |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Recoge RSS/YouTube/Copom, correo, mercado B3, Tesouro, macro, cripto, IA (Ollama/Claude), señales, proyecciones, API |
| `dashboard/` | React, Vite, TypeScript | Secciones en la barra lateral y pestañas arriba, en http://localhost:36254 |
| `desktop/` | Electron | App de escritorio, asistente de instalación y almacén de claves |
| `db/migrations/` | Postgres 16 (aplicadas por el analyzer, formato Flyway) | Esquema único |
| `config/` | YAML | `app.yaml` (intervalos, watchlist, perfil), `sources.yaml` (fuentes y bloqueos) |

Reglas que vale la pena leer: el Plan de Acción en `analyzer/src/analyzer/planner/action_plan.py` y el libro de la cartera en `analyzer/src/analyzer/portfolio/ledger.py`.

## Desarrollo

```bash
npm run dev
```

Una sola terminal: crea el `.env` si falta, levanta Postgres con las migraciones, la API y el dashboard en http://localhost:36254 (con Docker Desktop abierto). Rellena `BRAPI_TOKEN` y `ANTHROPIC_API_KEY` en el `.env` si quieres. El `Makefile` sigue funcionando (`make up`, `make analyzer`, `make dashboard`).

```bash
npm test
```

Evaluar modelos de IA: `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` genera `docs/llm-eval.md`. Ejecutar al iniciar sesión: ver `ops/README.md`.

## Generar el build

| Comando | Genera | Dónde ejecutar |
| --- | --- | --- |
| `npm run build` | todos los que el sistema puede | macOS: los cuatro |
| `npm run build:mac` | `.dmg` arm64 y x64 | macOS |
| `npm run build:win` | instalador `.exe` x64 | macOS o Windows |
| `npm run build:deb` | `.deb` x64 | macOS o Linux |
| `npm run build:rpm` | `.rpm` x64 | macOS o Linux |

Las dependencias se instalan automáticamente. Para el `.rpm` en macOS, el script ejecuta `brew install rpm` si falta; en Linux, instala antes el paquete `rpm`/`rpm-build`. Windows y Linux aún no se han probado en una máquina real.

Bibliotecas y datos de terceros: [THIRD_PARTY.md](THIRD_PARTY.md).

## Licencia

Licencia MIT. Ver [LICENSE](LICENSE).

## Autor

<table>
  <tr>
    <td>
      <img src="https://github.com/natancabral.png?s=100" width="100"/>
    </td>
    <td>
      Natan Cabral<br />
      <a href="mailto:natancabral@hotmail.com">natancabral@hotmail.com</a><br />
      <a href="https://github.com/natancabral/">https://github.com/natancabral/</a>
    </td>
  </tr>
</table>
