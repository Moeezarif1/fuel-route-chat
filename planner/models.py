import uuid

from django.db import models


class FuelStation(models.Model):
    """A truck stop of data/sample_stations.csv. The stations and their prices are made up, and their towns are real."""

    name = models.CharField(max_length=128)
    city = models.CharField(max_length=64)
    state = models.CharField(max_length=2, db_index=True)
    price = models.DecimalField(max_digits=6, decimal_places=3, help_text="USD per gallon")
    lat = models.FloatField()
    lng = models.FloatField()

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state})"


class RoutePlan(models.Model):
    """A computed plan, kept so it can be fetched again or drawn on a map without re-routing."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    start_query = models.CharField(max_length=200)
    finish_query = models.CharField(max_length=200)
    total_fuel_cost = models.DecimalField(max_digits=10, decimal_places=2)
    distance_miles = models.FloatField()
    result = models.JSONField()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.start_query} -> {self.finish_query} (${self.total_fuel_cost})"
