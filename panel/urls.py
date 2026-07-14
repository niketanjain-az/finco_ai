from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(template_name='panel/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    path('', views.dashboard, name='dashboard'),

    path('documents/', views.documents_view, name='documents'),
    path('documents/<int:doc_id>/', views.document_detail, name='document_detail'),
    path('documents/<int:doc_id>/reindex/', views.document_reindex, name='document_reindex'),

    path('pipeline/', views.pipeline_view, name='pipeline'),
    path('pipeline/<str:job_id>/', views.job_detail, name='job_detail'),

    path('settings/', views.settings_view, name='settings'),
    path('settings/vector-dbs/', views.vector_db_settings, name='vector_db_settings'),

    path('logs/', views.logs_view, name='logs'),
]
