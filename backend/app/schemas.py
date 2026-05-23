from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field

from .models import ReservationStatus, UserRole


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole

    class Config:
        from_attributes = True


class RoomCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    capacity: int = Field(10, ge=1, le=500)


class RoomUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    capacity: Optional[int] = Field(None, ge=1, le=500)
    active: Optional[bool] = None


class RoomOut(BaseModel):
    id: int
    name: str
    capacity: int
    active: bool

    class Config:
        from_attributes = True


class SlotOut(BaseModel):
    start_time: datetime
    end_time: datetime
    available: bool
    reservation_id: Optional[int] = None
    status: Optional[ReservationStatus] = None


class AvailabilityOut(BaseModel):
    room_id: int
    room_name: str
    date: str
    slots: List[SlotOut]


class ReservationCreate(BaseModel):
    room_id: int
    start_time: datetime


class ReservationStatusUpdate(BaseModel):
    status: ReservationStatus = Field(
        ...,
        description="confirmed ou refused pour le responsable",
    )


class ReservationOut(BaseModel):
    id: int
    room_id: int
    room_name: str
    user_id: int
    user_name: str
    user_email: str
    start_time: datetime
    end_time: datetime
    status: ReservationStatus
    created_at: datetime

    class Config:
        from_attributes = True


class MessageOut(BaseModel):
    message: str
