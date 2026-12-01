from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = 'analyzer'

urlpatterns = [
    path('', views.home, name='home'),
    path('upload/', views.upload_resume, name='upload'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('result/<int:pk>/', views.result, name='result'),
    path('resume/<int:pk>/match/', views.match, name='match'),
    path('resume/<int:pk>/delete/', views.delete_resume, name='delete_resume'),
    path('analysis/<int:pk>/', views.analysis_detail, name='analysis'),
    path('analysis/<int:pk>/delete/', views.delete_analysis, name='delete_analysis'),
    path('analysis/<int:pk>/ai/', views.analysis_ai, name='analysis_ai'),
    path('history/', views.history, name='history'),
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('analysis/<int:pk>/tailor/', views.tailor, name='tailor'),
    path('analysis/<int:pk>/docx/', views.upload_docx_version, name='upload_docx'),
    path('tailored/<int:pk>/download/', views.tailored_download, name='tailored_download'),
    path('tailored/<int:pk>/preview/', views.tailored_preview, name='tailored_preview'),
    path('tailored/<int:pk>/delete/', views.tailored_delete, name='tailored_delete'),
    path('tailored/<int:pk>/compare/run/', views.tailored_compare_run, name='tailored_compare_run'),
    path('tailored/<int:pk>/compare/', views.tailored_compare, name='tailored_compare'),
    path('analysis/<int:pk>/coach/', views.coach, name='coach'),
    path('analysis/<int:pk>/coach/clear/', views.coach_clear, name='coach_clear'),
    path('account/', views.account, name='account'),
    path('account/delete/', views.account_delete, name='account_delete'),
    path('account/password/', auth_views.PasswordChangeView.as_view(
        template_name='registration/account_password_change.html',
        success_url=reverse_lazy('analyzer:password_change_done'),
    ), name='password_change'),
    path('account/password/done/', auth_views.PasswordChangeDoneView.as_view(
        template_name='registration/account_password_done.html',
    ), name='password_change_done'),
]