from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from planner.mcp.views import McpView
from planner.views import home, tensorpass_site

urlpatterns = [
    path("", home, name="home"),
    path("api/mcp", McpView.as_view(), name="mcp"),
    path("api/v1/", include("planner.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path(".well-known/tensorpass-site.txt", tensorpass_site, name="tensorpass-site"),
    path("admin/", admin.site.urls),
]

handler404 = "planner.views.not_found"
handler500 = "planner.views.server_error"
