# Contexte du projet poc-mesh-local

Document de reprise : à joindre au début de toute nouvelle conversation avec Claude
(avec une archive du dépôt), et à tenir à jour à chaque étape terminée.

Dernière mise à jour : 2026-12-11, fin de l'étape 1.

## 1. Objectif

Montrer qu'on peut **normaliser l'exposition des webAPI** aujourd'hui portées par
**MuleSoft Flex** (renommé Omni Gateway en 2026) et **Apigee**, avec une pile open source,
et appliquer des policies d'API sur le trafic **est-ouest** (comme Flex), pas seulement
nord-sud.

Idée directrice : Flex est lui-même un Envoy. Le sidecar Envoy d'Istio joue le même rôle,
devant chaque service (Kubernetes et VM). Ce qu'il faut ajouter, c'est un modèle
« une API + des policies nommées », piloté en CI/CD : le **descripteur pivot**.

## 2. Contexte de l'entreprise

- Cible de production : **AKS**, avec **Cilium (BYO CNI) et Istio installés par nos soins**
  (pas l'add-on Istio managé, qui bloque `WorkloadEntry`, `WorkloadGroup` et `WasmPlugin`).
- Passerelles existantes : MuleSoft Flex, Apigee, entre autres.
- Workloads en **Python**.
- Briques visées à terme : Cilium, Istio (sidecar), Keycloak (OAuth2), OPA + OPA Control
  Plane, extensions Envoy (Wasm), OpenTelemetry Collector, Backstage.
- Besoin clé : un outil qui configure les règles et **déploie l'exposition de chaque webAPI
  automatiquement depuis la CI/CD**, pour normaliser entre passerelles.

## 3. Décisions prises

| Décision | Raison | Trace |
|---|---|---|
| Un descripteur pivot `ApiExposure` par API, indépendant des passerelles | Normaliser Flex, Apigee et Istio ; migrer API par API | `docs/adr/0001-descripteur-pivot.md` |
| Istio et Cilium self-managed sur AKS | L'add-on managé bloque VM et Wasm | `docs/adr/0002-istio-cilium-self-managed.md` |
| Pas d'APIM nord-sud séparé (APISIX écarté) | Un seul modèle de policies : Envoy partout | conversation du 2026-12-11 |
| Policies attachées au sidecar du backend, pas à la passerelle | S'appliquent aussi aux appels est-ouest (« passerelle répartie ») | `tools/apigen/src/apigen/targets/istio.py` |
| Istio en mode sidecar (pas ambient) | Intégration des VM pas mature en ambient | conversation du 2026-12-11 |
| Policies L7 côté Istio uniquement, Cilium en L3/L4 | Éviter le « split brain » | `infra/cilium/values.yaml` |
| Simulation locale : kind (Kubernetes), conteneur systemd (VM), réseau Docker `kind` (SI) | Tout dans Docker sur le Mac | `README.md` |

## 4. État actuel : étape 1 validée

`make up` puis `make expose` et `make demo` : les 4 cas passent.

| Appelant | Réponse |
|---|---|
| sans token | 403 |
| token falsifié | 401 |
| `partner-client` (token valide, sans contrat) | 403 |
| `orders-client` (contrat) | 200, avec `"caller": "orders-client"` |

## 5. Environnement de Michel

- Mac Apple Silicon, Docker Desktop (Kubernetes intégré désactivé), outils via Homebrew :
  kind, kubectl, helm **4.2.4**, make. `jq` 1.6 et `python3` 3.12 viennent d'Anaconda (env `base`).
- Un ancien POC Consul + Envoy a existé sur la même machine (cluster kind séparé).
- Versions épinglées dans `versions.env` : Cilium 1.20.2, Istio 1.32.0, Gateway API v1.5.1,
  Keycloak 26.8.2.

Problèmes rencontrés et résolus :
- Les charts Helm d'Istio ont quitté Google Cloud à partir de la 1.31 :
  dépôt `https://blob.istio.io/istio-release/charts` (corrigé dans le Makefile).
- Fichiers commençant par un point perdus à la copie depuis le Finder
  (`.gitignore`, `.github/`, `.vscode/`, `.editorconfig`) : copier avec `cp -R` dans le terminal.
- `.gitignore` complété pour exclure `.env` et `.env.*` (mais pas `versions.env`).

## 6. Carte des fichiers (ordre conseillé pour les explications)

**A. Socle simulé (infra/)**
1. `versions.env` : versions épinglées, lues par le Makefile et Docker Compose.
2. `infra/kind/cluster.yaml` : cluster kind 3 nœuds sans CNI (simule AKS en BYO CNI).
3. `infra/cilium/values.yaml` : Cilium compatible Istio (`cni.exclusive=false`, `socketLB.hostNamespaceOnly=true`).
4. `infra/istio/istiod-values.yaml` : istiod avec Istio CNI, logs d'accès, démarrage ordonné.
5. `infra/istio/mesh-mtls.yaml` : mTLS STRICT dans tout le mesh.
6. `infra/gateway/edge.yaml` : passerelle d'entrée Envoy via Gateway API.
7. `infra/si/compose.yaml` : Keycloak hors cluster, sur le réseau Docker `kind`.
8. `infra/si/keycloak/realm-poc.json` : realm `poc`, clients `orders-client` et `partner-client` (secrets factices).

**B. Workload**
9. `services/orders/app/main.py` : service FastAPI sans aucune logique de sécurité.
10. `services/orders/Dockerfile`, `requirements.txt`, `.dockerignore`.
11. `k8s/orders/` : namespace avec injection du sidecar, ServiceAccount (identité SPIFFE), Deployment, Service.

**C. Exposition normalisée (le cœur du POC)**
12. `apis/orders/api.yaml` : le descripteur pivot.
13. `apis/orders/openapi.yaml` : contrat de l'API.
14. `tools/apigen/src/apigen/schema/api-exposure.schema.json` : format du descripteur (aussi utilisé par VS Code).
15. `tools/apigen/src/apigen/descriptor.py` : chargement et validation.
16. `tools/apigen/src/apigen/targets/istio.py` : traduction en HTTPRoute, RequestAuthentication, AuthorizationPolicy.
17. `tools/apigen/src/apigen/cli.py` : commandes `apigen validate` et `apigen generate`.
18. `tools/apigen/tests/test_apigen.py` : 9 tests.
19. `tools/apigen/pyproject.toml` : paquet Python, dépendances, réglages ruff et pytest.

**D. Orchestration, démo, outillage**
20. `Makefile` : toutes les commandes (`make help`).
21. `scripts/demo.sh` et `demo/orders.http` : la démo en terminal et dans VS Code.
22. `.github/workflows/ci.yaml` : CI (lint, tests, validation, génération, build de l'image).
23. `.vscode/`, `.editorconfig`, `.gitignore`.
24. `README.md`, `docs/adr/`.

## 7. Prochaine étape (étape 2, en attente)

Michel souhaite d'abord comprendre chaque fichier. Ensuite :

1. Ajouter au descripteur pivot les policies `rate-limit` (quota par client) et
   `client-contract` (contrats par client et par opération, par exemple lecture seule).
2. Trancher en testant : **Kuadrant** (AuthPolicy, RateLimitPolicy, module proxy-wasm
   `wasm-shim`) ou **OPA en `ext_authz`** pour porter ces policies.
3. **Entrée attendue de Michel** : une ou deux vraies API Flex anonymisées (configuration
   ou liste des policies avec paramètres), idéalement une API Apigee, pour concevoir le
   descripteur à partir de cas réels.

## 8. Feuille de route complète

1. Squelette de bout en bout : **fait**.
2. Policies `rate-limit` et `client-contract` (Kuadrant ou OPA).
3. Est-ouest : 2e service, règles service à service par identité SPIFFE.
4. Conteneur « VM » dans le mesh : east-west gateway, `WorkloadGroup`, cloud-provider-kind.
5. OPA Control Plane + MinIO, OpenTelemetry Collector.
6. Portage d'une vraie policy Flex (PDK Rust) en `WasmPlugin`.
7. Cible `flex` (mode local) dans apigen, puis Backstage (catalogue + templates).

## 9. Points ouverts et pièges connus

- Sans token, Istio renvoie **403** (pas 401) ; seul un token invalide donne 401.
- Kuadrant cible les Gateways : sa couverture du trafic est-ouest en mode sidecar est à vérifier.
- Policies Flex écrites avec le PDK : le `.wasm` n'est sans doute pas portable tel quel
  (couche `pdk` propre à MuleSoft) ; la logique Rust, elle, est récupérable. À tester.
- Policies Flex écrites directement avec le SDK proxy-wasm : probablement portables
  en adaptant le format de configuration.
- Cilium ne couvre pas les VM (external workloads retirés) : gouvernance des VM par Istio + OPA seulement.
- `EnvoyFilter` : fragile entre versions d'Istio ; préférer `WasmPlugin`, `AuthorizationPolicy` CUSTOM, API Telemetry.
- Helm 4 : `--wait` est plus strict ; en cas de blocage, `--wait=legacy`.
- Apple Silicon : vérifier l'existence en arm64 du paquet `istio-sidecar.deb` avant l'étape VM.
- Docker Desktop : prévoir 16 Go de RAM pour les étapes 5 à 7.
