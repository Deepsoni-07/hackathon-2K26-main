from django.core.management.base import BaseCommand
from parking_app.models import ParkingSpace, ParkingSlot
import math

class Command(BaseCommand):
    help = 'Migrate existing simple parking data to the new grid layout format'

    def handle(self, *args, **options):
        spaces = ParkingSpace.objects.all()
        self.stdout.write(f"Found {spaces.count()} parking spaces to migrate.")
        
        for space in spaces:
            # Set default structural dimensions if missing
            if space.num_floors == 1 and space.rows_per_floor == 5 and space.cols_per_floor == 5:
                # Calculate suitable grid for existing total_slots
                # Try to fit in G floor
                required = space.total_slots
                side = math.ceil(math.sqrt(required)) if required > 0 else 5
                space.rows_per_floor = max(5, side)
                space.cols_per_floor = max(5, side)
                space.save()
            
            # Update existing slots with coordinates and realistic types
            slots = space.slots.all().order_by('id')
            cols = space.cols_per_floor
            
            for i, slot in enumerate(slots):
                floor = i // (space.rows_per_floor * space.cols_per_floor)
                offset = i % (space.rows_per_floor * space.cols_per_floor)
                row = offset // cols
                col = offset % cols
                
                slot.floor = floor
                slot.row_index = row
                slot.col_index = col
                slot.is_active = True
                
                # Default to Car unless only Two-Wheelers are allowed
                if not space.allows_four_wheeler and space.allows_two_wheeler:
                    slot.vehicle_type = 'bike'
                else:
                    slot.vehicle_type = 'car'
                    
                slot.save()
                
            self.stdout.write(self.style.SUCCESS(f"Migrated {space.name} ({slots.count()} slots)"))

        self.stdout.write(self.style.SUCCESS("Data migration completed successfully."))
