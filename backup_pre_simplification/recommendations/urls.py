"""
URL routing configuration for the ML-based Volunteer Recommendation System in EventGrid.
"""
from django.urls import path
from . import views

app_name = 'recommendations'

urlpatterns = [
    # Recommendation Dashboard & Query
    path('', views.recommendation_dashboard_view, name='recommendation_dashboard'),
    path('event/<int:event_id>/', views.recommendation_query_view, name='recommendation_query'),
    path('event/<int:event_id>/results/', views.recommendation_results_view, name='recommendation_results'),
    path('event/<int:event_id>/approve/', views.approve_recommended_volunteers_view, name='approve_recommended_volunteers'),

    # Manager Volunteer Evaluation
    path('feedback/<int:assignment_id>/', views.volunteer_feedback_view, name='volunteer_feedback'),

    # Model Management & Diagnostics
    path('model-status/', views.model_status_view, name='model_status'),
    path('train-model/', views.train_model_view, name='train_model'),
]
