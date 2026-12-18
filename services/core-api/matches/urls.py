from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .coach import CareerCoachView, CoachProgressView, MatchCoachView
from .analytics import AnalyticsView, HeatmapView, HighlightLibraryView, LeaderboardView, PositionsView, PublicProfileView, UtilityView, WeaponKillsView
from .steam_access import SteamAccessView, SteamSyncView
from .analytics import KillMapView
from .faceit_compare import FaceitCompareView
from .reels import LikeView, PublishView, ReelsView, ReelVideoView, WithdrawView
from .faceit_history import AgentDemoView, FaceitImportView, FaceitMatchesView, FaceitStatusView
from .clips import (AgentHeartbeatView, ClaimView, JobAliveView, JobCompleteView, JobDemoView, JobFailView,
                    JobReleaseView, MatchClipsView, RenderCapabilitiesView)
from .economy import EconomyView
from .review import AppealDecideView, AppealView, IntegrityView, ReviewMatchView, ReviewQueueView
from .views import DemoUploadView, DemoViewSet, HighlightViewSet, MatchViewSet, MyStatsView

router = DefaultRouter(trailing_slash=False)
router.register("demos", DemoViewSet, basename="demo")
router.register("matches", MatchViewSet, basename="match")
router.register("highlights", HighlightViewSet, basename="highlight")

urlpatterns = [
    path("reels", ReelsView.as_view()),
    path("reels/clips/<int:clip_id>/publish", PublishView.as_view()),
    path("reels/clips/<int:clip_id>/video", ReelVideoView.as_view()),
    path("reels/<uuid:post_id>", WithdrawView.as_view()),
    path("reels/<uuid:post_id>/video", ReelVideoView.as_view()),
    path("reels/<uuid:post_id>/like", LikeView.as_view()),
    path("demos/upload", DemoUploadView.as_view()),
    path("me/stats", MyStatsView.as_view()),
    path("steam/access", SteamAccessView.as_view()),
    path("steam/access/sync", SteamSyncView.as_view()),
    path("faceit/compare", FaceitCompareView.as_view()),
    path("faceit/status", FaceitStatusView.as_view()),
    path("faceit/matches", FaceitMatchesView.as_view()),
    path("faceit/matches/<str:faceit_match_id>/import", FaceitImportView.as_view()),
    path("matches/<int:match_id>/clips", MatchClipsView.as_view()),
    path("analytics", AnalyticsView.as_view()),
    path("leaderboard", LeaderboardView.as_view()),
    path("highlight-library", HighlightLibraryView.as_view()),
    path("weapon-kills", WeaponKillsView.as_view()),
    path("matches/<int:match_id>/positions", PositionsView.as_view()),
    path("matches/<int:match_id>/killmap", KillMapView.as_view()),
    path("matches/<int:match_id>/heatmap", HeatmapView.as_view()),
    path("matches/<int:match_id>/utility", UtilityView.as_view()),
    path("matches/<int:match_id>/coach", MatchCoachView.as_view()),
    path("coach", CareerCoachView.as_view()),
    path("coach/progress", CoachProgressView.as_view()),
    path("matches/<int:match_id>/economy", EconomyView.as_view()),
    path("matches/<int:match_id>/integrity", IntegrityView.as_view()),
    path("matches/<int:match_id>/appeal", AppealView.as_view()),
    path("staff/review", ReviewQueueView.as_view()),
    path("staff/matches/<int:match_id>/review", ReviewMatchView.as_view()),
    path("staff/appeals/<int:appeal_id>/decide", AppealDecideView.as_view()),
    path("players/<str:username>", PublicProfileView.as_view()),
    path("render/capabilities", RenderCapabilitiesView.as_view()),
    path("render/demos", AgentDemoView.as_view()),
    path("render/heartbeat", AgentHeartbeatView.as_view()),
    path("render/claim", ClaimView.as_view()),
    path("render/claim/<int:clip_id>", ClaimView.as_view()),
    path("render/jobs/<int:job_id>/demo", JobDemoView.as_view()),
    path("render/jobs/<int:job_id>/complete", JobCompleteView.as_view()),
    path("render/jobs/<int:job_id>/fail", JobFailView.as_view()),
    path("render/jobs/<int:job_id>/alive", JobAliveView.as_view()),
    path("render/jobs/<int:job_id>/release", JobReleaseView.as_view()),
    path("", include(router.urls)),
]
