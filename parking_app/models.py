from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from datetime import timedelta
import qrcode
from io import BytesIO
from django.core.files import File


class User(AbstractUser):
    """Custom User model with role-based access"""
    ROLE_CHOICES = [
        ('driver', 'Driver'),
        ('owner', 'Parking Owner'),
        ('security', 'Security Tracker'),
        ('admin', 'Admin'),
    ]
    
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='driver')
    phone = models.CharField(max_length=15, blank=True, null=True)


    
    # Deprecated fields (kept for backward compatibility, use Vehicle model instead)
    vehicle_number = models.CharField(max_length=20, blank=True, null=True)
    vehicle_type = models.CharField(max_length=50, blank=True, null=True)
    is_ev = models.BooleanField(default=False)
    is_bs6 = models.BooleanField(default=False)
    carbon_credits = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    
    # Documents
    driver_license = models.ImageField(upload_to='driver_licenses/', blank=True, null=True)
    rc_book = models.FileField(upload_to='rc_books/', blank=True, null=True)
    
    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class Vehicle(models.Model):
    """Vehicle details for a user"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='vehicles')
    vehicle_number = models.CharField(max_length=20)
    vehicle_type = models.CharField(max_length=50)
    rc_book = models.FileField(upload_to='rc_books/', blank=True, null=True)
    is_ev = models.BooleanField(default=False)
    is_bs6 = models.BooleanField(default=False)
    
    def __str__(self):
        return f"{self.vehicle_number} ({self.user.username})"


class ParkingSpace(models.Model):
    """Parking location with multiple slots"""
    SPACE_TYPE_CHOICES = [
        ('public', 'Public Parking'),
        ('private', 'Private/P2P Parking'),
        ('ev_station', 'EV Charging Station'),
    ]
    
    name = models.CharField(max_length=200)
    address = models.TextField()
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    space_type = models.CharField(max_length=20, choices=SPACE_TYPE_CHOICES, default='public')
    owner = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='owned_spaces')
    
    total_slots = models.IntegerField(default=0)
    available_slots = models.IntegerField(default=0)
    price_per_hour = models.DecimalField(max_digits=6, decimal_places=2)
    
    has_ev_charging = models.BooleanField(default=False)
    allows_two_wheeler = models.BooleanField(default=True)
    allows_four_wheeler = models.BooleanField(default=True)
    
    na_land_cert = models.FileField(upload_to='land_certs/', blank=True, null=True)
    
    # Layout Config
    num_floors = models.IntegerField(default=1)
    rows_per_floor = models.IntegerField(default=5)
    cols_per_floor = models.IntegerField(default=5)
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.name} - {self.available_slots}/{self.total_slots} available"
    
    class Meta:
        ordering = ['-created_at']


class ParkingSlot(models.Model):
    """Individual parking slot within a space"""
    VEHICLE_TYPE_CHOICES = [
        ('car', 'Car'),
        ('bike', 'Bike'),
    ]

    parking_space = models.ForeignKey(ParkingSpace, on_delete=models.CASCADE, related_name='slots')
    slot_number = models.CharField(max_length=10)
    
    # Layout position
    floor = models.IntegerField(default=0)
    vehicle_type = models.CharField(max_length=10, choices=VEHICLE_TYPE_CHOICES, default='car')
    row_index = models.IntegerField(default=0)
    col_index = models.IntegerField(default=0)
    
    is_available = models.BooleanField(default=True)
    is_reserved = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True) # False for walls/pillars in grid
    has_ev_charger = models.BooleanField(default=False)
    
    def __str__(self):
        floor_name = "Ground" if self.floor == 0 else f"Floor {self.floor}"
        ev_label = " [EV]" if self.has_ev_charger else ""
        return f"{self.parking_space.name} - {floor_name} [{self.row_index},{self.col_index}] ({self.get_vehicle_type_display()}){ev_label}"


class Reservation(models.Model):
    """Booking/Reservation for parking slots"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('active', 'Active'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('expired', 'Expired'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservations')
    vehicle = models.ForeignKey('Vehicle', on_delete=models.SET_NULL, null=True, blank=True, related_name='reservations')
    parking_space = models.ForeignKey(ParkingSpace, on_delete=models.CASCADE, related_name='reservations')
    parking_slot = models.ForeignKey(ParkingSlot, on_delete=models.SET_NULL, null=True, blank=True, related_name='reservations')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Entry/Exit Tracking
    qr_code = models.ImageField(upload_to='reservation_qrs/', blank=True, null=True)
    actual_entry = models.DateTimeField(null=True, blank=True)
    actual_exit = models.DateTimeField(null=True, blank=True)
    
    reserved_at = models.DateTimeField(auto_now_add=True)
    expected_arrival = models.DateTimeField()
    expected_departure = models.DateTimeField(null=True, blank=True)
    arrival_deadline = models.DateTimeField()
    
    total_price = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    payment_status = models.CharField(max_length=20, default='pending')
    
    is_group_booking = models.BooleanField(default=False)
    group_size = models.IntegerField(default=1)
    group_vehicle_types = models.TextField(blank=True, null=True, help_text="Comma-separated types for additional vehicles")
    
    # Overstay & Violation Tracking
    overstay_notified = models.BooleanField(default=False)
    violation_status = models.CharField(max_length=20, default='none')
    actual_exit_time = models.DateTimeField(null=True, blank=True)
    overstay_minutes = models.IntegerField(default=0)
    
    def __str__(self):
        return f"Reservation #{self.id} - {self.user.username}"
    
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        
        # Set 10-minute arrival deadline
        if not self.arrival_deadline and self.expected_arrival:
            self.arrival_deadline = self.expected_arrival + timedelta(minutes=10)
            
        super().save(*args, **kwargs)
        
        # Generate QR code after save (so we have an ID)
        if is_new and not self.qr_code:
            self.generate_qr_code()
            # Save again to store the image
            self.save(update_fields=['qr_code'])

    def generate_qr_code(self):
        """Generate unique QR code for reservation"""
        # Use full URL schema so phone cameras recognize it as a link
        # You might want to change 127.0.0.1:8000 to your actual machine IP for phone testing
        qr_data = f"http://127.0.0.1:8000/reservation/{self.id}/"
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        filename = f'reservation_{self.id}.png'
        
        self.qr_code.save(filename, File(buffer), save=False)
        buffer.close()
    
    class Meta:
        ordering = ['-reserved_at']


