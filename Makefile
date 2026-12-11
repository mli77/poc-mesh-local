SHELL := /bin/bash
.DEFAULT_GOAL := help

include versions.env
export

CLUSTER := poc
CTX     := kind-$(CLUSTER)
K       := kubectl --context $(CTX)
H       := helm --kube-context $(CTX)
VENV    := .venv
APIGEN  := $(VENV)/bin/apigen

.PHONY: help prereqs up down cluster cilium gateway-api istio si build deploy \
        venv test validate gen apply expose demo check-dns status

help: ## Affiche cette aide
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

prereqs: ## Vérifie les outils installés sur le poste
	@for t in docker kind kubectl helm jq python3 curl; do \
	  command -v $$t >/dev/null && echo "OK  $$t" || echo "KO  $$t (manquant)"; done
	@docker info --format 'Docker : {{.NCPU}} CPU, {{.MemTotal}} octets de RAM' 2>/dev/null || echo "KO  Docker ne répond pas"

up: cluster cilium gateway-api istio si build deploy gen apply ## Monte tout l'environnement de l'étape 1
	@echo "Environnement prêt. Lancer 'make expose' dans un terminal, puis 'make demo' dans un autre."

down: ## Supprime le cluster et les conteneurs du SI
	-kind delete cluster --name $(CLUSTER)
	-docker compose --env-file versions.env -f infra/si/compose.yaml down

# --- Socle -------------------------------------------------------------------

cluster: ## Crée le cluster kind (sans CNI)
	kind get clusters | grep -qx $(CLUSTER) || kind create cluster --config infra/kind/cluster.yaml

cilium: ## Installe Cilium (CNI)
	helm repo add cilium https://helm.cilium.io/ --force-update >/dev/null
	$(H) upgrade --install cilium cilium/cilium --version $(CILIUM_VERSION) \
	  -n kube-system -f infra/cilium/values.yaml --wait --timeout 10m
	$(K) -n kube-system rollout status ds/cilium --timeout=300s
	$(K) wait --for=condition=Ready nodes --all --timeout=300s

gateway-api: ## Installe les CRD Gateway API (canal standard)
	$(K) apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/$(GATEWAY_API_VERSION)/standard-install.yaml

istio: ## Installe Istio (base, CNI, istiod), le mTLS strict et la passerelle edge
	helm repo add istio https://istio-release.storage.googleapis.com/charts --force-update >/dev/null
	$(H) upgrade --install istio-base istio/base --version $(ISTIO_VERSION) -n istio-system --create-namespace --wait
	$(H) upgrade --install istio-cni istio/cni --version $(ISTIO_VERSION) -n istio-system --wait
	$(H) upgrade --install istiod istio/istiod --version $(ISTIO_VERSION) -n istio-system \
	  -f infra/istio/istiod-values.yaml --wait
	$(K) apply -f infra/istio/mesh-mtls.yaml
	$(K) apply -f infra/gateway/edge.yaml
	$(K) -n gateway wait --for=condition=Programmed gateway/edge --timeout=180s

si: ## Démarre Keycloak (hors cluster, sur le réseau Docker kind)
	docker compose --env-file versions.env -f infra/si/compose.yaml up -d
	@echo -n "Attente de Keycloak "; \
	until curl -sf http://localhost:8080/realms/poc/.well-known/openid-configuration >/dev/null; do echo -n "."; sleep 3; done; echo " prêt."

# --- Workloads ---------------------------------------------------------------

build: ## Construit l'image orders et la charge dans kind
	docker build -t orders:dev services/orders
	kind load docker-image orders:dev --name $(CLUSTER)

deploy: ## Déploie le service orders (namespace avec injection du sidecar)
	$(K) apply -k k8s/orders
	$(K) -n orders rollout status deploy/orders --timeout=180s

# --- Exposition d'API (descripteur pivot -> ressources Istio) ------------------

$(APIGEN): tools/apigen/pyproject.toml
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -e "tools/apigen[dev]"
	@touch $(APIGEN)

venv: $(APIGEN) ## Crée l'environnement Python du générateur

test: $(APIGEN) ## Lance les tests et le lint du générateur
	$(VENV)/bin/ruff check tools/apigen services
	$(VENV)/bin/pytest -q tools/apigen

validate: $(APIGEN) ## Valide tous les descripteurs apis/*/api.yaml
	$(APIGEN) validate apis

gen: $(APIGEN) ## Génère les ressources Istio dans generated/
	$(APIGEN) generate apis --out generated

apply: ## Applique les ressources générées sur le cluster
	$(K) apply -R -f generated/

# --- Démo et diagnostic --------------------------------------------------------

expose: ## Expose la passerelle edge sur localhost:8000 (laisser tourner)
	$(K) -n gateway port-forward svc/edge-istio 8000:80

demo: ## Rejoue les 4 cas de la démo (401 / 403 / 200 / 403)
	./scripts/demo.sh

check-dns: ## Vérifie qu'un pod joint Keycloak par son nom
	$(K) run dns-check --rm -i --restart=Never --image=curlimages/curl -- \
	  curl -s -o /dev/null -w "Keycloak depuis un pod : HTTP %{http_code}\n" http://keycloak.si.local:8080/realms/poc

status: ## Résumé de l'état du cluster
	$(K) get nodes
	$(K) get pods -A -o wide | grep -v Completed
	$(K) get gateway,httproute,requestauthentication,authorizationpolicy -A
