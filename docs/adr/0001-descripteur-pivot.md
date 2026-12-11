# ADR 0001 : un descripteur pivot par webAPI

- Statut : accepté (POC)
- Date : 2026-12-11

## Contexte

Les webAPI sont exposées aujourd'hui par plusieurs passerelles (MuleSoft Flex, Apigee),
chacune avec son modèle de configuration et ses policies. On veut normaliser l'exposition
et la piloter depuis la CI/CD, API par API.

## Décision

Chaque webAPI est décrite par un fichier `apis/<api>/api.yaml` de type `ApiExposure` :
exposition (passerelle, hôtes, chemin), backend, et policies nommées et paramétrées.
Le format est défini par un schéma JSON (`tools/apigen/src/apigen/schema/`).

Le descripteur ne contient aucun concept propre à une passerelle. Le générateur `apigen`
le traduit vers une cible (Istio d'abord ; Flex en mode local ensuite).

## Conséquences

- Une seule saisie par API, quelle que soit la passerelle qui l'expose pendant la migration.
- La gouvernance (règles communes à toutes les API) se vérifie en CI sur le descripteur.
- Chaque nouvelle policy demande : une entrée dans le schéma et un traducteur par cible.
- Une policy sans équivalent sur une cible doit faire échouer la génération, jamais être ignorée.
