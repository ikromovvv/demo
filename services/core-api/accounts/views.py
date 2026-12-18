from django.contrib.auth import authenticate
from rest_framework import generics, permissions, status
from rest_framework.authtoken.models import Token
from . import sessions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import UserRateThrottle

from adminpanel import flags
from config.live_events import notification_changed
from .models import LoginSession
from .security import login_check
from .serializers import MeSerializer, RegisterSerializer


class RegisterView(generics.CreateAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        if not flags.is_on("registration"):
            return Response({"detail": "New sign-ups are paused right now.", "code": "registration_paused"}, status=status.HTTP_403_FORBIDDEN)
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        raw = sessions.issue(request, user)
        return Response({"token": raw, "user": MeSerializer(user).data}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        user = authenticate(username=request.data.get("username"), password=request.data.get("password"))
        if user is None:
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_400_BAD_REQUEST)
        login_check(user, request.data.get("otp"))  # raises otp_required / otp_invalid when the account uses two-factor
        raw = sessions.issue(request, user, notify_new_device=True)
        return Response({"token": raw, "user": MeSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        """Ends this session only; other devices stay signed in."""
        if isinstance(request.auth, LoginSession):
            request.auth.delete()
        else:
            Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileReadThrottle(UserRateThrottle):
    scope = "profile_reads"
    rate = "40/min"


class NotificationReadThrottle(UserRateThrottle):
    scope = "notification_reads"
    rate = "20/min"


class MeView(generics.RetrieveUpdateAPIView):
    def get_throttles(self):
        if self.request.method in ("GET", "HEAD"):
            return [ProfileReadThrottle()]
        return super().get_throttles()

    serializer_class = MeSerializer

    def get_object(self):
        return self.request.user


class NotificationsView(APIView):
    """GET → newest notifications + unread count. POST {"read": [ids]} or {"all": true} → mark as read."""

    def get_throttles(self):
        if self.request.method in ("GET", "HEAD"):
            return [NotificationReadThrottle()]
        return super().get_throttles()

    def get(self, request):
        qs = request.user.notifications.all()
        rows = [{"id": n.id, "kind": n.kind, "data": n.data, "url": n.url, "read": n.read_at is not None,
                 "created_at": n.created_at} for n in qs[:30]]
        return Response({"results": rows, "unread": qs.filter(read_at__isnull=True).count()})

    def post(self, request):
        from django.utils import timezone

        qs = request.user.notifications.filter(read_at__isnull=True)
        if request.data.get("all") is not True:
            ids = request.data.get("read")
            if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
                return Response({"detail": "Send {\"all\": true} or {\"read\": [ids]}."}, status=status.HTTP_400_BAD_REQUEST)
            qs = qs.filter(id__in=ids)
        if qs.update(read_at=timezone.now()):
            notification_changed(request.user.pk)
        return Response({"unread": request.user.notifications.filter(read_at__isnull=True).count()})


class NotificationPrefsView(APIView):
    """GET/PUT the event kinds the user wants: {"kinds": {"video_ready": true, ...}}."""

    def get(self, request):
        from .models import NOTIFICATION_KINDS

        off = set(request.user.notify_off or [])
        return Response({"kinds": {k: k not in off for k in NOTIFICATION_KINDS}})

    def put(self, request):
        from .models import NOTIFICATION_KINDS

        kinds = request.data.get("kinds")
        if not isinstance(kinds, dict) or not all(k in NOTIFICATION_KINDS and isinstance(v, bool) for k, v in kinds.items()):
            return Response({"detail": f"kinds must map {list(NOTIFICATION_KINDS)} to true/false."}, status=status.HTTP_400_BAD_REQUEST)
        off = set(request.user.notify_off or [])
        for k, v in kinds.items():
            (off.discard if v else off.add)(k)
        request.user.notify_off = sorted(off)
        request.user.save(update_fields=["notify_off"])
        return self.get(request)
