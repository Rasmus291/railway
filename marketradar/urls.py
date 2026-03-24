"""
URL configuration for marketradar project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include

from marketradar.app.views import (
    dashboard,
    platforms,
    products,
    keywords,
    automations,
    scrape,
    scrape_results,
    kpi_snapshots,
    product_explorer,
    product_detail,
    product_group,
    debug_panel_page,  # DEBUG-PANEL — remove before production
    debug_panel_api,   # DEBUG-PANEL — remove before production
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('marketradar.app.urls')),

    # HTML pages
    path('', dashboard, name='page-dashboard'),
    path('platforms/', platforms, name='page-platforms'),
    path('products/', products, name='page-products'),
    path('automations/', automations, name='page-automations'),
    path('keywords/', keywords, name='page-keywords'),
    path('scrape/', scrape, name='page-scrape'),
    path('scrape-results/', scrape_results, name='page-scrape-results'),
    path('kpi-snapshots/', kpi_snapshots, name='page-kpi-snapshots'),
    path('explorer/', product_explorer, name='page-explorer'),
    path('product/<int:product_id>/', product_detail, name='page-product-detail'),
    path('product/group/<str:canonical_id>/', product_group, name='page-product-group'),
    path('debug/', debug_panel_page, name='page-debug-panel'),        # DEBUG-PANEL — remove before production
    path('api/debug-panel/', debug_panel_api, name='debug-panel-api'), # DEBUG-PANEL — remove before production
]
