from django.core.management.base import BaseCommand
from django.utils import timezone
from parking_app.models import Reservation, Queue, ParkingSpace
from datetime import timedelta

class Command(BaseCommand):
    help = 'Expire overdue reservations and notify queue members'

    def handle(self, *args, **kwargs):
        now = timezone.now()
        
        # 1. Find overdue reservations
        # Expected arrival + 10 mins (arrival_deadline) < now
        # Status is 'confirmed' (or 'pending' if unpaid too long?)
        # Actual entry is None
        
        overdue_reservations = Reservation.objects.filter(
            status='confirmed',
            arrival_deadline__lt=now,
            actual_entry__isnull=True
        )
        
        count = overdue_reservations.count()
        self.stdout.write(f"Found {count} overdue reservations.")
        
        for res in overdue_reservations:
            self.stdout.write(f"Expiring reservation #{res.id} for user {res.user.username}")
            
            # Expire
            res.status = 'expired'
            res.save()
            
            # Free slot
            if res.parking_slot:
                res.parking_slot.is_reserved = False
                res.parking_slot.is_available = True
                res.parking_slot.save()
            
            # Increment available slots
            space = res.parking_space
            space.available_slots += res.group_size
            space.save()
            
            # 2. Check Queue
            # Get top priority user from queue
            queue_entries = Queue.objects.filter(parking_space=space, is_notified=False).order_by('-priority_score', 'joined_at')
            
            if queue_entries.exists():
                top_entry = queue_entries.first()
                user = top_entry.user
                
                self.stdout.write(f"  -> Slot found! Prioritizing queue member: {user.username} (Priority: {top_entry.priority_score})")
                
                # Notify user (Logic: set flag, maybe mock email)
                top_entry.is_notified = True
                top_entry.save()
                
                # In a real app, sending an email/SMS would happen here
                # send_notification(user, "A spot has opened up! Book in the next 10 mins.")

        self.stdout.write(self.style.SUCCESS('Successfully processed expirations'))
