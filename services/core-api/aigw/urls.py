from django.urls import path

from .views import ChatView, ExplainView, UsageView

urlpatterns = [
    path("ai/usage", UsageView.as_view()),
    path("ai/chat", ChatView.as_view()),
    path("ai/matches/<int:match_id>/explain", ExplainView.as_view()),
]
