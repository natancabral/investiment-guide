<p align="center">
  <img src="desktop/build/icon.png" alt="Icône d'Investiment Guide" width="128">
</p>

<h1 align="center">Investiment Guide</h1>

<p align="center">
  <a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <strong>Français</strong>
</p>

<p align="center">
  Votre portefeuille, le marché, les impôts et quoi apprendre, dans une application qui tourne sur votre propre ordinateur.<br>
  Conçue avant tout pour la <strong>bourse brésilienne (B3)</strong> et la <strong>préparation de la retraite</strong>.<br>
  Analyse <strong>pédagogique</strong> : elle n'envoie aucun ordre et ne constitue pas un conseil en investissement.
</p>

<p align="center">
  <a href="https://github.com/natancabral/investiment-guide/releases/latest"><strong>⬇ Télécharger la dernière version</strong></a>
  &nbsp;·&nbsp; macOS · Windows 64 bits · Linux (.deb et .rpm)
</p>

<p align="center">
  <img src="docs/images/carteira.webp" alt="Portefeuille : patrimoine, répartition par classe, revenus, plus-values et évolution du patrimoine" width="900">
</p>

## Objectif

L'application est pensée pour l'investisseur brésilien : actions, FII (fonds immobiliers) et ETF cotés sur la **B3**, revenu fixe brésilien (CDB, LCI, LCA, Tesouro Direto), impôt sur le revenu brésilien (IRPF) et **préparation de la retraite**, y compris l'INSS (sécurité sociale brésilienne). L'interface est en portugais.

## Pourquoi l'utiliser

- **Locale et privée.** La base de données, les relevés et les clés restent sur votre ordinateur ; les clés sont chiffrées avec le trousseau du système. Pas de compte, pas de cloud.
- **Le portefeuille vient des relevés de la B3.** Importez les fichiers de l'Espace Investisseur (Área do Investidor) et l'application calcule le prix moyen, le résultat des ventes, les revenus et le patrimoine dans le temps.
- **De la base aux impôts.** Plan d'action, évaluation d'actions, note des FII, revenu fixe, crypto, IRPF et impôt boursier au même endroit.
- **La retraite en ligne de mire.** Le Plan d'action et la projection montrent comment le patrimoine et les versements grandissent jusqu'à la retraite, avec l'impôt de chaque classe et l'INSS, en valeur d'aujourd'hui.
- **IA facultative.** Ollama tourne en local (par défaut) ; Claude, OpenAI ou OpenRouter si vous le souhaitez.

## Écrans

> Les captures utilisent un portefeuille fictif.

### Accueil

Indices du jour, bandeau de cours, plus fortes hausses et baisses (jour, semaine, mois, 3 mois) et un raccourci vers le guide du débutant.

<p align="center"><img src="docs/images/inicio.webp" alt="Écran d'accueil : indices du jour, plus fortes hausses et baisses" width="900"></p>

### Portefeuille

Patrimoine, répartition par classe, plus-value latente, résultat des ventes, meilleure et pire position et le graphique du patrimoine face au montant investi. Aussi en thème sombre.

<p align="center"><img src="docs/images/carteira-dark.webp" alt="Portefeuille en thème sombre" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/proventos.webp" alt="Revenus reçus par mois : revenus de FII, dividendes et JCP"><br><b>Revenus</b> : ce qui a été versé chaque mois, réparti entre revenus de FII, dividendes et JCP (intérêts sur fonds propres).</td>
    <td width="50%"><img src="docs/images/lancamentos.webp" alt="Achats et ventes saisis et importés"><br><b>Achats et ventes</b> : le registre des mouvements, importé de la B3 ou saisi à la main.</td>
  </tr>
</table>

### Planifier

Le **Plan d'action** vous demande votre profil, votre horizon et combien vous allez investir, répartit l'argent par classe, indique quoi acheter aujourd'hui et projette de 1 à 30 ans avec l'impôt de chaque classe.

