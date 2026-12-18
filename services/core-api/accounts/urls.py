from django.urls import path

from .comparisons import TeamComparisonView
from .teams import (MyInvitesView, TeamAnalyticsView, TeamDetailView, TeamInviteCancelView, TeamInviteView, TeamMemberView,
                    TeamsView)
from .apikeys import ApiKeyDetailView, ApiKeysView, ApiKeyUsageView
from .provider import AppDetailView, AppsView, AuthorizeView, ConnectedAppsView, ConnectedAppView, RotateAppSecretView
from .webhooks import WebhookDeliveriesView, WebhookDetailView, WebhooksView, WebhookTestView
from .entitlements import EntitlementsView
from .local_summaries import DeviceSummaryView
from .summary_privacy import LocalSummaryDeleteView
from .privacy import DeleteAccountView, ExportView
from .telegram import TelegramLinkView, TelegramStatusView, TelegramTestView, TelegramUnlinkView
from .sessions import RevokeOthersView, SessionDetailView, SessionsView
from .oauth import CallbackView as OAuthCallbackView, ProvidersView, StartView as OAuthStartView, UnlinkView as OAuthUnlinkView
from .security import ChangePasswordView, ForgotPasswordView, ResetPasswordView, TwoFactorDisableView, TwoFactorEnableView, TwoFactorSetupView, TwoFactorStatusView
from .push import PushConfigView, PushSubscribeView, PushUnsubscribeView
from .mobile_auth import MobileLaunchView, MobileProvidersView, MobileStartView
from .mobile_push import MobilePushView
from .emailverify import VerifyConfirmView, VerifyRequestView
from .emailsetup import EmailSetupConfirmView, EmailSetupRequestView, PasswordSetupView
from .friend_feed import FriendFeedView
from .friends import FriendAnswerView, FriendBlocksView, FriendBlockView, FriendDetailView, FriendRequestView, FriendsView
from .provider_friends import ProviderFriendsView, SteamFriendFaceitView
from .devices import (DeviceApproveView, DeviceCodeView, DeviceDetailView, DeviceRefreshView, DeviceSelfView, DevicesView,
                      DeviceTokenView)
from .faceit import FaceitCallbackView, FaceitStartView, FaceitUnlinkView
from .steam import SteamCallbackView, SteamExchangeView, SteamStartView, SteamUnlinkView
from .views import LoginView, LogoutView, MeView, NotificationPrefsView, NotificationsView, RegisterView

