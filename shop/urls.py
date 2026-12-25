from django.urls import path
from . import views

urlpatterns = [
    path('', views.product_list_view, name='product_list'),
    path('signup/', views.signup_view, name='signup'),
    path('perfume/<slug:slug>/', views.product_detail_view, name='product_detail'),
    path('brand/<slug:slug>/', views.brand_view, name='brand_detail'),
    path('combos/', views.combo_list_view, name='combo_list'),
    path('combos/<slug:slug>/', views.combo_detail_view, name='combo_detail'),
    path('diffusers/', views.diffuser_list_view, name='diffuser_list'),
    path('diffusers/<slug:slug>/', views.diffuser_detail_view, name='diffuser_detail'),
    path('mystery-box/<slug:slug>/', views.mystery_box_view, name='mystery_box'),
    path('mystery-box/<slug:slug>/add/', views.add_box_to_cart, name='add_box_to_cart'),

    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/add/<slug:slug>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:product_id>/', views.cart_update, name='cart_update'),
    path('cart/remove/<int:product_id>/', views.cart_remove, name='cart_remove'),

    path('checkout/', views.checkout, name='checkout'),
    path('payment/<int:order_id>/', views.payment_initiate, name='payment_initiate'),
    path('payment/callback/', views.payment_callback, name='payment_callback'),
    path('payments/moolre/start/<int:order_id>/', views.moolre_start, name='moolre_start'),
    path('payments/moolre/return/<int:order_id>/', views.moolre_return, name='moolre_return'),
    path('payments/moolre/return/<int:order_id>/<str:key>/', views.moolre_return, name='guest_moolre_return'),
    path('payments/moolre/callback/', views.moolre_callback, name='moolre_callback'),
    path('payments/bank/<int:order_id>/', views.choose_bank, name='choose_bank'),
    path('maintenance-preview/', views.maintenance_preview, name='maintenance_preview'),
    path('payment/webhook/', views.paystack_webhook, name='paystack_webhook'),

    path('orders/', views.order_history, name='order_history'),
    path('orders/<int:order_id>/', views.order_confirmation, name='order_confirmation'),
    path('orders/<int:order_id>/<str:key>/', views.order_confirmation, name='guest_order'),
]
