# Smart Parking Management System

A comprehensive Django-based parking management platform with AI predictions, QR code scanning, and eco-friendly incentives.

## New Features (Phase 8 Update)
- **Visual Layout Editor**: Drag-and-paint grid editor for owners to design their parking floors manually.
- **Multilevel Support**: Support for multiple floors in a single parking facility.
- **Proximity-Based Discovery**: Automatic user localization and distance-based sorting for all searches.
- **Safe Space Deletion**: Owners can delete spaces with automatic checks for active reservations.

## Features

### Core Functionality
- **Real-time Parking Search**: Find available parking by location with interactive maps.
- **Proximity Discovery**: Automatically finds and sorts parking spaces nearest to your current location.
- **Smart Booking System**: Reserve parking with expected arrival and departure times.
- **Dynamic Pricing**: Automatic price calculation based on parking duration and vehicle type.
- **10-Minute Arrival Window**: Flexible arrival time with automatic queue management.
- **Group Booking**: Reserve adjacent spots for multiple vehicles.

### Advanced Features
- **Visual Grid Editor**: Interactive tool for owners to define car, bike, and EV slots on a 2D grid.
- **QR Code Scanner**: Scan QR codes in no-parking zones to find nearby legal parking.
- **P2P Parking Marketplace**: List and monetize private parking spaces.
- **Carbon Credit System**: Earn rewards for eco-friendly vehicles (EV: 10 credits, BS-VI: 5 credits).
- **Priority Queue**: Smart queue with priority for EV and BS-VI vehicles.
- **Feedback & Reviews**: Rate and review parking experiences.

### User Management
- **Role-Based Access**: Driver, Owner, Security, and Admin roles.
- **User Dashboard**: View bookings, carbon credits, and statistics.
- **Vehicle Profiles**: Store vehicle details and eco-credentials.

## Technology Stack

- **Backend**: Django 5.1.5, Python 3.x
- **Database**: SQLite (development)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript
- **Maps**: Leaflet.js with OpenStreetMap
- **QR Codes**: qrcode library with Pillow

## Installation

1. Clone the repository:
```bash
cd c:\coding\hack-genesis-26
```

2. Install dependencies:
```bash
pip install django pillow qrcode
```

3. Run migrations:
```bash
python manage.py migrate
```

4. Create sample data:
```bash
# General data
python manage.py populate_data
python manage.py create_no_parking_zones

# Ahmedabad Specific Demo (20 Spaces, Multilevel)
python manage.py seed_ahmedabad_data
```

5. Create a superuser (optional):
```bash
python manage.py createsuperuser
```

6. Start the development server:
```bash
python manage.py runserver
```

7. Access the application:
- Main site: http://127.0.0.1:8000/
- Admin panel: http://127.0.0.1:8000/admin/

## Default Login Credentials

- **Driver**: `driver1` / `driver123` (EV vehicle owner)
- **Owner**: `owner1` / `owner123` (P2P parking provider)
- **Ahmedabad Demo Owner**: `ahmedabad_owner` / `admin123`
- **Admin**: `admin` / `admin123`

## Key Features Explained

### Proximity Search
Upon visiting the "Find Parking" page, the system:
1. Detects your current coordinates.
2. Annotates all available parking spaces with their distance from you.
3. Sorts results so the nearest spots appear first.

### Visual Layout Editor
Owners can manage their properties with precision:
- **Define Tools**: Cycle through Car, Bike, EV, and Wall (Pillars) tools.
- **Paint Mode**: Drag across the grid to bulk-apply slot types.
- **Multilevel**: Switch between floors and save unique layouts for each.

### Carbon Credits
- **EV Vehicles**: 10 credits per booking.
- **BS-VI Vehicles**: 5 credits per booking.
- Credits automatically awarded upon booking confirmation and displayed on user dashboard.

## Database Models

1. **User** - Custom user with roles and vehicle info.
2. **ParkingSpace** - Parking locations with pricing and floor management.
3. **ParkingSlot** - Individual slots with grid coordinates and vehicle type.
4. **Reservation** - Bookings with arrival/departure times.
5. **Queue** - Priority queue for full spaces.
6. **Feedback** - Reviews and reports.
7. **CarbonCredit** - Eco-reward transactions.
8. **PredictionData** - Historical occupancy data.
9. **NoParkingZone** - QR code-enabled no-parking zones.

## Sample Data

### Ahmedabad Data (20 locations)
- Sabarmati Riverfront Parking (Multilevel)
- Kankaria Gate 3 (Multilevel)
- CG Road Smart Parking
- Manek Chowk Night Hub
- Ahmedabad One Mall (Multilevel)
- Science City Digital Lot
- ...and 14 others.

### Other Data (6 locations)
- Phoenix Mall Parking - Mumbai
- Connaught Place Parking - New Delhi
- MG Road Metro Parking - Bangalore
- Marine Drive Parking - Mumbai
- Cyber Hub Parking - Gurgaon

## Project Structure

```
hack-genesis-26/
├── parking_app/
│   ├── models.py              # Database models
│   ├── views.py               # View logic
│   ├── admin.py               # Admin configuration
│   ├── urls.py                # URL routing
│   └── management/
│       └── commands/
│           ├── populate_data.py
│           ├── seed_ahmedabad_data.py   # Ahmedabad demo seeder
│           └── create_no_parking_zones.py
├── templates/
│   ├── base.html              # Base template
│   ├── index.html             # Landing page
│   ├── search_results.html    # Search results
│   ├── parking_detail.html    # Parking details
│   ├── parking_layout_editor.html # Visual Grid Editor
│   ├── book_parking.html      # Booking form
│   ├── dashboard.html         # User dashboard
│   ├── qr_scanner.html        # QR scanner
│   └── scan_zone_result.html  # Scan results
├── static/
│   └── css/
│       └── style.css          # Custom styles
├── media/
│   └── qr_codes/              # Generated QR codes
└── smart_parking/
    ├── settings.py            # Django settings
    └── urls.py                # Main URL config
```

## Future Enhancements
- Payment gateway integration (Razorpay/Stripe).
- Real-time WebSocket updates for availability.
- Mobile app (Flutter/React Native).
- AR navigation to parking spots.
- IOT itegration.
