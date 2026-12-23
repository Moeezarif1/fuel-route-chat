from django.contrib import admin

from .models import FuelStation, RoutePlan


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "city", "state", "price")
    list_filter = ("state",)
    search_fields = ("name", "city")


@admin.register(RoutePlan)
class RoutePlanAdmin(admin.ModelAdmin):
    list_display = ("id", "start_query", "finish_query", "distance_miles", "total_fuel_cost", "created_at")
    readonly_fields = ("result",)
