from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Ocorrencia',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('bairro', models.CharField(max_length=150)),
                ('motivo', models.CharField(max_length=200)),
                ('unidades_afetadas', models.IntegerField()),
                ('energia_ativa', models.BooleanField(default=False)),
            ],
        ),
    ]
