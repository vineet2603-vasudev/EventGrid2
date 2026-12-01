"""
Management command to import volunteers from data/Dataset_Volunteer.csv into EventGrid.
Usage: python manage.py import_volunteer_dataset
"""
from django.core.management.base import BaseCommand
from operations.dataset_importer import import_volunteers_from_csv
from operations.ml_recommender import train_and_save_model


class Command(BaseCommand):
    help = 'Imports Dataset_Volunteer.csv volunteers into EventGrid and trains the RandomForest ML model.'

    def handle(self, *args, **options):
        summary = import_volunteers_from_csv()
        self.stdout.write(self.style.SUCCESS(
            f"Imported {summary['total']} volunteers from Dataset_Volunteer.csv "
            f"(created: {summary['created']}, updated: {summary['updated']})."
        ))
        info = train_and_save_model()
        self.stdout.write(self.style.SUCCESS(
            f"ML Model trained on {info['sample_count']} samples and {len(info['feature_columns'])} features "
            f"(Training Accuracy: {info['training_accuracy_pct']:.2f}%)."
        ))
