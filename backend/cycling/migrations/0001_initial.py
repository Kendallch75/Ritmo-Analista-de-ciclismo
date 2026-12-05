import datetime
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='ActivityFile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sha256', models.CharField(max_length=64, unique=True)),
                ('filename', models.CharField(max_length=255)),
                ('byte_size', models.PositiveIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='ApplicationSettings',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('values', models.JSONField(default=dict)),
            ],
        ),
        migrations.CreateModel(
            name='Athlete',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(default='Ciclista', max_length=100)),
                ('age', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('height_cm', models.FloatField(blank=True, null=True)),
                ('experience', models.CharField(blank=True, max_length=80)),
                ('goals', models.TextField(blank=True)),
                ('weekly_hours', models.FloatField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='Bicycle',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100)),
                ('bicycle_type', models.CharField(default='Ruta', max_length=80)),
            ],
        ),
        migrations.CreateModel(
            name='PlannedWorkout',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('day', models.DateField(db_index=True)),
                ('title', models.CharField(max_length=160)),
                ('kind', models.CharField(choices=[('workout', 'Entrenamiento'), ('rest', 'Descanso'), ('missing', 'Sin información')], max_length=16)),
                ('duration_s', models.PositiveIntegerField(blank=True, null=True)),
                ('np_w', models.FloatField(blank=True, null=True)),
                ('intensity', models.FloatField(blank=True, null=True)),
                ('load', models.FloatField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='RecoveryRecord',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('day', models.DateField(unique=True)),
                ('sleep_hours', models.FloatField(blank=True, null=True)),
                ('hrv', models.FloatField(blank=True, null=True)),
                ('resting_hr', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('fatigue', models.FloatField(blank=True, null=True)),
                ('soreness', models.FloatField(blank=True, null=True)),
                ('illness', models.BooleanField(default=False)),
                ('pain', models.BooleanField(default=False)),
                ('symptoms', models.BooleanField(default=False)),
                ('notes', models.TextField(blank=True)),
            ],
        ),
        migrations.CreateModel(
            name='Activity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=180)),
                ('started_at', models.DateTimeField(db_index=True, null=True)),
                ('rpe', models.FloatField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('source', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='activity', to='cycling.activityfile')),
            ],
            options={
                'ordering': ['-started_at', '-id'],
            },
        ),
        migrations.CreateModel(
            name='ActivityLap',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('number', models.PositiveIntegerField()),
                ('data', models.JSONField()),
                ('activity', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='laps', to='cycling.activity')),
            ],
        ),
        migrations.CreateModel(
            name='AnalysisVersion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('engine', models.CharField(max_length=30)),
                ('snapshot', models.JSONField()),
                ('metrics', models.JSONField()),
                ('quality', models.JSONField()),
                ('storage_key', models.CharField(max_length=48, unique=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('activity', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='versions', to='cycling.activity')),
            ],
        ),
        migrations.AddField(
            model_name='activity',
            name='latest',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='cycling.analysisversion'),
        ),
        migrations.CreateModel(
            name='BicycleConfiguration',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(default='Habitual', max_length=100)),
                ('bicycle_kg', models.FloatField(default=9)),
                ('extra_kg', models.FloatField(default=1)),
                ('tires', models.CharField(blank=True, max_length=80)),
                ('surface', models.CharField(default='Asfalto normal', max_length=80)),
                ('position', models.CharField(default='Habitual', max_length=80)),
                ('cda', models.FloatField(default=0.32)),
                ('crr', models.FloatField(default=0.004)),
                ('drivetrain', models.FloatField(default=0.97)),
                ('inertia_kg', models.FloatField(default=0)),
                ('bicycle', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='configurations', to='cycling.bicycle')),
            ],
        ),
        migrations.AddField(
            model_name='activity',
            name='configuration',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='cycling.bicycleconfiguration'),
        ),
        migrations.CreateModel(
            name='PowerCalibration',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('calibration_ids', models.JSONField()),
                ('validation_ids', models.JSONField()),
                ('result', models.JSONField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('configuration', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to='cycling.bicycleconfiguration')),
            ],
        ),
        migrations.CreateModel(
            name='AthleteMetricsHistory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('effective_on', models.DateField(default=datetime.date(1900, 1, 1))),
                ('body_kg', models.FloatField(default=62)),
                ('efficiency', models.FloatField(default=0.22)),
                ('ftp', models.FloatField(blank=True, null=True)),
                ('hr_max', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('hr_rest', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('hr_threshold', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('note', models.CharField(blank=True, max_length=120)),
                ('athlete', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='history', to='cycling.athlete')),
            ],
            options={
                'ordering': ['-effective_on'],
                'constraints': [models.UniqueConstraint(fields=('athlete', 'effective_on'), name='one_metric_snapshot_per_day')],
            },
        ),
        migrations.CreateModel(
            name='ProcessingJob',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('state', models.CharField(db_index=True, default='pending', max_length=12)),
                ('progress', models.PositiveSmallIntegerField(default=0)),
                ('options', models.JSONField(blank=True, default=dict)),
                ('error', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('activity', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='jobs', to='cycling.activity')),
            ],
            options={
                'constraints': [models.UniqueConstraint(condition=models.Q(('state__in', ['pending', 'running'])), fields=('activity',), name='one_active_analysis_job')],
            },
        ),
        migrations.CreateModel(
            name='RouteSegment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('number', models.PositiveIntegerField()),
                ('type', models.CharField(db_index=True, max_length=12)),
                ('start_m', models.FloatField()),
                ('end_m', models.FloatField()),
                ('metrics', models.JSONField()),
                ('analysis', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='segments', to='cycling.analysisversion')),
            ],
            options={
                'ordering': ['number'],
                'constraints': [models.UniqueConstraint(fields=('analysis', 'number'), name='unique_segment_number')],
            },
        ),
    ]
