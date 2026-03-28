from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from parking_app.models import Reservation, ViolationRecord, Compensation, ParkingSpace
from parking_app.compensation_handler import (
    calculate_penalty, calculate_compensation, process_refund
)
from parking_app.notifications import (
    send_expiry_warning, send_violation_alert, send_compensation_notice
)
from decimal import Decimal


class Command(BaseCommand):
    help = 'Check parking reservations for expiry warnings and violations'

    def handle(self, *args, **options):
        now = timezone.now()
        
        # 1. Send 5-minute warnings
        self.send_expiry_warnings(now)
        
        # 2. Detect violations (10+ minutes overstay)
        self.detect_violations(now)
        
        # 3. Process compensations
        self.process_compensations()
        
        self.stdout.write(self.style.SUCCESS('Parking expiry check completed'))

    def send_expiry_warnings(self, now):
        """Send warnings 5 minutes before parking time ends"""
        warning_time = now + timedelta(minutes=5)
        
        # Find reservations ending in ~5 minutes that haven't been notified
        reservations = Reservation.objects.filter(
            status='active',
            expected_departure__lte=warning_time,
            expected_departure__gt=now,
            overstay_notified=False
        )
        
        for reservation in reservations:
            # Mark as notified
            reservation.overstay_notified = True
            reservation.violation_status = 'warning_sent'
            reservation.save()
            
            # Send notification to user
            send_expiry_warning(reservation)
            self.stdout.write(
                f'Warning sent to {reservation.user.username} for reservation #{reservation.id}'
            )

    def detect_violations(self, now):
        """Detect violations when users overstay by 10+ minutes"""
        violation_threshold = now - timedelta(minutes=10)
        
        # Find active reservations that ended 10+ minutes ago with no exit
        overstayed_reservations = Reservation.objects.filter(
            status='active',
            expected_departure__lte=violation_threshold,
            actual_exit_time__isnull=True,
            violation_status__in=['none', 'warning_sent']
        )
        
        for reservation in overstayed_reservations:
            # Calculate overstay duration
            overstay_duration = (now - reservation.expected_departure).total_seconds() / 60
            reservation.overstay_minutes = int(overstay_duration)
            reservation.violation_status = 'violation_active'
            reservation.save()
            
            # Create violation record
            violation = ViolationRecord.objects.create(
                reservation=reservation,
                violator=reservation.user,
                parking_slot=reservation.parking_slot,
                violation_start_time=reservation.expected_departure,
                overstay_duration_minutes=int(overstay_duration),
                penalty_amount=calculate_penalty(reservation, overstay_duration),
                status='active'
            )
            
            # Notify violator
            send_violation_alert(violation)
            
            # Find affected reservations (next bookings on same slot)
            self.handle_affected_reservations(violation, reservation)
            
            self.stdout.write(
                self.style.WARNING(
                    f'Violation detected for {reservation.user.username} - '
                    f'Overstay: {int(overstay_duration)} minutes'
                )
            )

    def handle_affected_reservations(self, violation, violating_reservation):
        """Find and compensate affected users"""
        # Find next reservations on the same slot starting within 30 minutes
        affected_time_window = violating_reservation.expected_departure + timedelta(minutes=30)
        
        affected_reservations = Reservation.objects.filter(
            parking_slot=violating_reservation.parking_slot,
            expected_arrival__gte=violating_reservation.expected_departure,
            expected_arrival__lte=affected_time_window,
            status__in=['pending', 'confirmed']
        ).order_by('expected_arrival')
        
        for affected_res in affected_reservations:
            refund, compensation = calculate_compensation(affected_res)
            
            comp = Compensation.objects.create(
                violation=violation,
                affected_user=affected_res.user,
                affected_reservation=affected_res,
                refund_amount=refund,
                compensation_amount=compensation,
                status='pending'
            )
            
            # Send compensation notice (with alternatives)
            send_compensation_notice(comp)
            
            self.stdout.write(
                f'Compensation created for {affected_res.user.username} - '
                f'INR {comp.total_amount}'
            )

    def process_compensations(self):
        """Process pending compensations using the handler"""
        pending_comps = Compensation.objects.filter(status='pending')
        
        for comp in pending_comps:
            if process_refund(comp):
                self.stdout.write(
                    f'Processed compensation for {comp.affected_user.username}'
                )
            else:
                self.stdout.write(
                    self.style.ERROR(f'Failed to process compensation #{comp.id}')
                )
