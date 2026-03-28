from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.db.models import Q
from datetime import timedelta, datetime
from decimal import Decimal
from .models import User, ParkingSpace, ParkingSlot, Reservation, Queue, Feedback, CarbonCredit, PredictionData, NoParkingZone
import json
import math


def index(request):
    """Landing page with search"""
    return render(request, 'index.html')


def search_parking(request):
    """Search for parking spaces with proximity sorting"""
    query = request.GET.get('q', '')
    lat = request.GET.get('lat')
    lng = request.GET.get('lng')
    
    spaces = ParkingSpace.objects.filter(is_active=True)
    
    if query:
        spaces = spaces.filter(
            Q(name__icontains=query) | Q(address__icontains=query)
        )
    
    # Filter by vehicle type if user is logged in
    if request.user.is_authenticated:
        # Check if custom attributes exist on the custom User model
        vehicle_type = getattr(request.user, 'vehicle_type', None)
        if vehicle_type:
            if 'two' in vehicle_type.lower():
                spaces = spaces.filter(allows_two_wheeler=True)
            elif 'four' in vehicle_type.lower():
                spaces = spaces.filter(allows_four_wheeler=True)
    
    # Proximity Sorting
    if lat and lng:
        try:
            from django.db.models import F, ExpressionWrapper, FloatField
            lat_d = Decimal(lat)
            lng_d = Decimal(lng)
            
            # Simple squared Euclidean distance for sorting
            spaces = spaces.annotate(
                distance=ExpressionWrapper(
                    (F('latitude') - lat_d)**2 + (F('longitude') - lng_d)**2,
                    output_field=FloatField()
                )
            ).order_by('distance')
            
            # Limit to 10 nearest if no specific search query
            if not query:
                spaces = spaces[:10]
        except (ValueError, TypeError):
            pass
    elif not query:
        # Fallback if no query and no location: show latest 10
        spaces = spaces.order_by('-created_at')[:10]
    
    return render(request, 'search_results.html', {
        'spaces': spaces, 
        'query': query,
        'user_lat': lat,
        'user_lng': lng
    })


def parking_detail(request, space_id):
    """Detailed view of a parking space"""
    space = get_object_or_404(ParkingSpace, id=space_id)
    
    # Get prediction data
    predictions = get_parking_predictions(space)
    
    # Get reviews
    reviews = Feedback.objects.filter(parking_space=space, feedback_type='review').order_by('-created_at')[:5]
    
    context = {
        'space': space,
        'predictions': predictions,
        'reviews': reviews,
    }
    return render(request, 'parking_detail.html', context)


