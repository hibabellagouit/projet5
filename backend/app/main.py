from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    require_manager,
)
from .database import Base, engine, get_db, wait_for_db
from .models import Reservation, ReservationStatus, Room, User
from .schemas import (
    AvailabilityOut,
    LoginRequest,
    MessageOut,
    ReservationCreate,
    ReservationOut,
    ReservationStatusUpdate,
    RoomCreate,
    RoomOut,
    RoomUpdate,
    Token,
    UserOut,
)
from .seed import seed_database
from .services import (
    cancel_reservation,
    create_reservation,
    get_availability,
    reservation_to_out,
    update_reservation_status,
)

app = FastAPI(
    title="Réservation de salles API",
    description=(
        "API REST pour la réservation de salles par créneaux d'1h. "
        "Rôles : étudiant (réserver/annuler) et responsable (gérer salles, valider/refuser)."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    wait_for_db()
    Base.metadata.create_all(bind=engine)
    db = next(get_db())
    try:
        seed_database(db)
    finally:
        db.close()


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=Token, tags=["Auth"])
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(db, body.email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    token = create_access_token({"sub": user.email})
    return Token(access_token=token)


@app.get("/api/auth/me", response_model=UserOut, tags=["Auth"])
def me(current: User = Depends(get_current_user)):
    return current


@app.get("/api/rooms", response_model=List[RoomOut], tags=["Salles"])
def list_rooms(
    active_only: bool = True,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(Room)
    if active_only:
        q = q.filter(Room.active.is_(True))
    return q.order_by(Room.name).all()


@app.post("/api/rooms", response_model=RoomOut, tags=["Salles"])
def create_room(
    body: RoomCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    room = Room(name=body.name, capacity=body.capacity)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@app.patch("/api/rooms/{room_id}", response_model=RoomOut, tags=["Salles"])
def update_room(
    room_id: int,
    body: RoomUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Salle introuvable")
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(room, key, value)
    db.commit()
    db.refresh(room)
    return room


@app.delete("/api/rooms/{room_id}", response_model=MessageOut, tags=["Salles"])
def delete_room(
    room_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Salle introuvable")
    room.active = False
    db.commit()
    return MessageOut(message="Salle désactivée")


@app.get(
    "/api/rooms/{room_id}/availability",
    response_model=AvailabilityOut,
    tags=["Disponibilités"],
)
def room_availability(
    room_id: int,
    day: date = Query(..., description="Date au format YYYY-MM-DD"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Salle introuvable")
    slots = get_availability(db, room, day)
    return AvailabilityOut(
        room_id=room.id,
        room_name=room.name,
        date=day.isoformat(),
        slots=slots,
    )


@app.get("/api/reservations/mine", response_model=List[ReservationOut], tags=["Réservations"])
def my_reservations(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    rows = (
        db.query(Reservation)
        .filter(Reservation.user_id == current.id)
        .order_by(Reservation.start_time.desc())
        .all()
    )
    return [reservation_to_out(r) for r in rows]


@app.post("/api/reservations", response_model=ReservationOut, tags=["Réservations"])
def reserve(
    body: ReservationCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    res = create_reservation(db, current, body.room_id, body.start_time)
    return reservation_to_out(res)


@app.delete(
    "/api/reservations/{reservation_id}",
    response_model=ReservationOut,
    tags=["Réservations"],
)
def cancel(
    reservation_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    res = cancel_reservation(db, current, reservation_id)
    return reservation_to_out(res)


@app.get("/api/planning", response_model=List[ReservationOut], tags=["Planning"])
def global_planning(
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    status_filter: Optional[ReservationStatus] = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    q = db.query(Reservation).order_by(Reservation.start_time)
    if from_date:
        q = q.filter(Reservation.start_time >= datetime.combine(from_date, datetime.min.time()))
    if to_date:
        q = q.filter(
            Reservation.start_time
            < datetime.combine(to_date, datetime.min.time()) + timedelta(days=1)
        )
    if status_filter:
        q = q.filter(Reservation.status == status_filter)
    return [reservation_to_out(r) for r in q.all()]


@app.patch(
    "/api/reservations/{reservation_id}/status",
    response_model=ReservationOut,
    tags=["Réservations"],
)
def set_status(
    reservation_id: int,
    body: ReservationStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_manager),
):
    res = update_reservation_status(db, reservation_id, body.status)
    return reservation_to_out(res)
