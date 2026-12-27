# Building blocks — règles pour Claude

@.usine/CLAUDE.md

Dépôt public des building blocks réutilisables entre les applications de l'usine
(REQ-USINE-017), fabriqué par l'usine commune `nico8494/usine`, version **v1**. Tout ce que
l'usine doit savoir du dépôt est dans `specs/delivery.yaml`. Les règles de conception sont dans
`.usine/modeles/building-blocks/README.md`.

## Règles propres aux building blocks

- **Rien de propre à une application** : ni vocabulaire métier, ni règle, ni constante d'un
  domaine. Ce qui varie d'une application à l'autre (consigne, schéma de réponse, contrôles,
  configuration, trace) est un paramètre fourni par l'application appelante.
- **Aucun accès direct à la base ni aux secrets d'une application** : la configuration est
  passée en paramètre ; une trace ou un stockage passe par une fonction fournie.
- **Données fictives uniquement** dans les tests et les exemples : le dépôt est public.
- **Compatibilité** : `v1` suit `main` à CI verte et sert à toutes les applications ; un
  changement incompatible ne se merge pas dans `main`, il prépare une `v2`.
- Un sous-paquet par building block dans `src/building_blocks/`, un module par building block
  dans `specs/architecture.yaml` ; ses dépendances propres sont des extras de `pyproject.toml`.

## Invariants (jamais négociables)

@specs/referentiel/INVARIANTS.md

## Pile technique

Python 3.12, bibliothèque standard autant que possible ; tests pytest sans réseau (appels au
modèle simulés) ; lint ruff. Pas de base de données.
