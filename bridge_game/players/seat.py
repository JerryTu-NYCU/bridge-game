from enum import Enum


class Seat(Enum):
    NORTH = "North"
    EAST = "East"
    SOUTH = "South"
    WEST = "West"


SEAT_ORDER = (Seat.NORTH, Seat.EAST, Seat.SOUTH, Seat.WEST)


def seat_from_value(value):
    if isinstance(value, Seat):
        return value
    for seat in SEAT_ORDER:
        if str(value).lower() == seat.value.lower():
            return seat
    return None
