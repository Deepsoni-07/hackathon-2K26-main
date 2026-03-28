from django.utils import timezone
from .models import ParkingSpace, Feedback
from math import radians, cos, sin, asin, sqrt

def send_expiry_warning(reservation):
    """
    Simulates sending a warning notification to the user 5 mins before expiry.
    """
    print(f"NOTIFICATION [EXPIRY]: Dear {reservation.user.username}, your parking at {reservation.parking_space.name} will expire in 5 minutes. Please exit or extend your stay (if available).")
    return True

def send_violation_alert(violation):
    """
    Simulates sending a violation alert to the user.
    """
    print(f"NOTIFICATION [VIOLATION]: Dear {violation.violator.username}, you have overstayed your reservation at {violation.parking_slot.parking_space.name}. A penalty of INR {violation.penalty_amount} has been applied.")
    return True

def send_compensation_notice(compensation):
    """
    Simulates sending a compensation notice to an affected user.
    """
    alternatives = get_alternative_parking(compensation.affected_reservation.parking_space)
    alt_text = "\n".join([f"- {s.name} ({s.available_slots} slots)" for s in alternatives[:3]])
    
    print(f"NOTIFICATION [COMPENSATION]: Dear {compensation.affected_user.username}, we apologize but your slot is currently blocked by an overstaying vehicle. We have processed a refund of INR {compensation.refund_amount} plus INR {compensation.compensation_amount} extra compensation. \n\nNearby alternatives:\n{alt_text}")
    return True

def get_alternative_parking(current_space, radius_km=1.0):
    """
    Finds nearby parking spaces within a radius that have available slots.
    """
    def haversine(lon1, lat1, lon2, lat2):
        lon1, lat1, lon2, lat2 = map(radians, [float(lon1), float(lat1), float(lon2), float(lat2)])
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))
        km = 6371 * c
        return km

    all_spaces = ParkingSpace.objects.filter(is_active=True, available_slots__gt=0).exclude(id=current_space.id)
    nearby_alternatives = []
    
    for space in all_spaces:
        distance = haversine(
            current_space.longitude, 
            current_space.latitude,
            space.longitude,
            space.latitude
        )
        if distance <= radius_km:
            space.distance = round(distance, 2)
            nearby_alternatives.append(space)
            
    return sorted(nearby_alternatives, key=lambda x: x.distance)