@login_required
def book_parking(request, space_id):
    """Book a parking slot with interactive selection"""
    space = get_object_or_404(ParkingSpace, id=space_id)
    
    # Check for active violations
    from .models import ViolationRecord
    active_violation = ViolationRecord.objects.filter(violator=request.user, status='active').first()
    if active_violation:
        messages.warning(request, f"You have an active overstay violation (INR {active_violation.penalty_amount}). Please clear your dues on the dashboard before booking a new spot.")
        return redirect('dashboard')
    
    if request.method == 'POST':
        expected_arrival = request.POST.get('expected_arrival')
        expected_departure = request.POST.get('expected_departure')
        is_group = request.POST.get('is_group') == 'on'
        group_size = int(request.POST.get('group_size', 1))
        vehicle_id = request.POST.get('vehicle_id')
        selected_slot_ids = request.POST.getlist('selected_slots')
        
        # Check availability
        if space.available_slots < group_size:
            # Suggest alternatives
            from .notifications import get_alternative_parking
            alternatives = get_alternative_parking(space)
            
            # Add to queue
            priority_score = calculate_priority(request.user)
            Queue.objects.create(
                user=request.user,
                parking_space=space,
                priority_score=priority_score
            )
            return render(request, 'queue_added.html', {
                'space': space, 
                'alternatives': alternatives[:3]
            })
        
        # Create reservation
        arrival_time = datetime.fromisoformat(expected_arrival)
        departure_time = datetime.fromisoformat(expected_departure) if expected_departure else None
        
        # Calculate parking duration and price
        if departure_time:
            duration_hours = (departure_time - arrival_time).total_seconds() / 3600
            duration_hours = max(1, int(duration_hours) + (1 if duration_hours % 1 > 0 else 0))
            total_price = space.price_per_hour * duration_hours * group_size
        else:
            total_price = space.price_per_hour * group_size
        
        # Allocate slots (Manual Selection prioritized)
        slots = []
        if selected_slot_ids:
            slots = list(ParkingSlot.objects.filter(id__in=selected_slot_ids, is_available=True, is_reserved=False))
            
            # Type Validation (Phase 4)
            req_counts = {'car': 0, 'bike': 0}
            if request.POST.get('is_guest_primary'):
                req_counts[request.POST.get('guest_vehicle_type', 'car')] += 1
            elif vehicle_id:
                try:
                    v = Vehicle.objects.get(id=vehicle_id, user=request.user)
                    req_counts[v.vehicle_type.lower()] += 1
                except: req_counts['car'] += 1
            else: req_counts['car'] += 1
                
            if is_group:
                for i in range(2, group_size + 1):
                    if request.POST.get(f'use_my_vehicle_{i}'):
                        vid = request.POST.get(f'group_vehicle_id_{i}')
                        try:
                            v = Vehicle.objects.get(id=vid, user=request.user)
                            req_counts[v.vehicle_type.lower()] += 1
                        except: pass
                    else:
                        req_counts[request.POST.get(f'group_vehicle_type_{i}', 'car')] += 1
            
            # Check slot types
            sel_counts = {'car': 0, 'bike': 0}
            for s in slots: sel_counts[s.vehicle_type] += 1
            
            if sel_counts['car'] != req_counts['car'] or sel_counts['bike'] != req_counts['bike']:
                messages.error(request, f"Slot selection mismatch: You need {req_counts['car']} Car and {req_counts['bike']} Bike spots.")
                return redirect('book_parking', space_id=space.id)

            if len(slots) < group_size:
                messages.error(request, "Some selected slots are no longer available. Please try again.")
                return redirect('book_parking', space_id=space.id)
        else:
            # Automatic Allocation (fallback)
            if is_group:
                available_slots = ParkingSlot.objects.filter(
                    parking_space=space,
                    is_available=True,
                    is_reserved=False,
                    is_active=True
                )[:group_size]
                slots = list(available_slots)
            else:
                slot = ParkingSlot.objects.filter(
                    parking_space=space,
                    is_available=True,
                    is_reserved=False,
                    is_active=True
                ).first()
                if slot:
                    slots = [slot]
        
        if len(slots) >= group_size:
            from .models import Vehicle
            selected_vehicle = None
            if vehicle_id:
                try:
                    selected_vehicle = Vehicle.objects.get(id=vehicle_id, user=request.user)
                except Vehicle.DoesNotExist:
                    pass
            
            reservation = Reservation.objects.create(
                user=request.user,
                parking_space=space,
                expected_arrival=arrival_time,
                expected_departure=departure_time,
                status='pending',
                is_group_booking=is_group,
                group_size=group_size,
                total_price=total_price,
                vehicle=selected_vehicle if not request.POST.get('is_guest_primary') else None
            )
            
            # Save group/guest vehicle types
            group_types = []
            
            # Add Primary Guest Info if applicable
            if request.POST.get('is_guest_primary'):
                guest_type = request.POST.get('guest_vehicle_type', 'Four Wheeler')
                group_types.append(f"Vehicle 1: Guest {guest_type}")

            if is_group and group_size > 1:
                for i in range(2, group_size + 1):
                    v_id = request.POST.get(f'group_vehicle_id_{i}')
                    v_type_manual = request.POST.get(f'group_vehicle_type_{i}')
                    
                    if v_id:
                        try:
                            v_obj = Vehicle.objects.get(id=v_id, user=request.user)
                            group_types.append(f"Vehicle {i}: {v_obj.vehicle_number} ({v_obj.vehicle_type})")
                        except Vehicle.DoesNotExist:
                            if v_type_manual:
                                group_types.append(f"Vehicle {i}: {v_type_manual}")
                    elif v_type_manual:
                        group_types.append(f"Vehicle {i}: {v_type_manual}")
                
            if group_types:
                reservation.group_vehicle_types = ", ".join(group_types)
                reservation.save()
            
            # Mark slots as reserved
            for slot in slots:
                slot.is_reserved = True
                slot.save()
                if not reservation.parking_slot:
                    reservation.parking_slot = slot
                    reservation.save()
            
            space.available_slots -= group_size
            space.save()
            
            return redirect('payment_page', reservation_id=reservation.id)
            
    # Get user vehicles and floor layouts
    from .models import Vehicle
    user_vehicles = Vehicle.objects.filter(user=request.user)
    
    # Group slots by floor for interactive selection
    floors_data = []
    for f in range(space.num_floors):
        slots = space.slots.filter(floor=f, is_active=True).order_by('row_index', 'col_index')
        floors_data.append({
            'index': f,
            'name': "Ground Floor" if f == 0 else f"Floor {f}",
            'slots': slots
        })
        
    return render(request, 'book_parking.html', {
        'space': space, 
        'vehicles': user_vehicles,
        'floors': floors_data
    })


