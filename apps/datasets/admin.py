from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import AppDataset, LotGeometry, NearbyPlace

admin.site.register(AppDataset)


@admin.register(LotGeometry)
class LotGeometryAdmin(GISModelAdmin):
    list_display = ("listing_id", "title", "updated_at")
    search_fields = ("listing_id", "title")


@admin.register(NearbyPlace)
class NearbyPlaceAdmin(GISModelAdmin):
    list_display = ("name", "property_id", "category", "subtype", "distance_m", "updated_at")
    list_filter = ("category", "source")
    search_fields = ("name", "property_id", "external_id")
