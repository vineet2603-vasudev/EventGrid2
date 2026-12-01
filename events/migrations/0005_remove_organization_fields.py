from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0004_alter_eventupdate_event'),
    ]

    operations = [
        migrations.RunSQL(
            sql="ALTER TABLE events_event DROP COLUMN department_id;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RunSQL(
            sql="ALTER TABLE events_event DROP COLUMN organization_id;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RunSQL(
            sql="ALTER TABLE events_event DROP COLUMN organizer_club_id;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.AlterField(
            model_name='event',
            name='visibility',
            field=models.CharField(
                choices=[('PUBLIC', 'Public'), ('PRIVATE', 'Private')],
                default='PUBLIC',
                help_text='Public (everyone) or Private.',
                max_length=30,
            ),
        ),
    ]
