# POC : APIM est-ouest sur service mesh (Istio + Envoy)

Ce POC montre qu'on peut **normaliser l'exposition des webAPI** aujourd'hui portées
par MuleSoft Flex et Apigee avec une pile open source :

- un **descripteur pivot** par API (`apis/<api>/api.yaml`), indépendant de toute passerelle ;
- un **générateur** (`apigen`) lancé en CI/CD, qui produit la configuration cible ;
- des **policies appliquées par les sidecars Envoy** d'Istio, donc sur le trafic nord-sud
  comme est-ouest (la « passerelle répartie »).

Cible de production : AKS avec **Cilium et Istio installés par nos soins (self-managed)**.
En local, tout tourne dans Docker sur le Mac (kind pour Kubernetes).

## Étape 1 : squelette de bout en bout

| Composant | Rôle | Où |
|---|---|---|
| kind (3 nœuds) | simule le cluster AKS | `infra/kind/` |
| Cilium | CNI, policies L3/L4, Hubble | `infra/cilium/` |
| Istio (base, CNI, istiod) | mesh en mode sidecar, mTLS STRICT | `infra/istio/` |
| Gateway `edge` | passerelle d'entrée (Envoy via Gateway API) | `infra/gateway/` |
| Keycloak | IdP OAuth2, hors cluster (« SI ») | `infra/si/` |
| `orders` (FastAPI) | workload Python sans logique de sécurité | `services/orders/`, `k8s/orders/` |
| `apigen` | descripteur pivot → ressources Istio | `tools/apigen/` |

Résultat attendu de `make demo` :

| Appelant | Réponse | Pourquoi |
|---|---|---|
| sans token | 403 | aucune identité : la policy ALLOW ne s'applique pas |
| token falsifié | 401 | signature rejetée par `RequestAuthentication` |
| `partner-client` | 403 | token valide, mais client absent de `allowedClients` |
| `orders-client` | 200 | token valide et client autorisé |

## Prérequis (Mac Apple Silicon)

```bash
brew install kind kubectl helm jq
```

- **Docker Desktop** (ou OrbStack) : allouer au moins **8 CPU et 12 Go de RAM**,
  16 Go conseillés pour les étapes suivantes.
- **Python 3.11+** (`python3 --version`).
- Optionnel, pour la console d'admin Keycloak dans le navigateur : ajouter à `/etc/hosts`
  ```
  127.0.0.1 keycloak.si.local api.si.local
  ```

Vérification : `make prereqs`.

## Démarrage

```bash
make up        # cluster, Cilium, Istio, Keycloak, orders, génération et application des policies
make expose    # dans un 2e terminal : passerelle sur http://localhost:8000
make demo      # dans un 3e terminal : rejoue les 4 cas
```

Dans VS Code, `demo/orders.http` rejoue les mêmes appels avec l'extension REST Client.

Pour tout supprimer : `make down`. `make help` liste toutes les commandes.

## Modifier l'exposition d'une API

1. Éditer `apis/orders/api.yaml`. VS Code valide et complète le fichier grâce au schéma JSON.
2. `make gen apply`.
3. `make demo`.

Exemple : retirer `allowedClients` → `partner-client` obtient 200.

## Organisation du dépôt

```
apis/                 descripteurs pivots (un dossier par webAPI) + OpenAPI
tools/apigen/         générateur Python (schéma, CLI, cibles, tests)
services/             code des workloads Python
k8s/                  manifestes de déploiement des workloads
infra/                configuration du socle (kind, Cilium, Istio, Gateway, Keycloak)
scripts/, demo/       démo en ligne de commande et dans VS Code
docs/adr/             décisions d'architecture
.github/workflows/    CI : lint, tests, validation des descripteurs, génération
```

`generated/` n'est pas versionné : il est produit par `make gen` en local et publié
comme artefact par la CI.

## Feuille de route

1. **Squelette de bout en bout** (ce dépôt)
2. Policies `rate-limit` et `client-contract` (choix Kuadrant ou OPA)
3. Est-ouest : 2e service, règles service à service par identité SPIFFE
4. Intégration d'un conteneur « VM » (east-west gateway, cloud-provider-kind)
5. OPA Control Plane + MinIO, OpenTelemetry Collector
6. Portage d'une policy Flex (PDK) en `WasmPlugin`
7. Cible `flex` dans apigen, puis Backstage

## Dépannage

- **Pods en `Pending`, nœuds `NotReady`** : Cilium n'est pas prêt (`kubectl -n kube-system get pods -l k8s-app=cilium`).
- **401 sur tous les appels** : l'`iss` du token ne correspond pas. Vérifier que Keycloak
  tourne avec `KC_HOSTNAME=http://keycloak.si.local:8080` et lancer `make check-dns`.
- **Mémoire** : `docker stats` ; augmenter la RAM de Docker Desktop si des pods sont évincés.
