from django.urls import path

from .views import CancelView, JoinView, ResultView, StartView, TournamentsView, TournamentView

urlpatterns = [
    path("tournaments", TournamentsView.as_view()),
    path("tournaments/<int:pk>", TournamentView.as_view()),
    path("tournaments/<int:pk>/join", JoinView.as_view()),
    path("tournaments/<int:pk>/start", StartView.as_view()),
    path("tournaments/<int:pk>/cancel", CancelView.as_view()),
    path("tournaments/<int:pk>/fixtures/<int:fixture_id>/result", ResultView.as_view()),
]
