# ADR 0002 : Istio et Cilium installés par nos soins sur AKS

- Statut : accepté
- Date : 2026-12-11

## Contexte

L'add-on Istio managé d'AKS bloque notamment les ressources `WorkloadEntry`,
`WorkloadGroup` et `WasmPlugin`. Or le POC repose sur l'intégration de VM au mesh
et sur des policies Wasm (portage des policies Flex).

## Décision

Sur AKS : Cilium installé en BYO CNI et Istio installé par Helm, en mode sidecar.
Le POC local reproduit ce choix (kind sans CNI, mêmes charts Helm, mêmes valeurs).

## Conséquences

- Accès à toute l'API Istio (VM, Wasm, Telemetry, Gateway API).
- Support, sécurité et montées de version d'Istio et de Cilium sont à notre charge.
- Les versions sont épinglées dans `versions.env` et doivent suivre celles de la cible AKS.
- Réglages de cohabitation Cilium/Istio : `cni.exclusive=false`,
  `socketLB.hostNamespaceOnly=true`, policies L7 côté Istio uniquement.
