from django.urls import path

from . import views

urlpatterns = [
    path("overview", views.Overview.as_view()),
    path("users", views.UsersList.as_view()),
    path("users/<int:user_id>", views.UserDetail.as_view()),
    path("users/<int:user_id>/action", views.UserAction.as_view()),
    path("processing", views.Processing.as_view()),
    path("demos/<int:demo_id>/reprocess", views.DemoReprocess.as_view()),
    path("audit", views.AuditList.as_view()),
    path("flags", views.FlagsView.as_view()),
]
