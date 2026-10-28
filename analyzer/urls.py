from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = 'analyzer'

urlpatterns = [
    path('', views.upload_resume, name='upload'),
    path('result/<int:pk>/', views.result, name='result'),
    path('resume/<int:pk>/match/', views.match, name='match'),
    path('analysis/<int:pk>/', views.analysis_detail, name='analysis'),
    path('history/', views.history, name='history'),
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
]