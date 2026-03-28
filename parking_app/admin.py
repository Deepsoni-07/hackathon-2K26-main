from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, ParkingSpace, ParkingSlot, Reservation, Queue, Feedback, CarbonCredit, PredictionData, NoParkingZone


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Custom User admin with additional fields"""
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Additional Info', {
            'fields': ('role', 'phone', 'vehicle_number', 'vehicle_type', 'is_ev', 'is_bs6', 'carbon_credits')
        }),
    )
    list_display = ['username', 'email', 'role', 'is_ev', 'is_bs6', 'carbon_credits']
    list_filter = ['role', 'is_ev', 'is_bs6', 'is_staff']


@admin.register(ParkingSpace)
class ParkingSpaceAdmin(admin.ModelAdmin):
    list_display = ['name', 'space_type', 'total_slots', 'available_slots', 'price_per_hour', 'is_active']
    list_filter = ['space_type', 'has_ev_charging', 'is_active']
    search_fields = ['name', 'address']


@admin.register(ParkingSlot)
class ParkingSlotAdmin(admin.ModelAdmin):
    list_display = ['parking_space', 'slot_number', 'is_available', 'is_reserved']
    list_filter = ['is_available', 'is_reserved']


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ['user', 'parking_space', 'status', 'expected_arrival', 'total_price', 'payment_status']
    list_filter = ['status', 'payment_status', 'is_group_booking']
    search_fields = ['user__username', 'parking_space__name']
    date_hierarchy = 'reserved_at'


@admin.register(Queue)
class QueueAdmin(admin.ModelAdmin):
    list_display = ['user', 'parking_space', 'priority_score', 'joined_at', 'is_notified']
    list_filter = ['is_notified']
    ordering = ['-priority_score', 'joined_at']


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ['user', 'parking_space', 'feedback_type', 'rating', 'created_at', 'process_report_link']
    list_filter = ['feedback_type', 'rating', 'had_difficulty']
    search_fields = ['user__username', 'parking_space__name', 'comment']
    date_hierarchy = 'created_at'
    
    def process_report_link(self, obj):
        if obj.feedback_type == 'report':
            from django.utils.html import mark_safe
            return mark_safe(f'<a href="/parking/admin/process-report/{obj.id}/" class="button" style="background: #dc2626; color: white; padding: 5px 10px; border-radius: 4px; text-decoration: none;">Process Report</a>')
        return "-"
    process_report_link.short_description = 'Action'


@admin.register(CarbonCredit)
class CarbonCreditAdmin(admin.ModelAdmin):
    list_display = ['user', 'credit_type', 'amount', 'created_at']
    list_filter = ['credit_type']
    search_fields = ['user__username', 'description']
    date_hierarchy = 'created_at'


@admin.register(PredictionData)
class PredictionDataAdmin(admin.ModelAdmin):
    list_display = ['parking_space', 'timestamp', 'day_of_week', 'hour_of_day', 'occupancy_rate', 'nearby_event']
    list_filter = ['day_of_week', 'nearby_event']
    date_hierarchy = 'timestamp'


@admin.register(NoParkingZone)
class NoParkingZoneAdmin(admin.ModelAdmin):
    list_display = ['location_name', 'latitude', 'longitude', 'qr_code', 'created_at']
    list_filter = []
    search_fields = ['location_name']
    actions = ['generate_qr_codes']
    
    def generate_qr_codes(self, request, queryset):
        """Admin action to generate QR codes for selected zones"""
        count = 0
        for zone in queryset:
            zone.generate_qr_code()
            count += 1
        self.message_user(request, f'Generated QR codes for {count} no-parking zone(s).')
    generate_qr_codes.short_description = 'Generate QR Codes'