@login_required
def reservation_detail(request, reservation_id):
    """View reservation ticket details"""
    reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
    
    # If pending payment, redirect to payment page
    if reservation.status == 'pending':
        return redirect('payment_page', reservation_id=reservation.id)
    
    # Get suggestions
    suggestions = get_nearby_suggestions(reservation.parking_space, reservation.user)
        
    return render(request, 'reservation_ticket.html', {
        'reservation': reservation,
        'suggestions': suggestions
    })


@login_required
def mark_exit(request, reservation_id):
    """Mark parking exit time and resolve violations"""
    reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
    
    if request.method == 'POST':
        # Mark exit time
        reservation.actual_exit_time = timezone.now()
        
        # Resolve violation if exists
        if reservation.violation_status == 'violation_active':
            reservation.violation_status = 'resolved'
            
            # Update violation record
            from parking_app.models import ViolationRecord
            violation = ViolationRecord.objects.filter(
                reservation=reservation,
                status='active'
            ).first()
            
            if violation:
                violation.violation_end_time = timezone.now()
                violation.status = 'resolved'
                violation.save()
        
        # Mark reservation as completed
        reservation.status = 'completed'
        reservation.save()
        
        # Release slot
        if reservation.parking_slot:
            reservation.parking_slot.is_available = True
            reservation.parking_slot.is_reserved = False
            reservation.parking_slot.save()
        
        # Update space availability
        reservation.parking_space.available_slots += 1
        reservation.parking_space.save()
        
        messages.success(request, 'Thank you! Your exit has been marked.')
        return redirect('dashboard')
    
    return redirect('reservation_detail', reservation_id=reservation_id)


def get_nearby_suggestions(space, user=None):
    """Mock nearby places based on space location"""
    # In a real app, call Google Places API or OSM API
    # Here we mock it by adding small random offsets to space lat/long
    
    lat = float(space.latitude)
    lng = float(space.longitude)
    
    suggestions = []
    
    # 1. Add Petrol Pump or EV Station based on user vehicle
    if user:
        if user.is_ev:
            suggestions.append({
                'name': 'VoltCharge EV Station',
                'type': 'EV Charging',
                'rating': 4.7,
                'distance': '0.1 km',
                'lat': lat + 0.001,
                'lng': lng + 0.001,
                'icon': 'fa-charging-station'
            })
        else:
            suggestions.append({
                'name': 'City Fuel & Gas',
                'type': 'Petrol Pump',
                'rating': 4.3,
                'distance': '0.3 km',
                'lat': lat + 0.002,
                'lng': lng - 0.001,
                'icon': 'fa-gas-pump'
            })
    
    # Add other general suggestions
    suggestions.extend([
        {
            'name': 'The Coffee House',
            'type': 'Cafe',
            'rating': 4.5,
            'distance': '0.2 km',
            'lat': lat + 0.002,
            'lng': lng + 0.002,
            'icon': 'fa-coffee'
        },
        {
            'name': 'City Shopping Mall',
            'type': 'Shopping',
            'rating': 4.2,
            'distance': '0.5 km',
            'lat': lat - 0.003,
            'lng': lng + 0.001,
            'icon': 'fa-shopping-bag'
        },
        {
            'name': 'Golden Spoon Restaurant',
            'type': 'Restaurant',
            'rating': 4.8,
            'distance': '0.3 km',
            'lat': lat + 0.001,
            'lng': lng - 0.003,
            'icon': 'fa-utensils'
        }
    ])
    
    return suggestions


@login_required
def payment_page(request, reservation_id):
    """Render payment page for pending reservation"""
    reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
    
    if reservation.status != 'pending':
        return redirect('reservation_detail', reservation_id=reservation.id)
        
    return render(request, 'payment_page.html', {'reservation': reservation})


@login_required
def process_payment(request, reservation_id):
    """Process mock payment"""
    if request.method != 'POST':
        return redirect('payment_page', reservation_id=reservation_id)
        
    reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
    
    if reservation.status == 'pending':
        # Simulate successful payment
        import time
        time.sleep(1.5) # Simulate processing delay
        
        reservation.status = 'confirmed'
        reservation.payment_status = 'paid'
        reservation.save()
        
        # Award credits now that payment is confirmed
        award_carbon_credits(request.user, reservation)
        
    return redirect('reservation_detail', reservation_id=reservation.id)


