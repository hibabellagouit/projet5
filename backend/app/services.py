from datetime import date, datetime, time, timedelta
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .models import Reservation, ReservationStatus, Room, User
from .notifications import notify
from .schemas import ReservationOut, SlotOut

OPEN_HOUR = 8
CLOSE_HOUR = 20
MAX_ADVANCE_DAYS = 7
CANCEL_BEFORE_HOURS = 2


def slot_end(start: datetime) -> datetime:
    return start + timedelta(hours=1)


def validate_slot_start(start: datetime) -> None:
    now = datetime.utcnow()
    if start.minute != 0 or start.second != 0 or start.microsecond != 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Les créneaux doivent commencer à l'heure pile",
        )
    if start < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossible de réserver dans le passé",
        )
    if start > now + timedelta(days=MAX_ADVANCE_DAYS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Réservation max {MAX_ADVANCE_DAYS} jours à l'avance",
        )
    if not (OPEN_HOUR <= start.hour < CLOSE_HOUR):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Créneaux disponibles de {OPEN_HOUR}h à {CLOSE_HOUR}h",
        )


def active_reservation_at(db: Session, room_id: int, start: datetime) -> Optional[Reservation]:
    return (
        db.query(Reservation)
        .filter(
            Reservation.room_id == room_id,
            Reservation.start_time == start,
            Reservation.status.in_(
                [ReservationStatus.pending, ReservationStatus.confirmed]
            ),
        )
        .first()
    )


def build_slots_for_day(day: date) -> List[datetime]:
    slots = []
    for hour in range(OPEN_HOUR, CLOSE_HOUR):
        slots.append(datetime.combine(day, time(hour, 0)))
    return slots


def get_availability(db: Session, room: Room, day: date) -> List[SlotOut]:
    result = []
    for start in build_slots_for_day(day):
        end = slot_end(start)
        existing = active_reservation_at(db, room.id, start)
        result.append(
            SlotOut(
                start_time=start,
                end_time=end,
                available=existing is None,
                reservation_id=existing.id if existing else None,
                status=existing.status if existing else None,
            )
        )
    return result


def reservation_to_out(res: Reservation) -> ReservationOut:
    return ReservationOut(
        id=res.id,
        room_id=res.room_id,
        room_name=res.room.name,
        user_id=res.user_id,
        user_name=res.user.full_name,
        user_email=res.user.email,
        start_time=res.start_time,
        end_time=res.end_time,
        status=res.status,
        created_at=res.created_at,
    )


def create_reservation(
    db: Session, user: User, room_id: int, start_time: datetime
) -> Reservation:
    room = db.query(Room).filter(Room.id == room_id, Room.active.is_(True)).first()
    if not room:
        raise HTTPException(status_code=404, detail="Salle introuvable ou inactive")

    validate_slot_start(start_time)
    if active_reservation_at(db, room_id, start_time):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Créneau déjà réservé pour cette salle",
        )

    end_time = slot_end(start_time)
    reservation = Reservation(
        user_id=user.id,
        room_id=room_id,
        start_time=start_time,
        end_time=end_time,
        status=ReservationStatus.pending,
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)

    notify(
        "reservation_created",
        user.email,
        "Demande de réservation",
        f"Salle {room.name} le {start_time.isoformat()} — en attente de validation",
    )
    return reservation


def cancel_reservation(db: Session, user: User, reservation_id: int) -> Reservation:
    res = db.query(Reservation).filter(Reservation.id == reservation_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Réservation introuvable")
    if res.user_id != user.id:
        raise HTTPException(status_code=403, detail="Cette réservation ne vous appartient pas")
    if res.status == ReservationStatus.cancelled:
        raise HTTPException(status_code=400, detail="Déjà annulée")

    now = datetime.utcnow()
    if res.start_time - now < timedelta(hours=CANCEL_BEFORE_HOURS):
        raise HTTPException(
            status_code=400,
            detail=f"Annulation possible jusqu'à {CANCEL_BEFORE_HOURS}h avant le créneau",
        )

    res.status = ReservationStatus.cancelled
    db.commit()
    db.refresh(res)

    notify(
        "reservation_cancelled",
        user.email,
        "Annulation",
        f"Réservation #{res.id} annulée pour {res.room.name}",
    )
    return res


def update_reservation_status(
    db: Session, reservation_id: int, new_status: ReservationStatus
) -> Reservation:
    if new_status not in (ReservationStatus.confirmed, ReservationStatus.refused):
        raise HTTPException(
            status_code=400,
            detail="Le responsable peut seulement confirmer ou refuser",
        )

    res = db.query(Reservation).filter(Reservation.id == reservation_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Réservation introuvable")
    if res.status != ReservationStatus.pending:
        raise HTTPException(status_code=400, detail="Réservation déjà traitée")

    if new_status == ReservationStatus.confirmed:
        conflict = active_reservation_at(db, res.room_id, res.start_time)
        if conflict and conflict.id != res.id:
            raise HTTPException(
                status_code=409,
                detail="Conflit : un autre créneau actif existe déjà",
            )

    res.status = new_status
    db.commit()
    db.refresh(res)

    notify(
        f"reservation_{new_status.value}",
        res.user.email,
        f"Réservation {new_status.value}",
        f"Salle {res.room.name} le {res.start_time.isoformat()}",
    )
    return res