urlpatterns = [
    path("mobile/providers", MobileProvidersView.as_view()),
    path("mobile/start", MobileStartView.as_view()),
    path("mobile/launch", MobileLaunchView.as_view()),
    path("steam/start", SteamStartView.as_view()),
    path("steam/callback", SteamCallbackView.as_view()),
    path("steam/exchange", SteamExchangeView.as_view()),
    path("steam/unlink", SteamUnlinkView.as_view()),
    path("oauth/providers", ProvidersView.as_view()),
    path("oauth/<str:provider>/start", OAuthStartView.as_view()),
    path("oauth/<str:provider>/callback", OAuthCallbackView.as_view()),
    path("oauth/<str:provider>/unlink", OAuthUnlinkView.as_view()),
    path("faceit/start", FaceitStartView.as_view()),
    path("faceit/callback", FaceitCallbackView.as_view()),
    path("faceit/unlink", FaceitUnlinkView.as_view()),
    path("exchange", SteamExchangeView.as_view()),  # one-time login code -> token (Steam and FACEIT)
    path("register", RegisterView.as_view()),
    path("login", LoginView.as_view()),
    path("password/forgot", ForgotPasswordView.as_view()),
    path("password/reset", ResetPasswordView.as_view()),
    path("password/change", ChangePasswordView.as_view()),
    path("password/setup", PasswordSetupView.as_view()),
    path("2fa/status", TwoFactorStatusView.as_view()),
    path("2fa/setup", TwoFactorSetupView.as_view()),
    path("2fa/enable", TwoFactorEnableView.as_view()),
    path("2fa/disable", TwoFactorDisableView.as_view()),
    path("logout", LogoutView.as_view()),
    path("sessions", SessionsView.as_view()),
    path("sessions/revoke-others", RevokeOthersView.as_view()),
    path("sessions/<int:pk>", SessionDetailView.as_view()),
    path("me", MeView.as_view()),
    path("device/code", DeviceCodeView.as_view()),
    path("device/token", DeviceTokenView.as_view()),
    path("device/refresh", DeviceRefreshView.as_view()),
    path("device/approve", DeviceApproveView.as_view()),
    path("device/self", DeviceSelfView.as_view()),
    path("device/summaries", DeviceSummaryView.as_view()),
    path("me/local-summaries/<int:pk>", LocalSummaryDeleteView.as_view()),
    path("devices", DevicesView.as_view()),
    path("devices/<int:pk>", DeviceDetailView.as_view()),
    path("webhooks", WebhooksView.as_view()),
    path("webhooks/<int:pk>", WebhookDetailView.as_view()),
    path("webhooks/<int:pk>/test", WebhookTestView.as_view()),
    path("webhooks/<int:pk>/deliveries", WebhookDeliveriesView.as_view()),
    path("me/export", ExportView.as_view()),
    path("telegram/status", TelegramStatusView.as_view()),
    path("telegram/link", TelegramLinkView.as_view()),
    path("telegram/test", TelegramTestView.as_view()),
    path("telegram/unlink", TelegramUnlinkView.as_view()),
    path("push/config", PushConfigView.as_view()),
    path("push/subscribe", PushSubscribeView.as_view()),
    path("push/unsubscribe", PushUnsubscribeView.as_view()),
    path("push/mobile", MobilePushView.as_view()),
    path("email/verify-request", VerifyRequestView.as_view()),
    path("email/verify", VerifyConfirmView.as_view()),
    path("email/setup/request", EmailSetupRequestView.as_view()),
    path("email/setup/confirm", EmailSetupConfirmView.as_view()),
    path("me/delete", DeleteAccountView.as_view()),
    path("entitlements", EntitlementsView.as_view()),
    path("apps", AppsView.as_view()),
    path("apps/<int:pk>", AppDetailView.as_view()),
    path("apps/<int:pk>/rotate-secret", RotateAppSecretView.as_view()),
    path("authorize", AuthorizeView.as_view()),
    path("connected-apps", ConnectedAppsView.as_view()),
    path("connected-apps/<int:app_id>", ConnectedAppView.as_view()),
    path("api-keys", ApiKeysView.as_view()),
    path("api-keys/<int:pk>", ApiKeyDetailView.as_view()),
    path("api-keys/<int:pk>/usage", ApiKeyUsageView.as_view()),
    path("friends", FriendsView.as_view()),
    path("friends/providers/<str:provider>", ProviderFriendsView.as_view()),
    path("friends/providers/steam/faceit", SteamFriendFaceitView.as_view()),
    path("friends/feed", FriendFeedView.as_view()),
    path("friends/blocks", FriendBlocksView.as_view()),
    path("friends/blocks/<int:user_id>", FriendBlockView.as_view()),
    path("friends/request", FriendRequestView.as_view()),
    path("friends/requests/<int:pk>", FriendAnswerView.as_view()),
    path("friends/<int:user_id>", FriendDetailView.as_view()),
    path("teams", TeamsView.as_view()),
    path("teams/invites", MyInvitesView.as_view()),
    path("teams/<int:team_id>", TeamDetailView.as_view()),
    path("teams/<int:team_id>/invite", TeamInviteView.as_view()),
    path("teams/<int:team_id>/invites/<int:invite_id>", TeamInviteCancelView.as_view()),
    path("teams/<int:team_id>/members/<int:user_id>", TeamMemberView.as_view()),
    path("teams/<int:team_id>/analytics", TeamAnalyticsView.as_view()),
    path("teams/<int:team_id>/compare", TeamComparisonView.as_view()),
    path("notifications", NotificationsView.as_view()),
    path("notifications/prefs", NotificationPrefsView.as_view()),
]
