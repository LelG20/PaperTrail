from django.contrib import admin
from django.urls import path

from ledger import views as v

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", v.home, name="home"),
    path("login/", v.login_view, name="login"),
    path("demo/<str:who>/", v.demo_login, name="demo"),
    path("logout/", v.logout_view, name="logout"),
    path("pay/", v.pay, name="pay"),
    path("pay/declare/", v.declare, name="declare"),
    path("desk/", v.desk, name="desk"),
    path("desk/transactions/", v.transactions, name="transactions"),
    path("desk/import/", v.import_view, name="import"),
    path("desk/matches/", v.matches, name="matches"),
    path("desk/matches/run/", v.run_matching, name="run_matching"),
    path("desk/matches/<int:pk>/approve/", v.approve, name="approve"),
    path("desk/allocations/<int:pk>/reverse/", v.reverse, name="reverse"),
    path("desk/exceptions/<int:pk>/resolve/", v.resolve, name="resolve"),
    path("desk/exceptions/", v.exceptions, name="exceptions"),
    path("desk/audit/", v.audit_view, name="audit"),
    path("desk/intake/", v.intake, name="intake"),
    path("desk/reports/", v.reports, name="reports"),
    path("desk/students/<int:pk>/", v.student_view, name="student"),
]