<p align="center"><img src="docs/images/plano.webp" alt="Plan d'action : questions, répartition du portefeuille et projection" width="900"></p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/avaliar.webp" alt="Évaluer des actions : critères remplis par chaque action"><br><b>Évaluer des actions</b> : saisissez les codes et voyez, critère par critère, si l'achat mérite d'être étudié.</td>
    <td width="50%"><img src="docs/images/rendafixa.webp" alt="Offres de revenu fixe des banques"><br><b>Revenu fixe</b> : CDB, LCI, LCA et Tesouro des banques, avec le rendement net et au-dessus de l'inflation.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/projecao.webp" alt="Projection du patrimoine jusqu'à la retraite"><br><b>Projection retraite</b> : patrimoine, versements et INSS au fil des années, en valeur d'aujourd'hui.</td>
    <td width="50%"></td>
  </tr>
</table>

### Marché

<table>
  <tr>
    <td width="50%"><img src="docs/images/mercado.webp" alt="Actions, FII et ETF avec moyenne 200 jours et RSI"><br><b>Actions, FII et ETF</b> : prix face à la moyenne mobile 200 jours, RSI, baisse depuis le plus haut et lecture du graphique par l'IA.</td>
    <td width="50%"><img src="docs/images/fiis.webp" alt="Note des FII"><br><b>Note des FII</b> : fonds comparés à ceux du même type (prix, revenu, liquidité et gestion).</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/cripto.webp" alt="Repères de prix du Bitcoin"><br><b>Crypto</b> : Mayer Multiple, RSI hebdomadaire, Fear &amp; Greed et le calculateur de versements réguliers.</td>
    <td width="50%"><img src="docs/images/noticias.webp" alt="Actualités et vidéos avec sentiment"><br><b>Actualités et vidéos</b> : portails, chaînes et sources officielles, résumés et analysés en sentiment par l'IA.</td>
  </tr>
</table>

### Impôts

Déclaration simplifiée ou complète ? Le questionnaire construit la déclaration d'impôt sur le revenu brésilienne (IRPF) étape par étape et compare les deux, avec les règles et sources officielles de chaque année. Il calcule aussi l'impôt boursier à partir du relevé de négociation de la B3.

<p align="center"><img src="docs/images/irpf.webp" alt="Impôt sur le revenu : questionnaire et simulation" width="900"></p>

### Apprendre (conseils)

Deux guides courts, en chapitres : **L'argent au quotidien** (habitudes, épargne de précaution, dettes, budget, avec des calculateurs) et **Investir** (de l'épargne de précaution au premier portefeuille).

<table>
  <tr>
    <td width="50%"><img src="docs/images/habitos.webp" alt="L'argent au quotidien : chapitres et calculateur de budget"></td>
    <td width="50%"><img src="docs/images/aprender.webp" alt="Pour débutants : chapitres du guide d'investissement"></td>
  </tr>
</table>

## Installer

Téléchargez l'installateur de votre système sur la page [Releases](https://github.com/natancabral/investiment-guide/releases/latest) :

| Système | Fichier | Installation |
| --- | --- | --- |
| macOS | `-mac-arm64.dmg` (Apple Silicon) ou `-mac-x64.dmg` (Intel) | glissez l'application dans Applications. Non signée : si macOS la bloque, autorisez-la dans Réglages › Confidentialité et sécurité |
| Windows | `.exe` | lancez l'installateur |
| Debian/Ubuntu | `.deb` | `sudo apt install ./<fichier>.deb` |
| Fedora/RHEL | `.rpm` | `sudo dnf install ./<fichier>.rpm` |

