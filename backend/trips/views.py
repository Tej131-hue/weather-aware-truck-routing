import logging

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import HeatmapSerializer, PlanSerializer
from .services.errors import ServiceError
from .services.heatmap import build_heatmap
from .services.planner import plan_trip

logger = logging.getLogger(__name__)


def _run(serializer_class, request, action):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        return Response(action(**serializer.validated_data))
    except ServiceError as exc:
        logger.warning("Upstream failure: %s", exc)
        return Response({"detail": str(exc)}, status=exc.status)


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["POST"])
def plan(request):
    return _run(PlanSerializer, request, plan_trip)


@api_view(["POST"])
def heatmap(request):
    return _run(HeatmapSerializer, request, build_heatmap)