def cancel_reservation(request, reservation_id):
    """Cancel a reservation"""
    # Check authentication manually to avoid redirect for AJAX
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'error': 'Authentication required'}, status=401)
    
    if request.method == 'POST':
        try:
            reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
            
            # Only allow cancellation of confirmed reservations
            if reservation.status != 'confirmed':
                return JsonResponse({'success': False, 'error': 'Only confirmed reservations can be cancelled'})
            
            # Update reservation status
            reservation.status = 'cancelled'
            reservation.save()
            
            # Free up the parking slots
            if reservation.parking_slot:
                reservation.parking_slot.is_reserved = False
                reservation.parking_slot.is_available = True
                reservation.parking_slot.save()
            
            # Update available slots count
            space = reservation.parking_space
            space.available_slots += reservation.group_size
            space.save()
            
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'})



@login_required
def dashboard(request):
    """User dashboard"""
    reservations = Reservation.objects.filter(user=request.user).order_by('-reserved_at')[:10]
    queue_entries = Queue.objects.filter(user=request.user)
    
    
    # For owners
    owned_spaces = None
    if request.user.role == 'owner':
        owned_spaces = ParkingSpace.objects.filter(owner=request.user)
        
    # Get user vehicles
    from .models import Vehicle
    vehicles = Vehicle.objects.filter(user=request.user)
    
    context = {
        'reservations': reservations,
        'queue_entries': queue_entries,
        'owned_spaces': owned_spaces,
        'vehicles': vehicles,
    }
    return render(request, 'dashboard.html', context)


@login_required
def add_vehicle(request):
    """Add a new vehicle"""
    if request.method == 'POST':
        vehicle_number = request.POST.get('vehicle_number')
        vehicle_type = request.POST.get('vehicle_type')
        rc_book = request.FILES.get('rc_book')
        is_ev = request.POST.get('is_ev') == 'on'
        is_bs6 = request.POST.get('is_bs6') == 'on'
        
        from .models import Vehicle
        Vehicle.objects.create(
            user=request.user,
            vehicle_number=vehicle_number,
            vehicle_type=vehicle_type,
            rc_book=rc_book,
            is_ev=is_ev,
            is_bs6=is_bs6
        )
        messages.success(request, 'Vehicle added successfully!')
        return redirect('dashboard')
        
    return render(request, 'add_vehicle.html')


@login_required
def submit_feedback(request, reservation_id):
    """Submit feedback after parking"""
    reservation = get_object_or_404(Reservation, id=reservation_id, user=request.user)
    
    if request.method == 'POST':
        rating = request.POST.get('rating')
        comment = request.POST.get('comment')
        ease_of_parking = request.POST.get('ease_of_parking')
        had_difficulty = request.POST.get('had_difficulty') == 'on'
        
        Feedback.objects.create(
            user=request.user,
            parking_space=reservation.parking_space,
            reservation=reservation,
            feedback_type='review',
            rating=int(rating),
            comment=comment,
            ease_of_parking=int(ease_of_parking),
            had_difficulty=had_difficulty
        )
        
        return redirect('dashboard')
    
    return render(request, 'submit_feedback.html', {'reservation': reservation})


@login_required
def add_parking_space(request):
    """P2P: Add a private parking space with multi-floor layout"""
    if request.method == 'POST':
        name = request.POST.get('name')
        address = request.POST.get('address')
        latitude = request.POST.get('latitude')
        longitude = request.POST.get('longitude')
        num_floors = int(request.POST.get('num_floors', 1))
        rows_per_floor = int(request.POST.get('rows_per_floor', 5))
        cols_per_floor = int(request.POST.get('cols_per_floor', 5))
        price_per_hour = request.POST.get('price_per_hour')
        has_ev_charging = request.POST.get('has_ev_charging') == 'on'
        na_land_cert = request.FILES.get('na_land_cert')
        
        total_initial_slots = num_floors * rows_per_floor * cols_per_floor
        
        space = ParkingSpace.objects.create(
            name=name,
            address=address,
            latitude=latitude,
            longitude=longitude,
            space_type='private',
            owner=request.user,
            total_slots=total_initial_slots,
            available_slots=total_initial_slots,
            price_per_hour=price_per_hour,
            has_ev_charging=has_ev_charging,
            na_land_cert=na_land_cert,
            num_floors=num_floors,
            rows_per_floor=rows_per_floor,
            cols_per_floor=cols_per_floor
        )
        
        # Create initial grid slots
        for f in range(num_floors):
            for r in range(rows_per_floor):
                for c in range(cols_per_floor):
                    ParkingSlot.objects.create(
                        parking_space=space,
                        slot_number=f"{chr(65+f)}{r+1}-{c+1}",
                        floor=f,
                        row_index=r,
                        col_index=c,
                        vehicle_type='car'
                    )
        
        # Redirect to layout editor for fine-tuning
        return redirect('edit_parking_layout', space_id=space.id)
    
    return render(request, 'add_parking_space.html')