Au premier lancement, l'application installe seule ce qui manque (uv/Python 3.13 et les bibliothèques ; Deno, si possible) et s'ouvre, sans bouton ni mot de passe administrateur, sur macOS, Windows et Linux. La base de données (PostgreSQL 16) est incluse dans l'application : pas besoin de Docker. L'IA locale (Ollama et le modèle `gemma3:4b`) s'installe ensuite, en arrière-plan ; sans elle tout fonctionne, sauf les résumés et l'analyse des actualités. Les clés d'IA dans le cloud et l'e-mail se trouvent dans les paramètres avancés, facultatifs. Si vous utilisiez une version avec Docker, vos données sont reprises automatiquement au premier lancement. L'application utilise sa propre base et ses propres ports (25441 et 28418) et ne touche pas à l'environnement de développement.

## Premiers pas

1. **Portefeuille :** dans l'Espace Investisseur de la B3, téléchargez les relevés **Negociação** (négociation) et **Movimentação** (mouvements) et importez-les dans Carteira › Posições. Ils construisent le registre des mouvements (prix moyen, résultat des ventes, divisions d'actions, actions gratuites, revenus et patrimoine dans le temps). L'instantané Posição (positions) reste valable pour le revenu fixe, le Tesouro et l'épargne retraite.
2. **Plan d'action :** répondez aux questions dans Planejar pour voir la répartition suggérée, quoi acheter et la projection jusqu'à la retraite.
3. **IA :** choisissez le fournisseur et le modèle dans Ajustes › IA. Ollama (`gemma3:4b`) est le choix par défaut ; pour Claude, définissez `ANTHROPIC_API_KEY` ou lancez `ant auth login`.

## Comment c'est fait

| Partie | Technologie | Rôle |
| --- | --- | --- |
| `analyzer/` | Python 3.13, FastAPI, APScheduler | Collecte RSS/YouTube/Copom, e-mail, marché B3, Tesouro, macro, crypto, IA (Ollama/Claude), signaux, projections, API |
| `dashboard/` | React, Vite, TypeScript | Sections dans la barre latérale et onglets en haut, sur http://localhost:36254 |
| `desktop/` | Electron | Application de bureau, assistant d'installation et coffre de clés |
| `db/migrations/` | Postgres 16 (appliquées par l'analyzer, format Flyway) | Schéma unique |
| `config/` | YAML | `app.yaml` (intervalles, watchlist, profil), `sources.yaml` (sources et blocages) |

Règles à lire : le Plan d'action dans `analyzer/src/analyzer/planner/action_plan.py` et le registre du portefeuille dans `analyzer/src/analyzer/portfolio/ledger.py`.

## Développement

```bash
npm run dev
```

Un seul terminal : crée le `.env` s'il manque, démarre Postgres avec les migrations, l'API et le dashboard sur http://localhost:36254 (Docker Desktop ouvert). Renseignez `BRAPI_TOKEN` et `ANTHROPIC_API_KEY` dans le `.env` si vous le souhaitez. Le `Makefile` fonctionne toujours (`make up`, `make analyzer`, `make dashboard`).

```bash
npm test
```

Évaluer des modèles d'IA : `cd analyzer && uv run analyzer eval --models "ollama:gemma3:4b,finbert"` génère `docs/llm-eval.md`. Lancer à l'ouverture de session : voir `ops/README.md`.

## Générer le build

| Commande | Génère | Où l'exécuter |
| --- | --- | --- |
| `npm run build` | tout ce que le système peut générer | macOS : les quatre |
| `npm run build:mac` | `.dmg` arm64 et x64 | macOS |
| `npm run build:win` | installateur `.exe` x64 | macOS ou Windows |
| `npm run build:deb` | `.deb` x64 | macOS ou Linux |
| `npm run build:rpm` | `.rpm` x64 | macOS ou Linux |

Les dépendances s'installent automatiquement. Pour le `.rpm` sur macOS, le script lance `brew install rpm` si besoin ; sous Linux, installez d'abord le paquet `rpm`/`rpm-build`. Windows et Linux n'ont pas encore été testés sur une vraie machine.

Bibliothèques et données tierces : [THIRD_PARTY.md](THIRD_PARTY.md).

## Licence

Licence MIT. Voir [LICENSE](LICENSE).

## Auteur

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
