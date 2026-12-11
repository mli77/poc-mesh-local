"""Cibles de génération. Chaque cible transforme un descripteur en ressources.

Étape 1 : istio. Prévu ensuite : flex (mode local), pour piloter les API
encore exposées par Flex depuis le même descripteur pendant la migration.
"""

from . import istio

TARGETS = {"istio": istio.generate}
