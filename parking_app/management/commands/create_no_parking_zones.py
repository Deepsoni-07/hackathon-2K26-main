from django.core.management.base import BaseCommand
from parking_app.models import NoParkingZone


class Command(BaseCommand):
    help = 'Create sample no-parking zones with QR codes'

    def handle(self, *args, **kwargs):
        self.stdout.write('Creating sample no-parking zones...')
        
        # Sample no-parking zones in major cities
        zones = [
            {
                'name': 'Marine Drive No Parking',
                'address': 'Marine Drive, Mumbai (Near Gateway of India)',
                'latitude': 18.9220,
                'longitude': 72.8347,
                'search_radius_km': 1.5,
            },
            {
                'name': 'Connaught Place No Parking',
                'address': 'Inner Circle, Connaught Place, New Delhi',
                'latitude': 28.6328,
                'longitude': 77.2197,
                'search_radius_km': 2.0,
            },
            {
                'name': 'MG Road No Parking',
                'address': 'MG Road, Bangalore (Near Trinity Metro)',
                'latitude': 12.9750,
                'longitude': 77.6069,
                'search_radius_km': 1.5,
            },
        ]
        
        for zone_data in zones:
            zone, created = NoParkingZone.objects.get_or_create(
                name=zone_data['name'],
                defaults=zone_data
            )
            
            if created:
                # Generate QR code for the zone
                zone.generate_qr_code()
                self.stdout.write(self.style.SUCCESS(f'Created {zone.name} with QR code'))
            else:
                self.stdout.write(self.style.WARNING(f'{zone.name} already exists'))
        
        self.stdout.write(self.style.SUCCESS('Sample no-parking zones created successfully!'))
        self.stdout.write(self.style.WARNING('To view QR codes, go to admin panel: /admin/parking_app/noparkingzone/'))
