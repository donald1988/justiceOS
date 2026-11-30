from rest_framework import permissions
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import MarkReadSerializer, NotificationSerializer
from .services import mark_read, notifications_for, unread_count


class NotificationPagination(LimitOffsetPagination):
    default_limit = 20
    max_limit = 100


class NotificationListView(APIView):
    """The caller's own notifications only (firm members and portal clients alike)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        queryset = notifications_for(request.user)
        if request.query_params.get("unread") in ("1", "true"):
            queryset = queryset.filter(read_at__isnull=True)
        paginator = NotificationPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(NotificationSerializer(page, many=True).data)
        response.data["unread"] = unread_count(request.user)
        return response


class NotificationUnreadCountView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response({"unread": unread_count(request.user)})


class NotificationMarkReadView(APIView):
    """POST {"ids": [...]} marks those read; an empty body marks everything read."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = MarkReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = mark_read(
            user=request.user, notification_ids=serializer.validated_data.get("ids")
        )
        return Response({"updated": updated, "unread": unread_count(request.user)})
