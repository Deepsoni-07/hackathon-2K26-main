from django.core.management.base import BaseCommand
from parking_app.models import Reservation

class Command(BaseCommand):
    help = 'Generates QR codes for reservations that do not have one'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Regenerate all QR codes')

    def handle(self, *args, **options):
        from django.db.models import Q
        
        if options['force']:
            reservations = Reservation.objects.all()
            self.stdout.write('Force mode: Checking all reservations...')
        else:
            reservations = Reservation.objects.filter(Q(qr_code__isnull=True) | Q(qr_code=''))
            
        count = reservations.count()
        
        if count == 0:
            self.stdout.write(self.style.SUCCESS('No reservations missing QR codes.'))
            return

        self.stdout.write(f'Processing {count} reservations...')
        
        success_count = 0
        for reservation in reservations:
            try:
                # If force is False, double check if file actually exists
                if not options['force'] and reservation.qr_code:
                    continue
                    
                self.stdout.write(f'Generating QR for Reservation #{reservation.id}...')
                reservation.generate_qr_code()
                reservation.save() 
                success_count += 1
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'Failed for Reservation #{reservation.id}: {str(e)}'))
                
        self.stdout.write(self.style.SUCCESS(f'Successfully generated {success_count} QR codes.'))
