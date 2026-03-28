from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('search/', views.search_parking, name='search_parking'),
    path('parking/<int:space_id>/', views.parking_detail, name='parking_detail'),
    path('parking/<int:space_id>/book/', views.book_parking, name='book_parking'),
    path('reservation/<int:reservation_id>/', views.reservation_detail, name='reservation_detail'),
    path('parking/cancel-reservation/<int:reservation_id>/', views.cancel_reservation, name='cancel_reservation'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('feedback/<int:reservation_id>/', views.submit_feedback, name='submit_feedback'),
    path('add-space/', views.add_parking_space, name='add_parking_space'),
    path('vehicle/add/', views.add_vehicle, name='add_vehicle'),
    path('register/', views.user_register, name='register'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('qr-scanner/', views.qr_scanner, name='qr_scanner'),
    path('scan-zone/<int:zone_id>/', views.scan_zone, name='scan_zone'),
    path('parking/report-missing/<int:space_id>/', views.report_missing_parking, name='report_missing_parking'),
    path('parking/admin/process-report/<int:feedback_id>/', views.process_report, name='process_report'),
    path('parking/admin/process-report/<int:feedback_id>/', views.process_report, name='process_report'),
    path('parking/admin/process-report/<int:feedback_id>/', views.process_report, name='process_report'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('ad-management/create-qr/', views.create_ad_qr, name='create_ad_qr'),
    path('security-dashboard/', views.security_dashboard, name='security_dashboard'),
    path('process-security-scan/', views.process_security_scan, name='process_security_scan'),
    path('mark-exit/<int:reservation_id>/', views.mark_exit, name='mark_exit'),
    
    # Layout and Optimization
    path('parking/<int:space_id>/edit-layout/', views.edit_parking_layout, name='edit_parking_layout'),
    path('parking/<int:space_id>/save-layout/', views.save_parking_layout, name='save_parking_layout'),
    
    # Payment Flow
    path('payment/<int:reservation_id>/', views.payment_page, name='payment_page'),
    path('process-payment/<int:reservation_id>/', views.process_payment, name='process_payment'),
    path('parking/<int:space_id>/delete/', views.delete_parking_space, name='delete_parking_space'),
]
