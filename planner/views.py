from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views import defaults
from django.views.decorators.http import require_GET

from . import chat
from .models import RoutePlan


@require_GET
def home(request):
    """The map with the chat beside it. It opens on an example trip."""
    return _trip_page(request)


@require_GET
def route_plan_map(request, pk):
    """The same page, opened on a stored plan (no routing call: the geometry is stored with the plan)."""
    return _trip_page(request, get_object_or_404(RoutePlan, pk=pk))


def _trip_page(request, plan: RoutePlan | None = None):
    context = {"plan": plan, "chat": chat.attributes(), "site_key": settings.TENSORPASS_SITE_KEY}
    response = render(request, "planner/trip.html", context)
    # Django's default, "same-origin", sends no Referer to other sites, and OpenStreetMap refuses map tiles without one.
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@require_GET
def tensorpass_site(request):
    """States the site key on this domain, which is how TensorPass checks that the key belongs to the site."""
    if not settings.TENSORPASS_SITE_KEY:
        raise Http404
    return HttpResponse(f"tensorpass-key={settings.TENSORPASS_SITE_KEY}\n", content_type="text/plain")


def not_found(request, exception):
    """JSON 404 for API paths (used when DEBUG is off), Django's page elsewhere."""
    if request.path.startswith("/api/"):
        return JsonResponse({"error": {"code": "not_found", "message": "Not found."}}, status=404)
    return defaults.page_not_found(request, exception)


def server_error(request):
    if request.path.startswith("/api/"):
        return JsonResponse({"error": {"code": "server_error", "message": "Internal server error."}}, status=500)
    return defaults.server_error(request)