class Queue(models.Model):
    """Priority queue for full parking spaces"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='queue_entries')
    parking_space = models.ForeignKey(ParkingSpace, on_delete=models.CASCADE, related_name='queue')
    
    joined_at = models.DateTimeField(auto_now_add=True)
    priority_score = models.IntegerField(default=0)  # Higher for EV/BS6 vehicles
    is_notified = models.BooleanField(default=False)
    
    def __str__(self):
        return f"{self.user.username} in queue for {self.parking_space.name}"
    
    class Meta:
        ordering = ['-priority_score', 'joined_at']


class Feedback(models.Model):
    """User feedback and reports"""
    FEEDBACK_TYPE_CHOICES = [
        ('review', 'Review'),
        ('report', 'Report Issue'),
        ('suggestion', 'Suggestion'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='feedbacks')
    parking_space = models.ForeignKey(ParkingSpace, on_delete=models.CASCADE, related_name='feedbacks')
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True, related_name='feedbacks')
    
    feedback_type = models.CharField(max_length=20, choices=FEEDBACK_TYPE_CHOICES, default='review')
    rating = models.IntegerField(null=True, blank=True)  # 1-5 stars
    comment = models.TextField()
    
    ease_of_parking = models.IntegerField(null=True, blank=True)  # 1-5
    had_difficulty = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user.username} - {self.feedback_type} for {self.parking_space.name}"
    
    class Meta:
        ordering = ['-created_at']


class CarbonCredit(models.Model):
    """Track carbon credits for eco-friendly choices"""
    CREDIT_TYPE_CHOICES = [
        ('ev_parking', 'EV Vehicle Parking'),
        ('bs6_parking', 'BS-VI Vehicle Parking'),
        ('walk_distance', 'Parked Further and Walked'),
        ('bonus', 'Promotional Bonus'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='credit_transactions')
    credit_type = models.CharField(max_length=20, choices=CREDIT_TYPE_CHOICES)
    amount = models.DecimalField(max_digits=6, decimal_places=2)
    description = models.TextField(blank=True)
    
    reservation = models.ForeignKey(Reservation, on_delete=models.SET_NULL, null=True, blank=True, related_name='credits')
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user.username} - {self.amount} credits ({self.credit_type})"
    
    class Meta:
        ordering = ['-created_at']


class PredictionData(models.Model):
    """Store historical data for AI predictions"""
    parking_space = models.ForeignKey(ParkingSpace, on_delete=models.CASCADE, related_name='prediction_data')
    
    timestamp = models.DateTimeField(auto_now_add=True)
    day_of_week = models.IntegerField()  # 0=Monday, 6=Sunday
    hour_of_day = models.IntegerField()  # 0-23
    
    occupancy_rate = models.DecimalField(max_digits=5, decimal_places=2)  # Percentage
    nearby_event = models.BooleanField(default=False)
    event_description = models.CharField(max_length=200, blank=True)
    
    def __str__(self):
        return f"{self.parking_space.name} - {self.timestamp.strftime('%Y-%m-%d %H:%M')}"
    
    class Meta:
        ordering = ['-timestamp']


class NoParkingZone(models.Model):
    """No Parking zones with QR codes that redirect to nearby parking"""
    location_name = models.CharField(max_length=200)
    address = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    description = models.TextField(blank=True)
    
    # QR Code
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True)
    qr_code_data = models.CharField(max_length=500, blank=True)  # URL encoded data
    
    search_radius_km = models.DecimalField(max_digits=4, decimal_places=2, default=2.0)
    
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    
    def __str__(self):
        return f"No Parking Zone: {self.location_name}"
    
    def generate_qr_code(self):
        """Generate QR code for this no-parking zone"""
        # Create QR code data with location info
        qr_data = f"http://127.0.0.1:8000/scan-zone/{self.id}/?lat={self.latitude}&lng={self.longitude}"
        self.qr_code_data = qr_data
        
        # Generate QR code image
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Save to file
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        filename = f'no_parking_zone_{self.id}.png'
        self.qr_code.save(filename, File(buffer), save=False)
        buffer.close()
        
        self.save()
    
    class Meta:
        ordering = ['-created_at']


class ViolationRecord(models.Model):
    """Parking overstay violation record"""
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('resolved', 'Resolved'),
        ('cancelled', 'Cancelled'),
    ]
    
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='violations')
    violator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='violations')
    parking_slot = models.ForeignKey(ParkingSlot, on_delete=models.CASCADE, related_name='violations')
    
    violation_start_time = models.DateTimeField()
    violation_end_time = models.DateTimeField(null=True, blank=True)
    overstay_duration_minutes = models.IntegerField(default=0)
    
    penalty_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"Violation #{self.id} - {self.violator.username}"
    
    class Meta:
        ordering = ['-created_at']


class Compensation(models.Model):
    """Compensation record for users affected by violations"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('failed', 'Failed'),
    ]
    
    violation = models.ForeignKey(ViolationRecord, on_delete=models.CASCADE, related_name='compensations')
    affected_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='compensations_received')
    affected_reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='compensations')
    
    refund_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    compensation_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    total_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    processed_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def save(self, *args, **kwargs):
        # Auto-calculate total
        self.total_amount = self.refund_amount + self.compensation_amount
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"Compensation #{self.id} - {self.affected_user.username} - ₹{self.total_amount}"
    
    class Meta:
        ordering = ['-created_at']