# Utility functions

def calculate_priority(user):
    """Calculate queue priority score"""
    score = 0
    if user.is_ev:
        score += 20
    if user.is_bs6:
        score += 10
    return score


def award_carbon_credits(user, reservation):
    """Award carbon credits for eco-friendly choices"""
    if user.is_ev:
        CarbonCredit.objects.create(
            user=user,
            credit_type='ev_parking',
            amount=Decimal('10.00'),
            description='EV vehicle parking reward',
            reservation=reservation
        )
        user.carbon_credits += Decimal('10.00')
        user.save()
    elif user.is_bs6:
        CarbonCredit.objects.create(
            user=user,
            credit_type='bs6_parking',
            amount=Decimal('5.00'),
            description='BS-VI vehicle parking reward',
            reservation=reservation
        )
        user.carbon_credits += Decimal('5.00')
        user.save()


def get_parking_predictions(space):
    """Get AI predictions for parking availability"""
    now = timezone.now()
    current_hour = now.hour
    current_day = now.weekday()
    
    # Simple pattern-based prediction
    predictions = {
        'current_occupancy': ((space.total_slots - space.available_slots) / space.total_slots * 100) if space.total_slots > 0 else 0,
        'suggestion': '',
        'busy_times': []
    }
    
    # Check historical data
    historical = PredictionData.objects.filter(
        parking_space=space,
        day_of_week=current_day
    ).order_by('-timestamp')[:10]
    
    if historical.exists():
        avg_occupancy = sum([h.occupancy_rate for h in historical]) / len(historical)
        
        if avg_occupancy > 80:
            predictions['suggestion'] = 'This location is typically very busy. Consider arriving early or booking in advance.'
        elif avg_occupancy > 60:
            predictions['suggestion'] = 'Moderate traffic expected. Booking recommended.'
        else:
            predictions['suggestion'] = 'Good availability expected.'
    
    # Check for nearby events
    nearby_events = PredictionData.objects.filter(
        parking_space=space,
        nearby_event=True,
        timestamp__gte=now - timedelta(hours=24)
    )
    
    if nearby_events.exists():
        event = nearby_events.first()
        predictions['suggestion'] = f'High demand due to nearby event: {event.event_description}'
    
    return predictions


def user_register(request):
    """User registration"""
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        role = request.POST.get('role', 'driver')
        phone = request.POST.get('phone')
        vehicle_number = request.POST.get('vehicle_number')
        vehicle_type = request.POST.get('vehicle_type')
        is_ev = request.POST.get('is_ev') == 'on'
        is_bs6 = request.POST.get('is_bs6') == 'on'
        
        driver_license = request.FILES.get('driver_license')
        rc_book = request.FILES.get('rc_book')
        
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            role=role,
            phone=phone,
            vehicle_number=vehicle_number,
            vehicle_type=vehicle_type,
            is_ev=is_ev,
            is_bs6=is_bs6,
            driver_license=driver_license,
            rc_book=rc_book
        )
        
        # Create Primary Vehicle Record
        if role == 'driver' and vehicle_number:
            from .models import Vehicle
            Vehicle.objects.create(
                user=user,
                vehicle_number=vehicle_number,
                vehicle_type=vehicle_type,
                rc_book=rc_book,
                is_ev=is_ev,
                is_bs6=is_bs6
            )
            
            # Handle additional vehicles (dynamic fields)
            # We loop and check for vehicle_number_1, vehicle_number_2, etc.
            i = 1
            while True:
                v_num = request.POST.get(f'vehicle_number_{i}')
                if not v_num:
                    break
                    
                v_type = request.POST.get(f'vehicle_type_{i}')
                v_rc = request.FILES.get(f'rc_book_{i}')
                v_ev = request.POST.get(f'is_ev_{i}') == 'on'
                v_bs6 = request.POST.get(f'is_bs6_{i}') == 'on'
                
                Vehicle.objects.create(
                    user=user,
                    vehicle_number=v_num,
                    vehicle_type=v_type,
                    rc_book=v_rc,
                    is_ev=v_ev,
                    is_bs6=v_bs6
                )
                i += 1
        
        login(request, user)
        return redirect('dashboard')
    
    return render(request, 'register.html')


