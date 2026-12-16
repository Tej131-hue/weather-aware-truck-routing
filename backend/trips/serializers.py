from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

# Open-Meteo forecasts 16 days, today included.
MAX_DAYS_AHEAD = 15


def check_departure(value):
    now = timezone.now()
    if value < now - timedelta(hours=1):
        raise serializers.ValidationError("Departure is in the past.")
    if value > now + timedelta(days=MAX_DAYS_AHEAD):
        raise serializers.ValidationError(
            f"Forecasts only reach {MAX_DAYS_AHEAD} days ahead. Pick an earlier departure."
        )
    return value


class PlanSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=80_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure(self, value):
        return check_departure(value)


class HeatmapSerializer(serializers.Serializer):
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=0, max_value=80_000)
    paths = serializers.ListField(
        child=serializers.ListField(
            child=serializers.ListField(
                child=serializers.FloatField(min_value=-180, max_value=180),
                min_length=2,
                max_length=2,
            ),
            min_length=2,
            max_length=600,
        ),
        min_length=1,
        max_length=5,
    )

    def validate_departure(self, value):
        return check_departure(value)

    def validate_paths(self, paths):
        if any(abs(lat) > 85 for path in paths for lat, _ in path):
            raise serializers.ValidationError("Latitude out of range.")
        return paths
