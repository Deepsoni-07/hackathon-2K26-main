import random
from django.core.management.base import BaseCommand
from parking_app.models import ParkingSpace, ParkingSlot, User

class Command(BaseCommand):
    help = 'Generates 20 demo parking spaces in Ahmedabad (multilevel and single level)'

    def handle(self, *args, **options):
        # Ensure we have at least one owner user
        owner, created = User.objects.get_or_create(
            username='ahmedabad_owner',
            defaults={'is_staff': True, 'email': 'owner@example.com'}
        )
        if created:
            owner.set_password('admin123')
            owner.save()
            # Try to set role if the custom User model has it
            try:
                owner.role = 'owner'
                owner.save()
            except:
                pass

        locations = [
            ("Sabarmati Riverfront Parking", "Sabarmati Riverfront West, Ahmedabad", 23.0343, 72.5722, True),
            ("Kankaria Gate 3 Multilevel", "Kankaria Lake Road, Maninagar", 23.0063, 72.6012, True),
            ("CG Road Smart Parking", "Navrangpura Area, Ahmedabad", 23.0298, 72.5598, False),
            ("Manek Chowk Night Hub", "Old City, Khadia, Ahmedabad", 23.0253, 72.5855, False),
            ("Sindhu Bhavan Party Plot", "Sindhu Bhavan Marg, PRL Colony", 23.0416, 72.5085, False),
            ("Ahmedabad One Mall Plaza", "Vastrapur Lake, Ahmedabad", 23.0398, 72.5312, True),
            ("Science City Digital Lot", "Hepta, Science City Road", 23.0758, 72.5065, True),
            ("Law Garden Handicraft Zone", "Ellisbridge, Ahmedabad", 23.0273, 72.5607, False),
            ("Adalaj Heritage Parking", "Adalaj Stepwell, Ahmedabad", 23.1669, 72.5802, False),
            ("Satellite Business Center", "Satellite Area, Star Bazaar", 23.0286, 72.5273, True),
            ("Prahladnagar Corporate Hub", "Prahladnagar, SG Highway", 23.0125, 72.5034, True),
            ("Iskcon Crossroad Plaza", "Satellite, Ahmedabad", 23.0274, 72.5074, False),
            ("Bhadra Fort Heritage Link", "Bhadra, Ahmedabad", 23.0248, 72.5816, False),
            ("Gota Residential Express", "Gota, Near SG Highway", 23.1021, 72.5434, False),
            ("Nikol Corporate Park", "Nikol, East Ahmedabad", 23.0478, 72.6689, True),
            ("Vastral Metro Smart Hub", "Vastral, East Ahmedabad", 23.0034, 72.6589, True),
            ("Paldi Transit Tower", "Paldi, Ahmedabad", 23.0134, 72.5634, True),
            ("Shyamal Cross Plaza", "Shyamal, Satellite", 23.0189, 72.5289, False),
            ("Naranpura Residential Lot", "Naranpura, Ahmedabad", 23.0545, 72.5489, False),
            ("Usmanpura Riverfront Link", "Usmanpura, Ahmedabad", 23.0489, 72.5712, True),
        ]

        self.stdout.write(self.style.SUCCESS('Deleting old demo data...'))
        # Optional: Only delete ones owned by our demo user to avoid destroying user data
        ParkingSpace.objects.filter(owner=owner).delete()

        for name, address, lat, lng, is_multilevel in locations:
            num_floors = random.randint(3, 5) if is_multilevel else 1
            rows = random.randint(4, 6)
            cols = random.randint(5, 8)
            
            space = ParkingSpace.objects.create(
                name=name,
                address=address,
                latitude=lat,
                longitude=lng,
                owner=owner,
                num_floors=num_floors,
                rows_per_floor=rows,
                cols_per_floor=cols,
                price_per_hour=random.choice([20, 30, 40, 50, 60]),
                total_slots=num_floors * rows * cols,
                available_slots=num_floors * rows * cols,
                has_ev_charging=random.choice([True, False]),
                allows_two_wheeler=True,
                allows_four_wheeler=True,
                space_type='public'
            )

            # Generate slots
            slots_to_create = []
            for f in range(num_floors):
                for r in range(rows):
                    for c in range(cols):
                        # Randomize vehicle type (mostly cars, some bikes)
                        v_type = 'bike' if random.random() < 0.3 else 'car'
                        
                        # Randomize active status (90% active, 10% walls/pillars)
                        is_active = random.random() > 0.1
                        
                        # EV Chargers in 15% of car spots
                        has_ev = v_type == 'car' and random.random() < 0.15 and space.has_ev_charging
                        
                        slots_to_create.append(ParkingSlot(
                            parking_space=space,
                            slot_number=f"{f}-{r}-{c}",
                            floor=f,
                            row_index=r,
                            col_index=c,
                            vehicle_type=v_type,
                            is_active=is_active,
                            has_ev_charger=has_ev
                        ))
            
            ParkingSlot.objects.bulk_create(slots_to_create)
            self.stdout.write(f'Created: {name} ({num_floors} floors, {len(slots_to_create)} slots)')

        self.stdout.write(self.style.SUCCESS(f'Successfully created 20 parking spaces in Ahmedabad!'))