def user_login(request):
    """User login"""
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            if user.role == 'security':
                return redirect('security_dashboard')
            if user.is_staff or user.is_superuser:
                return redirect('admin_dashboard')
            return redirect('dashboard')
    
    return render(request, 'login.html')


def user_logout(request):
    """User logout"""
    logout(request)
    return redirect('index')


@login_required
def report_missing_parking(request, space_id):
    """Report a parking space as missing or invalid"""
    space = get_object_or_404(ParkingSpace, id=space_id)
    
    if request.method == 'POST':
        comment = request.POST.get('comment')
        
        Feedback.objects.create(
            user=request.user,
            parking_space=space,
            feedback_type='report',
            comment=comment
        )
        
        # Add success message (requires messages framework, using simple redirect for now)
        return redirect('dashboard')
        
    return render(request, 'report_missing_parking.html', {'space': space})


from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages

@staff_member_required
def process_report(request, feedback_id):
    """Admin view to process reports"""
    feedback = get_object_or_404(Feedback, id=feedback_id)
    
    if request.method == 'POST':
        action = request.POST.get('action')
        
        if action == 'deactivate':
            # Deactivate parking space
            space = feedback.parking_space
            space.is_active = False
            space.save()
            
            # Send notification to owner (mock)
            messages.success(request, f'Parking Space "{space.name}" has been deactivated.')
            
            # Mark feedback as resolved (optional, maybe delete or keep)
            # feedback.delete() 
            return redirect('admin_dashboard')
            
        elif action == 'dismiss':
            # Dismiss report (delete feedback)
            feedback.delete()
            messages.success(request, 'Report dismissed.')
            return redirect('admin_dashboard')
            
    return render(request, 'admin/process_report.html', {'feedback': feedback})


@staff_member_required
def admin_dashboard(request):
    """Custom Admin Dashboard"""
    # Get stats
    from django.utils import timezone
    today = timezone.now().date()
    
    stats = {
        'total_users': User.objects.count(),
        'total_spaces': ParkingSpace.objects.filter(is_active=True).count(),
        'pending_reports': Feedback.objects.filter(feedback_type='report').count(),
        'today_bookings': Reservation.objects.filter(reserved_at__date=today).count(),
    }
    
    # Get pending reports
    pending_reports = Feedback.objects.filter(feedback_type='report').order_by('-created_at')[:10]
    
    context = {
        'stats': stats,
        'pending_reports': pending_reports,
    }
    return render(request, 'admin_dashboard.html', context)


    return render(request, 'admin_dashboard.html', context)


@login_required
def security_dashboard(request):
    """Security guard dashboard for scanning"""
    # Check if user is security or admin/staff
    if request.user.role != 'security' and not request.user.is_staff:
        # For MVP simplicty, just redirect or show error.
        # Ideally, use distinct permission
        return redirect('dashboard')
        
    return render(request, 'security_scanner.html')


from django.views.decorators.csrf import csrf_exempt
import json

