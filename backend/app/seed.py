from sqlalchemy.orm import Session

from .auth import hash_password
from .models import Room, User, UserRole


def seed_database(db: Session) -> None:
    if db.query(User).first():
        return

    users = [
        User(
            email="etudiant@demo.fr",
            full_name="Alice Étudiant",
            hashed_password=hash_password("etudiant123"),
            role=UserRole.student,
        ),
        User(
            email="responsable@demo.fr",
            full_name="Bob Responsable",
            hashed_password=hash_password("responsable123"),
            role=UserRole.manager,
        ),
    ]
    rooms = [
        Room(name="Salle A101", capacity=20),
        Room(name="Salle B202", capacity=12),
        Room(name="Salle C303", capacity=8),
    ]
    db.add_all(users + rooms)
    db.commit()
