from decimal import Decimal
from django.utils import timezone
from .models import ViolationRecord, Compensation, Reservation

def calculate_penalty(reservation, overstay_minutes):
    """
    Calculate penalty: 2x hourly rate per 15 minutes of overstay.
    Escalates if the user is a repeat offender.
    """
    hourly_rate = reservation.parking_space.price_per_hour
    # Round up to nearest 15 minutes
    penalty_blocks = int((overstay_minutes + 14) / 15)
    
    # Base penalty for 15-min block
    base_penalty_per_block = (hourly_rate * 2) / 4
    total_penalty = base_penalty_per_block * Decimal(penalty_blocks)
    
    # Escalate for repeat offenders
    violation_count = track_repeat_offender(reservation.user)
    if violation_count > 0:
        total_penalty = escalate_penalty(total_penalty, violation_count)
    
    return total_penalty

def calculate_compensation(affected_reservation):
    """
    Calculate compensation for an affected user:
    Full refund of their reservation + 50% extra as compensation.
    """
    refund = affected_reservation.total_price
    extra_compensation = refund * Decimal('0.5')
    return refund, extra_compensation

def track_repeat_offender(user):
    """
    Returns the number of previous 'resolved' or 'active' violations for a user.
    """
    return ViolationRecord.objects.filter(violator=user).exclude(status='cancelled').count()

def escalate_penalty(base_penalty, violation_count):
    """
    Escalates penalty by 50% for each previous violation.
    Example: 1st time = 100%, 2nd time = 150%, 3rd time = 200%, etc.
    """
    escalation_factor = Decimal('1.0') + (Decimal('0.5') * Decimal(violation_count))
    return base_penalty * escalation_factor

def process_refund(compensation):
    """
    Simulates refund processing by updating status and user's carbon credits/wallet.
    """
    if compensation.status == 'pending':
        # In a real system, this would call a payment gateway API
        compensation.status = 'processed'
        compensation.processed_at = timezone.now()
        compensation.save()
        
        # Update user's credits as a simulation of wallet balance
        user = compensation.affected_user
        user.carbon_credits += compensation.total_amount
        user.save()
        return True
    return False