@csrf_exempt
@login_required
def process_security_scan(request):
    """Handle security component scan API"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            reservation_id = data.get('reservation_id')
            
            # Find reservation
            # Support finding by ID directly
            reservation = Reservation.objects.filter(id=reservation_id).first()
            
            if not reservation:
                return JsonResponse({'success': False, 'error': 'Reservation not found'})
            
            response_data = {
                'success': True,
                'reservation_id': reservation.id,
                'user': reservation.user.username,
                'vehicle': f"{reservation.user.vehicle_number or 'N/A'} ({reservation.user.vehicle_type or 'Unknown'})",
                'space': reservation.parking_space.name,
            }
            
            now = timezone.now()
            
            # Logic: Entry vs Exit
            if reservation.status == 'confirmed':
                # Check for early arrival (allow 15 mins grace period)
                grace_period = timedelta(minutes=15)
                if now < (reservation.expected_arrival - grace_period):
                    wait_time = (reservation.expected_arrival - grace_period) - now
                    minutes_wait = int(wait_time.total_seconds() / 60)
                    return JsonResponse({
                        'success': False, 
                        'error': f'Too early for entry. Please wait {minutes_wait} minutes.'
                    })

                # Entry
                reservation.status = 'active'
                reservation.actual_entry = now
                reservation.save()
                
                response_data['action'] = 'entry'
                response_data['message'] = 'Vehicle Checked In'
                
            elif reservation.status == 'active':
                # Exit
                reservation.status = 'completed'
                reservation.actual_exit = now
                reservation.save()
                
                # Make slot available again
                space = reservation.parking_space
                space.available_slots += reservation.group_size
                space.save()
                
                if reservation.parking_slot:
                    reservation.parking_slot.is_reserved = False
                    reservation.parking_slot.is_available = True
                    reservation.parking_slot.save()
                
                # Award credits on exit
                award_carbon_credits(reservation.user, reservation)
                
                response_data['action'] = 'exit'
                response_data['message'] = 'Vehicle Checked Out. Carbon credits awarded.'
                
            elif reservation.status == 'completed':
                return JsonResponse({'success': False, 'error': 'Reservation already completed'})
            elif reservation.status == 'cancelled':
                return JsonResponse({'success': False, 'error': 'Reservation was cancelled'})
            else:
                return JsonResponse({'success': False, 'error': f'Invalid status: {reservation.status}'})
            
            return JsonResponse(response_data)
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
            
    return JsonResponse({'success': False, 'error': 'Invalid method'})


def qr_scanner(request):
    """QR Code scanner page"""
    return render(request, 'qr_scanner.html')


@login_required
def scan_zone(request, zone_id):
    """Handle QR code scan from no-parking zone"""
    # Assuming active if it exists, or check description? No active field anymore.
    zone = get_object_or_404(NoParkingZone, id=zone_id)
    
    # Get latitude and longitude from zone
    lat = float(zone.latitude)
    lng = float(zone.longitude)
    
    # Find nearby parking spaces within radius (default 1km)
    nearby_spaces = find_nearby_parking(lat, lng, 1.0)
    
    context = {
        'zone': zone,
        'spaces': nearby_spaces, # mapped to 'spaces' to reuse search_results loop if needed, or update template
        'query': f"Near {zone.location_name}",
        'nearby_zone': zone
    }
    # Using search_results.html as it handles active/booking logic well
    return render(request, 'search_results.html', context)


def find_nearby_parking(lat, lng, radius_km):
    """Find parking spaces within radius using Haversine formula"""
    all_spaces = ParkingSpace.objects.filter(is_active=True, available_slots__gt=0)
    nearby = []
    
    for space in all_spaces:
        distance = calculate_distance(lat, lng, float(space.latitude), float(space.longitude))
        if distance <= radius_km:
            space.distance = round(distance, 2)
            nearby.append(space)
    
    # Sort by distance
    nearby.sort(key=lambda x: x.distance)
    return nearby


def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two coordinates using Haversine formula"""
    R = 6371  # Earth's radius in kilometers
    
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    
    a = math.sin(dlat/2) * math.sin(dlat/2) + math.cos(math.radians(lat1)) * \
        math.cos(math.radians(lat2)) * math.sin(dlon/2) * math.sin(dlon/2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    return R * c


@login_required
def admin_dashboard(request):
    """Custom admin dashboard"""
    if not request.user.is_staff:
        return redirect('dashboard')
        
    # Gather stats
    stats = {
        'total_users': User.objects.count(),
        'total_spaces': ParkingSpace.objects.filter(is_active=True).count(),
        'pending_reports': Feedback.objects.filter(feedback_type='report').count(),
        'today_bookings': Reservation.objects.filter(reserved_at__date=timezone.now().date()).count()
    }
    
    
    pending_reports = Feedback.objects.filter(feedback_type='report').order_by('-created_at')[:5]
    
    # Get all No Parking Zones/Ads
    from .models import NoParkingZone
    ad_zones = NoParkingZone.objects.all().order_by('-created_at')
    
    context = {
        'stats': stats,
        'pending_reports': pending_reports,
        'ad_zones': ad_zones,
    }
    return render(request, 'admin_dashboard.html', context)


@login_required
def create_ad_qr(request):
    """View to create a new No Parking Zone and generate QR code"""
    from django.contrib import messages
    if not request.user.is_staff:
        return redirect('dashboard')
        
    if request.method == 'POST':
        location_name = request.POST.get('location_name')
        latitude = request.POST.get('latitude')
        longitude = request.POST.get('longitude')
        description = request.POST.get('description')
        
        try:
            from .models import NoParkingZone
            zone = NoParkingZone.objects.create(
                location_name=location_name,
                latitude=latitude,
                longitude=longitude,
                description=description
            )
            zone.generate_qr_code()
            messages.success(request, f'QR Code generated for {location_name}!')
            return redirect('admin_dashboard')
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
            
    # Get all active parking spaces for map display
    import json
    from django.core.serializers.json import DjangoJSONEncoder
    
    spaces_data = list(ParkingSpace.objects.filter(is_active=True).values(
        'id', 'name', 'latitude', 'longitude'
    ))
    
    # Convert Decimals to float for JSON serialization
    for space in spaces_data:
        space['latitude'] = float(space['latitude'])
        space['longitude'] = float(space['longitude'])
        
    parking_spaces_json = json.dumps(spaces_data, cls=DjangoJSONEncoder)
    
    return render(request, 'create_ad_qr.html', {'parking_spaces': parking_spaces_json})


def scan_zone(request, zone_id):
    """Handle No Parking Zone QR scan and show nearby parking"""
    from .models import NoParkingZone
    from django.db.models import Q
    
    try:
        zone = NoParkingZone.objects.get(id=zone_id)
    except NoParkingZone.DoesNotExist:
        messages.error(request, 'Invalid QR code')
        return redirect('index')
    
    # Get all active parking spaces
    # For simplicity, we'll get all spaces and filter in Python
    # In production, you'd use PostGIS or similar for geospatial queries
    all_spaces = ParkingSpace.objects.filter(is_active=True)
    
    # Calculate distance using Haversine formula
    from math import radians, cos, sin, asin, sqrt
    
    def haversine(lon1, lat1, lon2, lat2):
        """Calculate distance between two points in km"""
        lon1, lat1, lon2, lat2 = map(radians, [float(lon1), float(lat1), float(lon2), float(lat2)])
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))
        km = 6371 * c
        return km
    
    # Filter spaces within 1km
    nearby_space_ids = []
    for space in all_spaces:
        distance = haversine(
            zone.longitude, 
            zone.latitude,
            space.longitude,
            space.latitude
        )
        if distance <= 1.0:  # Within 1km
            nearby_space_ids.append(space.id)
    
    # Get QuerySet of nearby spaces (this supports .first, .count, etc.)
    nearby_spaces = ParkingSpace.objects.filter(id__in=nearby_space_ids, is_active=True)
    
    # Render search results with nearby parking
    context = {
        'spaces': nearby_spaces,
        'query': f'Near {zone.location_name}',
    }
    return render(request, 'search_results.html', context)


