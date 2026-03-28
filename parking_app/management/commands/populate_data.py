from django.core.management.base import BaseCommand
from parking_app.models import User, ParkingSpace, ParkingSlot, PredictionData
from django.utils import timezone
import random


class Command(BaseCommand):
    help = 'Populate database with sample parking data'

    def handle(self, *args, **kwargs):
        self.stdout.write('Creating sample data...')
        
        # Create admin user
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser(
                username='admin',
                email='admin@smartpark.com',
                password='admin123',
                role='admin'
            )
            self.stdout.write(self.style.SUCCESS('Created admin user'))
        
        # Create sample driver
        if not User.objects.filter(username='driver1').exists():
            User.objects.create_user(
                username='driver1',
                email='driver@example.com',
                password='driver123',
                role='driver',
                phone='9876543210',
                vehicle_number='MH01AB1234',
                vehicle_type='four_wheeler',
                is_ev=True
            )
            self.stdout.write(self.style.SUCCESS('Created sample driver'))
        
        # Create sample owner
        if not User.objects.filter(username='owner1').exists():
            owner = User.objects.create_user(
                username='owner1',
                email='owner@example.com',
                password='owner123',
                role='owner',
                phone='9876543211'
            )
            self.stdout.write(self.style.SUCCESS('Created sample owner'))
        else:
            owner = User.objects.get(username='owner1')
        
        # Sample parking locations in major Indian cities
        sample_spaces = [
            {
                'name': 'Phoenix Mall Parking',
                'address': 'Phoenix Marketcity, Kurla, Mumbai',
                'latitude': 19.0896,
                'longitude': 72.8914,
                'total_slots': 150,
                'price_per_hour': 50.00,
                'has_ev_charging': True,
                'space_type': 'public'
            },
            {
                'name': 'Connaught Place Parking',
                'address': 'Connaught Place, New Delhi',
                'latitude': 28.6315,
                'longitude': 77.2167,
                'total_slots': 80,
                'price_per_hour': 40.00,
                'has_ev_charging': False,
                'space_type': 'public'
            },
            {
                'name': 'MG Road Metro Parking',
                'address': 'MG Road, Bangalore',
                'latitude': 12.9716,
                'longitude': 77.5946,
                'total_slots': 100,
                'price_per_hour': 30.00,
                'has_ev_charging': True,
                'space_type': 'public'
            },
            {
                'name': 'Marine Drive Parking',
                'address': 'Marine Drive, Mumbai',
                'latitude': 18.9432,
                'longitude': 72.8236,
                'total_slots': 60,
                'price_per_hour': 60.00,
                'has_ev_charging': False,
                'space_type': 'public'
            },
            {
                'name': 'Cyber Hub Parking',
                'address': 'Cyber Hub, Gurgaon',
                'latitude': 28.4950,
                'longitude': 77.0890,
                'total_slots': 120,
                'price_per_hour': 45.00,
                'has_ev_charging': True,
                'space_type': 'public'
            },
            {
                'name': 'Private Garage - Bandra',
                'address': 'Bandra West, Mumbai',
                'latitude': 19.0596,
                'longitude': 72.8295,
                'total_slots': 5,
                'price_per_hour': 35.00,
                'has_ev_charging': False,
                'space_type': 'private',
                'owner': owner
            }
        ]
        
        for space_data in sample_spaces:
            if not ParkingSpace.objects.filter(name=space_data['name']).exists():
                owner_user = space_data.pop('owner', None)
                space = ParkingSpace.objects.create(
                    **space_data,
                    available_slots=space_data['total_slots'] - random.randint(0, space_data['total_slots'] // 2),
                    owner=owner_user
                )
                
                # Create individual slots
                for i in range(1, space_data['total_slots'] + 1):
                    ParkingSlot.objects.create(
                        parking_space=space,
                        slot_number=f"S{i}",
                        is_available=i <= space.available_slots
                    )
                
                # Create prediction data
                for day in range(7):
                    for hour in [9, 12, 15, 18, 21]:
                        occupancy = random.uniform(40, 95)
                        PredictionData.objects.create(
                            parking_space=space,
                            day_of_week=day,
                            hour_of_day=hour,
                            occupancy_rate=occupancy,
                            nearby_event=(occupancy > 80 and random.random() > 0.7),
                            event_description='Concert at nearby venue' if occupancy > 80 else ''
                        )
                
                self.stdout.write(self.style.SUCCESS(f'Created {space.name}'))
        
        self.stdout.write(self.style.SUCCESS('Sample data created successfully!'))
        self.stdout.write(self.style.WARNING('Login credentials:'))
        self.stdout.write('  Admin: admin / admin123')
        self.stdout.write('  Driver: driver1 / driver123')
        self.stdout.write('  Owner: owner1 / owner123')
