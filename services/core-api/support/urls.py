from django.urls import path

from . import views

urlpatterns = [
    path("support/tickets", views.MyTickets.as_view()),
    path("support/tickets/<int:ticket_id>", views.MyTicket.as_view()),
    path("support/tickets/<int:ticket_id>/attachments/<uuid:attachment_id>", views.MyAttachment.as_view()),
    path("admin/support", views.StaffTickets.as_view()),
    path("admin/support/<int:ticket_id>", views.StaffTicket.as_view()),
    path("admin/support/<int:ticket_id>/attachments/<uuid:attachment_id>", views.StaffAttachment.as_view()),
]