@login_required
def edit_parking_layout(request, space_id):
    """Visual layout editor for parking owners"""
    space = get_object_or_404(ParkingSpace, id=space_id, owner=request.user)
    
    # Group slots by floor for the template
    floors_data = []
    for f in range(space.num_floors):
        slots = space.slots.filter(floor=f).order_by('row_index', 'col_index')
        floors_data.append({
            'index': f,
            'name': "Ground Floor" if f == 0 else f"Floor {f}",
            'slots': slots
        })
        
    return render(request, 'parking_layout_editor.html', {
        'space': space,
        'floors': floors_data
    })


@csrf_exempt
@login_required
def save_parking_layout(request, space_id):
    """Save the updated layout from the editor"""
    if request.method == 'POST':
        space = get_object_or_404(ParkingSpace, id=space_id, owner=request.user)
        try:
            data = json.loads(request.body)
            slot_updates = data.get('slots', [])
            
            for update in slot_updates:
                try:
                    slot = space.slots.get(id=update['id'])
                    slot.vehicle_type = update['type']
                    slot.is_active = update['is_active']
                    slot.has_ev_charger = update.get('is_ev', False)
                    slot.save()
                except ParkingSlot.DoesNotExist:
                    continue
            
            # Re-calculate total slots (active ones)
            total_active = space.slots.filter(is_active=True).count()
            space.total_slots = total_active
            space.available_slots = total_active # Reset for now
            space.save()
            
            return JsonResponse({'success': True, 'total_slots': total_active})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
            
    return JsonResponse({'success': False, 'error': 'Invalid request'})
@login_required
def delete_parking_space(request, space_id):
    """Allow owners to delete their parking spaces"""
    from django.contrib import messages
    from .models import Reservation
    
    space = get_object_or_404(ParkingSpace, id=space_id, owner=request.user)
    
    # Check for active or future reservations
    active_reservations = Reservation.objects.filter(
        parking_space=space,
        status__in=['active', 'confirmed']
    ).count()
    
    if active_reservations > 0:
        messages.error(request, f"Cannot delete space. There are {active_reservations} active or confirmed reservations.")
        return redirect('dashboard')
    
    # Perform deletion
    space_name = space.name
    space.delete()
    messages.success(request, f"Parking space '{space_name}' has been deleted.")
    return redirect('dashboard')
