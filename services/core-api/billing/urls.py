from django.urls import path

from .views import BillingView, CancelView, RedeemView

urlpatterns = [
    path("billing", BillingView.as_view()),
    path("billing/promo", RedeemView.as_view()),
    path("billing/cancel", CancelView.as_view()),
    path("billing/resume", CancelView.as_view(resume=True)),
]
