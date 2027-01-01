# Architecture de Building blocks

Fichier généré par `scripts/gen_architecture.py` depuis `specs/architecture.yaml`.
Ne pas l'éditer à la main.

```mermaid
flowchart LR
  lecture_ia["Lecture de documents par IA<br/>5/5 exigences validées"]
  redressement_photo["Redressement d'une photo<br/>8/8 exigences validées"]
  style lecture_ia fill:#dcfce7,stroke:#16a34a
  style redressement_photo fill:#dcfce7,stroke:#16a34a
```

| Module | Statut | Zone sensible | Fiche |
|---|---|---|---|
| Lecture de documents par IA | actif | — | [module.md](../specs/lecture_ia/module.md) |
| Redressement d'une photo | actif | — | [module.md](../specs/redressement_photo/module.md) |
