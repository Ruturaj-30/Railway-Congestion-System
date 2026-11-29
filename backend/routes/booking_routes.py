"""
booking_routes.py
-----------------
Bookings Management for the rail operator.
Every endpoint here needs the operator API key (X-API-Key header), because
only station staff may see or change passenger bookings.

  GET  /bookings/trains           trains that can be booked, with seats left
  GET  /bookings                  all passenger bookings (search + filters + summary)
  POST /bookings                  create a booking for a passenger (counter / phone booking)
  GET  /bookings/{ref}            one booking
  PUT  /bookings/{ref}            change passenger details, seats or class
  POST /bookings/{ref}/cancel     cancel a booking
  POST /bookings/{ref}/email      email the e-ticket to the passenger
  GET  /bookings/{ref}/ticket     the e-ticket as a printable page
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse

from backend.schemas import BookingCreate, BookingUpdate
from backend.security import require_api_key
from backend.services import bookings
from backend.services.tickets import send_ticket_email, ticket_html

router = APIRouter(prefix="/bookings", tags=["Bookings"], dependencies=[Depends(require_api_key)])


def load_booking(booking_ref):
    booking = bookings.get_booking(booking_ref)
    if booking is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Booking not found")
    return booking


@router.get("/trains")
def bookable_trains(service_date: Optional[date] = Query(None, description="e.g. 2026-11-02")):
    """Passenger trains with seats left and fares."""
    return {"trains": bookings.bookable_trains(service_date)}


@router.get("")
def list_bookings(service_date: Optional[date] = None,
                  status_filter: Optional[str] = Query(None, alias="status", pattern="^(CONFIRMED|CANCELLED)$"),
                  search: Optional[str] = Query(None, max_length=100)):
    """All passenger bookings with search, filters and a summary."""
    return bookings.list_bookings(service_date, status_filter, search)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_booking(request: BookingCreate):
    """Book seats for a passenger. Seats are checked so a train cannot be overbooked."""
    try:
        booking = bookings.create_booking(request.model_dump())
    except bookings.BookingError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error))
    sent, message = send_ticket_email(booking)
    if sent:
        bookings.mark_email_sent(booking["booking_ref"])
    return {"booking": bookings.get_booking(booking["booking_ref"]), "email_sent": sent, "email_message": message}


@router.get("/{booking_ref}")
def get_booking(booking_ref: str):
    return load_booking(booking_ref)


@router.put("/{booking_ref}")
def update_booking(booking_ref: str, request: BookingUpdate):
    booking = load_booking(booking_ref)
    try:
        return bookings.update_booking(booking["booking_ref"], request.model_dump())
    except bookings.BookingError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error))


@router.post("/{booking_ref}/cancel")
def cancel_booking(booking_ref: str):
    booking = load_booking(booking_ref)
    try:
        return bookings.cancel_booking(booking["booking_ref"])
    except bookings.BookingError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error))


@router.post("/{booking_ref}/email")
def email_ticket(booking_ref: str):
    booking = load_booking(booking_ref)
    sent, message = send_ticket_email(booking)
    if sent:
        bookings.mark_email_sent(booking["booking_ref"])
    return {"email_sent": sent, "message": message}


@router.get("/{booking_ref}/ticket", response_class=HTMLResponse)
def ticket(booking_ref: str):
    """The e-ticket as a printable web page."""
    return ticket_html(load_booking(booking_ref))
