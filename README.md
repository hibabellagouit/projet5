# Plateforme de réservation de salles (Capstone)

Application basique de réservation de salles par **créneaux d'1 heure**, avec rôles **étudiant** et **responsable**.

## Démarrage rapide

```bash
docker compose config
docker compose up --build
```

| Service    | URL                          |
|-----------|------------------------------|
| Frontend  | http://localhost:3000        |
| API       | http://localhost:8000        |
| OpenAPI   | http://localhost:8000/docs   |
| Adminer   | http://localhost:8080        |

**Adminer** : système `PostgreSQL`, serveur `db`, utilisateur `reservation`, mot de passe `reservation`, base `reservation`.

### Comptes de démonstration

| Rôle         | Email                 | Mot de passe      |
|--------------|-----------------------|-------------------|
| Étudiant     | etudiant@demo.fr      | etudiant123       |
| Responsable  | responsable@demo.fr   | responsable123    |

## Règles métier

- **Pas de double réservation** : contrainte unique `(salle, créneau)` + vérification avant confirmation
- **Réservation max 7 jours** à l'avance
- **Annulation** possible jusqu'à **2 h** avant le début du créneau
- Créneaux de **8h à 20h** (heure pile)

## Rôles et fonctionnalités

### Étudiant
- Voir les disponibilités d'une salle pour une date
- Réserver un créneau libre (statut `pending`)
- Annuler ses réservations (`pending` ou `confirmed`)

### Responsable
- Ajouter / désactiver des salles
- Valider ou refuser les demandes en attente
- Consulter le planning global (filtres date optionnels)

## Notifications

Les événements (création, validation, refus, annulation) sont **simulés par des logs** dans la console du conteneur `backend` :

```bash
docker compose logs -f backend
```

Format : `[NOTIFICATION] event=... to=... subject=... | ...`

## API REST

Documentation interactive **OpenAPI** : http://localhost:8000/docs

Authentification : `POST /api/auth/login` → token JWT, header `Authorization: Bearer <token>`.

### Endpoints principaux

| Méthode | Route | Rôle | Description |
|---------|-------|------|-------------|
| POST | `/api/auth/login` | public | Connexion |
| GET | `/api/auth/me` | auth | Profil courant |
| GET | `/api/rooms` | auth | Liste des salles |
| POST | `/api/rooms` | manager | Créer une salle |
| PATCH | `/api/rooms/{id}` | manager | Modifier une salle |
| DELETE | `/api/rooms/{id}` | manager | Désactiver une salle |
| GET | `/api/rooms/{id}/availability?day=YYYY-MM-DD` | auth | Créneaux 1h |
| GET | `/api/reservations/mine` | student | Mes réservations |
| POST | `/api/reservations` | student | Demander une réservation |
| DELETE | `/api/reservations/{id}` | student | Annuler |
| GET | `/api/planning` | manager | Planning global |
| PATCH | `/api/reservations/{id}/status` | manager | `confirmed` / `refused` |

## Structure du projet

```
├── docker-compose.yml
├── README.md
├── backend/          # FastAPI + PostgreSQL
└── frontend/         # HTML/CSS/JS + nginx
```

## Arrêt

```bash
docker compose down
```

Pour supprimer les données : `docker compose down -v`
